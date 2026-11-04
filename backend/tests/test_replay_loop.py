"""Cobre o laço de replay: emissão por relógio, limites e derivação de stint."""

from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.fixture import Fixture
from app.sources.replay import ReplaySource, build_timeline

T0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)


def _iso(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat()


@pytest.fixture()
def fx(tmp_path) -> Fixture:
    doc = {
        "session": {"session_key": 2, "year": 2026, "circuit": "Teste",
                    "session_name": "Race", "date_start": T0.isoformat()},
        "window": {"from": _iso(0), "to": _iso(10)},
        "endpoints": {
            "location": [
                {"driver_number": 1, "date": _iso(i * 0.2), "x": float(i), "y": 0.0}
                for i in range(40)
            ],
            "laps": [
                {"driver_number": 1, "lap_number": 1, "date_start": _iso(0),
                 "duration_sector_1": 10.0},
                {"driver_number": 1, "lap_number": 2, "date_start": _iso(40),
                 "duration_sector_1": 10.0},
            ],
            # /stints não tem timestamp: o instante vem da volta correspondente
            "stints": [
                {"driver_number": 1, "lap_start": 1, "lap_end": 20, "compound": "SOFT"},
                {"driver_number": 1, "lap_start": 2, "lap_end": 40, "compound": "HARD"},
            ],
            "position": [], "intervals": [], "weather": [], "race_control": [],
            "team_radio": [], "pit": [],
        },
    }
    p = tmp_path / "fx.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return Fixture.load(p)


class ScriptedClock:
    """Relógio que avança um passo fixo a cada leitura — determinístico."""

    def __init__(self, start: float = 0.0, step: float = 1.0) -> None:
        self.t = start
        self.step = step
        self.playing = True
        self.rate = 1.0

    def now(self) -> float:
        self.t += self.step
        return self.t


def test_stints_get_time_from_lap(fx):
    tl = build_timeline(fx, hz=5)
    stints = [e for e in tl if e.kind == "stint"]
    assert len(stints) == 2
    assert stints[0].t == pytest.approx(0.0)      # volta 1 começa em t=0
    assert stints[1].t == pytest.approx(40.0)     # volta 2 começa em t=40


def test_stint_without_matching_lap_is_dropped(fx):
    fx.endpoints["stints"].append(
        {"driver_number": 1, "lap_start": 99, "lap_end": 99, "compound": "WET"})
    tl = build_timeline(fx, hz=5)
    assert len([e for e in tl if e.kind == "stint"]) == 2


def test_run_emits_everything_and_stops(fx):
    src = ReplaySource(fx, hz=5)
    total = len(src.timeline())
    got = []
    n = src.run(ScriptedClock(step=2.0), got.append, poll=0)
    assert n == total
    assert len(got) == total


def test_run_respects_max_events(fx):
    src = ReplaySource(fx, hz=5)
    got = []
    n = src.run(ScriptedClock(step=5.0), got.append, poll=0, max_events=3)
    assert n == 3
    assert len(got) == 3


def test_run_stops_at_until(fx):
    src = ReplaySource(fx, hz=5)
    got = []
    src.run(ScriptedClock(step=1.0), got.append, until=5.0, poll=0)
    assert got
    assert all(e.t <= 5.0 for e in got)


def test_run_with_paused_clock_emits_only_first_batch(fx):
    src = ReplaySource(fx, hz=5)
    clock = ScriptedClock(step=0.0)
    clock.playing = False
    n = src.run(clock, lambda e: None, poll=0)
    # emite o que já estava vencido no instante inicial e para
    assert 0 < n < len(src.timeline())


def test_run_virtual_limit(fx):
    src = ReplaySource(fx, hz=5)
    out = []
    n = src.run_virtual(out.append, limit=4)
    assert n == 4 and len(out) == 4


def test_run_from_cursor(fx):
    src = ReplaySource(fx, hz=5)
    total = len(src.timeline())
    got = []
    n = src.run(ScriptedClock(step=5.0), got.append, poll=0, cursor=total - 2)
    assert n == 2


def test_duration_and_empty_fixture(fx):
    src = ReplaySource(fx, hz=5)
    assert src.duration > 0
    empty = Fixture(session=fx.session, window=fx.window, endpoints={})
    src2 = ReplaySource(empty, hz=5)
    assert src2.duration == 0.0
    assert src2.run(ScriptedClock(), lambda e: None, poll=0) == 0
