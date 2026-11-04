from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.clock import ReplayClock
from app.fixture import Fixture
from app.sources.base import Capabilities, RawEvent, TimelineError, validate_timeline
from app.sources.replay import ReplaySource, build_timeline

T0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)


def _iso(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat()


@pytest.fixture()
def fx(tmp_path) -> Fixture:
    doc = {
        "session": {"session_key": 1, "year": 2026, "circuit": "Teste",
                    "session_name": "Race", "date_start": T0.isoformat()},
        "window": {"from": _iso(0), "to": _iso(10)},
        "endpoints": {
            "location": [
                {"driver_number": 1, "date": _iso(0.0), "x": 0, "y": 0},
                {"driver_number": 1, "date": _iso(0.2), "x": 10, "y": 0},
                {"driver_number": 1, "date": _iso(0.4), "x": 20, "y": 0},
                {"driver_number": 16, "date": _iso(0.0), "x": 5, "y": 5},
                {"driver_number": 16, "date": _iso(0.2), "x": 15, "y": 5},
            ],
            "weather": [{"date": _iso(1.0), "air_temperature": 24.0}],
            "race_control": [{"date": _iso(2.0), "category": "Flag", "message": "GREEN"}],
            "team_radio": [{"date": _iso(3.0), "driver_number": 1,
                            "recording_url": "http://x/a.mp3"}],
            "laps": [{"driver_number": 1, "lap_number": 1, "date_start": _iso(0.0),
                      "duration_sector_1": 30.0}],
            "pit": [],
            "stints": [],
            "intervals": [],
        },
    }
    p = tmp_path / "fx.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return Fixture.load(p)


def test_timeline_is_sorted(fx):
    tl = build_timeline(fx, hz=5)
    assert tl
    assert all(tl[i].t <= tl[i + 1].t for i in range(len(tl) - 1))


def test_positions_are_batched(fx):
    tl = build_timeline(fx, hz=5)
    pos = [e for e in tl if e.kind == "positions"]
    assert len(pos) == 3                      # amostras em 0.0, 0.2 e 0.4 s
    assert {c["n"] for c in pos[0].payload} == {1, 16}
    assert [c["n"] for c in pos[2].payload] == [1]


def test_batching_reduces_event_count(fx):
    dense = len([e for e in build_timeline(fx, hz=5) if e.kind == "positions"])
    coarse = len([e for e in build_timeline(fx, hz=1) if e.kind == "positions"])
    assert coarse <= dense


def test_point_events_present(fx):
    kinds = {e.kind for e in build_timeline(fx, hz=5)}
    assert {"positions", "weather", "race_control", "radio", "lap"} <= kinds


def test_emit_until_respects_clock(fx):
    src = ReplaySource(fx, hz=5)
    clock = ReplayClock(start=0.0)
    got = []
    cursor = 0
    cursor, batch = src.emit_until(clock, cursor)      # t=0
    got += batch
    assert got, "nada emitido em t=0"

    clock.seek(2.5)
    cursor, batch = src.emit_until(clock, cursor)
    got += batch
    assert all(e.t <= 2.5 for e in got)
    assert any(e.kind == "race_control" for e in got)


def test_run_virtual_is_deterministic(fx):
    a, b = [], []
    ReplaySource(fx, hz=5).run_virtual(a.append)
    ReplaySource(fx, hz=5).run_virtual(b.append)
    assert [(e.t, e.kind) for e in a] == [(e.t, e.kind) for e in b]


def test_capabilities_declare_tier_a(fx):
    caps = ReplaySource(fx).capabilities
    assert isinstance(caps, Capabilities)
    assert caps.tier == "A"
    assert caps.sectors == "derived"


def test_validate_timeline_rejects_disorder():
    with pytest.raises(TimelineError):
        validate_timeline([RawEvent(t=5, kind="a"), RawEvent(t=1, kind="b")])


def test_validate_timeline_rejects_negative():
    with pytest.raises(TimelineError):
        validate_timeline([RawEvent(t=-1, kind="a")])
