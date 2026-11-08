"""Canal de telemetria sob demanda."""

from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.runner import Runner

T0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)


def _iso(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat()


@pytest.fixture()
def fx(tmp_path):
    drivers = [
        {"driver_number": 1, "name_acronym": "VER", "full_name": "Max",
         "team_name": "Red Bull Racing"},
        {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles",
         "team_name": "Ferrari"},
    ]
    car = []
    for drv, base in ((1, 200.0), (16, 190.0)):
        for i in range(300):
            car.append({
                "driver_number": drv, "date": _iso(i * 0.2),
                "speed": base + (i % 40), "throttle": 50 + (i % 50),
                "brake": 100 if i % 30 == 0 else 0, "n_gear": 1 + (i % 8),
            })
    doc = {
        "session": {"session_key": 9, "year": 2026, "circuit": "Teste",
                    "session_name": "Race", "date_start": T0.isoformat()},
        "window": {"from": _iso(0), "to": _iso(60)},
        "endpoints": {
            "drivers": drivers,
            "car_data": car,
            "location": [
                {"driver_number": 1, "date": _iso(i * 0.2), "x": float(i), "y": 0.0}
                for i in range(60)
            ],
            "position": [], "intervals": [], "weather": [], "race_control": [],
            "team_radio": [], "laps": [], "pit": [], "stints": [],
        },
    }
    p = tmp_path / "fx.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return p


def test_telemetry_window_returns_series(fx):
    r = Runner(fx)
    msg = r.telemetry_window([1, 16], 0.0, 30.0)
    assert [s.n for s in msg.series] == [1, 16]
    for s in msg.series:
        assert len(s.t) == len(s.d) == len(s.speed) == len(s.throttle) == len(s.brake) == len(s.gear)
        assert s.t == sorted(s.t)
        assert s.d == sorted(s.d)
        assert all(d >= 0.0 for d in s.d)


def test_telemetry_window_respects_range(fx):
    r = Runner(fx)
    msg = r.telemetry_window([1], 10.0, 20.0)
    s = msg.series[0]
    assert all(10.0 <= t <= 20.0 for t in s.t)


def test_telemetry_window_decimates(fx):
    r = Runner(fx)
    msg = r.telemetry_window([1], 0.0, 60.0, max_points=50)
    assert 0 < len(msg.series[0].t) <= 60


def test_telemetry_unknown_driver_is_skipped(fx):
    r = Runner(fx)
    msg = r.telemetry_window([999], 0.0, 30.0)
    assert msg.series == []


def test_telemetry_empty_range(fx):
    r = Runner(fx)
    msg = r.telemetry_window([1], 500.0, 600.0)
    assert msg.series == []


def test_values_match_source(fx):
    r = Runner(fx)
    msg = r.telemetry_window([1], 0.0, 1.0)
    s = msg.series[0]
    assert s.speed[0] == pytest.approx(200.0)
    assert s.gear[0] == pytest.approx(1.0)
    assert set(s.brake) <= {0.0, 100.0}
