"""Testes para o cliente nativo FastF1 SignalR (fastf1.livetiming.client)."""

from __future__ import annotations

import base64
import json
import zlib
from unittest.mock import MagicMock

import pytest

from app.contracts import Hello, Positions, RaceControl, Timing, WeatherMsg
from app.sources.fastf1_signalr import (
    FastF1SignalRClient,
    FastF1SignalRRunner,
    _decompress_z,
)


def _compress_z(obj: dict) -> str:
    raw = json.dumps(obj).encode("utf-8")
    comp = zlib.compress(raw)[2:-4]  # raw deflate stream
    return base64.b64encode(comp).decode("utf-8")


def test_decompress_z():
    payload = {"Entries": [{"Cars": {"1": {"Channels": {"2": 315.5}}}}]}
    compressed = _compress_z(payload)
    decompressed = _decompress_z(compressed)
    assert decompressed == payload


def test_signalr_runner_initialization():
    runner = FastF1SignalRRunner(circuit_hint="Mexico City")
    assert runner.track is not None
    assert runner.session_info["circuit"] == "Mexico City"
    h = runner.hello()
    assert isinstance(h, Hello)
    assert h.session.circuit == "Mexico City"


def test_signalr_runner_play_and_pause():
    mock_client = MagicMock()
    runner = FastF1SignalRRunner(circuit_hint="Mexico City", client=mock_client)
    # play() deve invocar self.clock.play() e iniciar cliente sem lançar AttributeError
    runner.play()
    mock_client.start.assert_called_once()
    runner.pause()
    assert runner.clock.playing is True


def test_signalr_parses_session_and_drivers():
    runner = FastF1SignalRRunner(circuit_hint="Mexico City")

    # 1. DriverList
    driver_list = {
        "1": {"Tla": "VER", "FullName": "Max Verstappen", "TeamName": "Red Bull Racing", "TeamColour": "3671c6"},
        "4": {"Tla": "NOR", "FullName": "Lando Norris", "TeamName": "McLaren", "TeamColour": "ff8000"},
    }
    runner.on_signalr_packet("DriverList", driver_list)
    assert 1 in runner.roster
    assert runner.roster[1].code == "VER"
    assert 4 in runner.roster
    assert runner.roster[4].code == "NOR"

    # 2. SessionInfo
    session_info = {
        "Meeting": {"Circuit": {"ShortName": "Interlagos"}, "Name": "São Paulo GP"},
        "Name": "Race",
        "StartDate": "2024-11-03T14:00:00",
    }
    runner.on_signalr_packet("SessionInfo", session_info)
    assert runner.session_info["circuit"] == "Interlagos"


def test_signalr_parses_positions_and_cardata():
    runner = FastF1SignalRRunner(circuit_hint="Mexico City")
    runner.on_signalr_packet("DriverList", {
        "1": {"Tla": "VER", "FullName": "Max", "TeamName": "Red Bull", "TeamColour": "3671c6"},
    })

    # Posições (Position.z)
    pos_payload = {
        "Position": [
            {
                "Timestamp": "2024-11-03T14:10:00Z",
                "Entries": {
                    "1": {"Status": "OnTrack", "X": 1500, "Y": 2500, "Z": 100},
                },
            }
        ]
    }
    runner.on_signalr_packet("Position.z", pos_payload)

    # Telemetria do carro (CarData.z) - 2 amostras
    car_payload_1 = {
        "Entries": [
            {
                "Utc": "2024-11-03T14:10:00Z",
                "Cars": {
                    "1": {
                        "Channels": {
                            "0": 11500,  # RPM
                            "2": 320.0,  # Speed
                            "3": 8,      # Gear
                            "4": 100,    # Throttle
                            "5": 0,      # Brake
                            "45": 10,    # DRS Ativo (par)
                        }
                    }
                },
            }
        ]
    }
    car_payload_2 = {
        "Entries": [
            {
                "Utc": "2024-11-03T14:10:00.200Z",
                "Cars": {
                    "1": {
                        "Channels": {
                            "0": 11800,
                            "2": 325.0,
                            "3": 8,
                            "4": 100,
                            "5": 0,
                            "45": 10,
                        }
                    }
                },
            }
        ]
    }
    runner.on_signalr_packet("CarData.z", car_payload_1)
    runner.on_signalr_packet("CarData.z", car_payload_2)

    # step() deve emitir as mensagens
    msgs = runner.step()
    kinds = [m.kind for m in msgs]
    assert "positions" in kinds
    pos_msg = next(m for m in msgs if m.kind == "positions")
    assert isinstance(pos_msg, Positions)
    assert len(pos_msg.cars) == 1
    assert pos_msg.cars[0].n == 1

    # Verifica telemetria espacial (d)
    now = runner.clock.now()
    tel = runner.telemetry_window([1], frm=now - 5.0, to=now + 5.0)
    assert len(tel.series) == 1
    s = tel.series[0]
    assert s.n == 1
    assert len(s.d) == len(s.speed)
    assert s.speed[0] == 320.0


def test_signalr_weather_and_track_status():
    runner = FastF1SignalRRunner(circuit_hint="Mexico City")

    # Clima
    weather_data = {
        "AirTemp": "25.4",
        "TrackTemp": "44.2",
        "Humidity": "40.0",
        "Rainfall": "0",
        "WindSpeed": "3.5",
        "WindDirection": "90",
        "Pressure": "785.0",
    }
    runner.on_signalr_packet("WeatherData", weather_data)

    # Status da pista (SC)
    track_status = {"Status": "4", "Message": "SafetyCar"}
    runner.on_signalr_packet("TrackStatus", track_status)

    msgs = runner.step()
    kinds = [m.kind for m in msgs]
    assert "weather" in kinds
    assert "race_control" in kinds

    rc_msg = next(m for m in msgs if m.kind == "race_control")
    assert isinstance(rc_msg, RaceControl)
    assert "Safety Car" in rc_msg.event.message
