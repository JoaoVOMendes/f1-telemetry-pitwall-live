"""Live Runner para a ingestão em tempo real da OpenF1 API (Fase 4).

Permite conectar o PitWall diretamente a uma sessão ao vivo da OpenF1 ou simular
uma sessão ao vivo com polling real de 1 req/s, token bucket e circuit breaker.
"""

from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from ..clock import LiveClock
from ..contracts import (
    CarPos,
    Fidelity,
    Hello,
    Positions,
    Radio,
    RadioItem,
    RaceControl,
    RaceControlEvent,
    SessionMeta,
    Span,
    StrategyItem,
    StrategyMsg,
    Telemetry,
    Timing,
    TrackMeta,
    TowerRow,
    Weather,
    WeatherMsg,
)
from ..domain.radio import RadioManager
from ..domain.roster import build_roster
from ..domain.strategy import StrategyEngine
from ..domain.tower import Tower
from ..domain.track import Track
from ..health import HealthMonitor
from .openf1 import OpenF1LiveSource

logger = logging.getLogger("live_runner")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _find_track(circuit: str) -> Track | None:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "tracks"
    cand = data_dir / f"{_slug(circuit)}.json"
    if cand.exists():
        return Track.load(cand)
    for f in data_dir.glob("*.json"):
        try:
            t = Track.load(f)
            if t.circuit.lower() == circuit.lower():
                return t
        except Exception:
            continue
    return None


class OpenF1LiveRunner:
    """Runner que opera com LiveClock e consulta a API OpenF1 em tempo real."""

    TICK = 0.5                  # Polling a cada 0.5s respeitando token bucket
    TIMING_EVERY = 0.5

    def __init__(
        self,
        session_key: int,
        session_info: dict[str, Any] | None = None,
        drivers_data: list[dict[str, Any]] | None = None,
        client: httpx.Client | None = None,
        health: HealthMonitor | None = None,
    ) -> None:
        self.session_key = session_key
        self.client = client or httpx.Client(timeout=6.0)
        self.health = health or HealthMonitor()

        # Metadados da sessão
        if not session_info:
            try:
                resp = self.client.get(f"https://api.openf1.org/v1/sessions?session_key={session_key}")
                if resp.status_code == 200 and resp.json():
                    session_info = resp.json()[0]
            except Exception as e:
                logger.warning("Falha ao buscar metadados da sessão %d: %s", session_key, e)

        self.session = session_info or {
            "session_key": session_key,
            "year": 2026,
            "circuit": "Ao Vivo",
            "circuit_short_name": "Ao Vivo",
            "session_name": "Race",
            "date_start": datetime.utcnow().isoformat() + "Z",
        }

        # Pilotos
        if not drivers_data:
            try:
                resp = self.client.get(f"https://api.openf1.org/v1/drivers?session_key={session_key}")
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    drivers_data = resp.json()
            except Exception as e:
                logger.warning("Falha ao buscar pilotos da sessão %d: %s", session_key, e)

        self.drivers_raw = drivers_data or []
        self.roster = build_roster(self.drivers_raw)
        self.tower = Tower(self.roster)
        self.radio_mgr = RadioManager()
        circuit_name = self.session.get("circuit_short_name") or self.session.get("circuit", "Live")
        self.strategy_engine = StrategyEngine(circuit=circuit_name)
        self.track = _find_track(circuit_name)
        self.units_to_m = 0.1

        # Live Source e Relógio
        date_start_str = self.session.get("date_start")
        self.source = OpenF1LiveSource(
            session_key=session_key,
            date_start_iso=date_start_str,
            client=self.client,
            health=self.health,
        )
        self.clock = LiveClock()
        self._last_timing = -1e9
        self._last_positions: list[CarPos] = []
        self._last_weather: Weather | None = None
        self._rc_history: list[RaceControl] = []
        self.events_emitted = 0

    def play(self) -> None:
        pass  # Modo ao vivo sempre roda

    def pause(self) -> None:
        pass

    def seek(self, t: float) -> None:
        pass  # Modo ao vivo é sincronizado com tempo real

    def set_rate(self, x: float) -> None:
        pass

    def _progress(self, x: float, y: float) -> float:
        if self.track is None:
            return 0.0
        return self.track.progress(x * self.units_to_m, y * self.units_to_m)

    def _parse_race_control(self, p: dict[str, Any]) -> RaceControlEvent:
        return RaceControlEvent(
            category=str(p.get("category") or "Other"),
            flag=str(p["flag"]) if p.get("flag") else None,
            message=str(p.get("message") or ""),
            scope=str(p["scope"]) if p.get("scope") else None,
            sector=int(p["sector"]) if p.get("sector") is not None else None,
            driver_number=int(p["driver_number"]) if p.get("driver_number") is not None else None,
        )

    def _parse_weather(self, p: dict[str, Any]) -> Weather:
        rainfall = p.get("rainfall")
        return Weather(
            air_c=float(p["air_temperature"]) if p.get("air_temperature") is not None else None,
            track_c=float(p["track_temperature"]) if p.get("track_temperature") is not None else None,
            humidity=float(p["humidity"]) if p.get("humidity") is not None else None,
            rain=bool(rainfall) if rainfall is not None else False,
            wind_speed=float(p["wind_speed"]) if p.get("wind_speed") is not None else None,
            wind_direction=int(p["wind_direction"]) if p.get("wind_direction") is not None else None,
            pressure=float(p["pressure"]) if p.get("pressure") is not None else None,
        )

    def hello(self) -> Hello:
        c_name = self.session.get("circuit_short_name") or self.session.get("circuit", "Live")
        return Hello(
            t=self.clock.now(),
            session=SessionMeta(
                session_key=self.session_key,
                year=int(self.session.get("year", 2026)),
                circuit=c_name,
                session_name=self.session.get("session_name", "Race Live"),
                date_start=self.session.get("date_start", ""),
                tier="A",
            ),
            roster=list(self.roster.values()),
            track=(
                TrackMeta(
                    circuit=self.track.circuit,
                    length_m=self.track.length_m,
                    splits_m=list(self.track.splits_m),
                    drs_zones=self.track.drs_zones,
                    turns=self.track.turns,
                )
                if self.track
                else None
            ),
            fidelity=Fidelity(
                tier="A",
                sectors="exact",
                telemetry_hz=0.0,
                radio=True,
                drs=True,
                tyre=True,
            ),
            span=None,  # Ao vivo não tem barra de seek limitada
        )

    def snapshot_messages(self) -> list[Any]:
        now = self.clock.now()
        out: list[Any] = []
        if self._last_positions:
            out.append(Positions(t=now, cars=list(self._last_positions)))
        if self._last_weather:
            out.append(WeatherMsg(t=now, w=self._last_weather))
        rows = [TowerRow(**r.model_dump()) for r in self.tower.snapshot(now=now)]
        out.append(Timing(t=now, rows=rows))

        for rc in self._rc_history:
            out.append(rc)

        for r_item in getattr(self.radio_mgr, "history", []):
            out.append(
                Radio(
                    t=now,
                    item=RadioItem(
                        n=r_item["n"],
                        url=r_item["url"],
                        text=r_item.get("text"),
                        translation=r_item.get("translation"),
                        state=r_item.get("state", "ready"),
                    ),
                )
            )
        return out

    def telemetry_window(self, drivers: list[int], frm: float, to: float, lap: int | None = None) -> Telemetry:
        return Telemetry(frm=frm, to=to, lap=lap, series=[])

    def step(self) -> list[Any]:
        """Consulta a API OpenF1 e transforma eventos em mensagens do contrato."""
        out: list[Any] = []
        new_events = self.source.poll()

        car_locs: list[dict[str, Any]] = []

        for e in new_events:
            self.tower.feed(e)
            self.events_emitted += 1
            if e.kind == "location" and isinstance(e.payload, dict):
                car_locs.append(e.payload)
            elif e.kind == "radio" and isinstance(e.payload, dict):
                p = e.payload
                if "recording_url" in p and "driver_number" in p:
                    num = int(p["driver_number"])
                    url = str(p["recording_url"])
                    item = self.radio_mgr.get_or_create(num, url)
                    out.append(
                        Radio(
                            t=e.t,
                            item=RadioItem(
                                n=item["n"],
                                url=item["url"],
                                text=item.get("text"),
                                translation=item.get("translation"),
                                state=item.get("state", "transcribing"),
                            ),
                        )
                    )
            elif e.kind == "weather" and isinstance(e.payload, dict):
                w = self._parse_weather(e.payload)
                self._last_weather = w
                out.append(WeatherMsg(t=e.t, w=w))
            elif e.kind == "race_control" and isinstance(e.payload, dict):
                rc_item = RaceControl(t=e.t, event=self._parse_race_control(e.payload))
                self._rc_history.append(rc_item)
                if len(self._rc_history) > 30:
                    self._rc_history.pop(0)
                out.append(rc_item)

        now = self.clock.now()

        if car_locs:
            # Agrupa última posição de cada carro
            by_driver: dict[int, dict[str, Any]] = {}
            for loc in car_locs:
                if "driver_number" in loc and "x" in loc and "y" in loc:
                    by_driver[int(loc["driver_number"])] = loc
            cars = [
                CarPos(
                    n=dn,
                    x=c["x"],
                    y=c["y"],
                    p=self._progress(c["x"], c["y"]),
                    drs=int(c.get("drs", 0)),
                )
                for dn, c in by_driver.items()
            ]
            self._last_positions = cars
            out.append(Positions(t=now, cars=cars))

        if now - self._last_timing >= self.TIMING_EVERY:
            self._last_timing = now
            rows = [
                TowerRow(**r.model_dump())
                for r in self.tower.snapshot(now=now)
            ]
            out.append(Timing(t=now, rows=rows))

            if not hasattr(self, "_last_strat") or now - self._last_strat >= 2.0:
                self._last_strat = now
                preds = self.strategy_engine.grid_predictions(self.tower)
                if preds:
                    items = [
                        StrategyItem(
                            n=p.driver_number,
                            code=p.code,
                            current_pos=p.current_pos,
                            predicted_return_pos=p.predicted_return_pos,
                            gap_to_leader=p.gap_to_leader,
                            pit_loss_s=p.pit_loss_s,
                            rejoin_behind_code=p.rejoin_behind_code,
                            rejoin_ahead_code=p.rejoin_ahead_code,
                            undercut_target=p.undercut_target,
                            undercut_viable=p.undercut_viable,
                            insight=p.insight,
                        )
                        for p in preds
                    ]
                    out.append(StrategyMsg(t=now, predictions=items))

        return out

    def state(self) -> dict[str, Any]:
        c_name = self.session.get("circuit_short_name") or self.session.get("circuit", "Live")
        return {
            "playing": True,
            "rate": 1.0,
            "t": round(self.clock.now(), 3),
            "events_total": self.events_emitted,
            "events_emitted": self.events_emitted,
            "finished": False,
            "drivers": len(self.roster),
            "circuit": c_name,
            "live": True,
        }
