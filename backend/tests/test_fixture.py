from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.fixture import Fixture

T0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)


def _iso(seconds: float) -> str:
    return (T0 + timedelta(seconds=seconds)).isoformat()


@pytest.fixture()
def sample(tmp_path):
    """Fixture sintética — determinística, sem rede."""
    doc = {
        "recorded_at": "2026-11-03T00:00:00+00:00",
        "session": {
            "session_key": 9999, "year": 2026, "circuit": "Interlagos",
            "session_name": "Race", "date_start": T0.isoformat(),
        },
        "window": {"from": _iso(600), "to": _iso(780)},
        "endpoints": {
            "position": [
                {"driver_number": 1, "date": _iso(600), "x": 100.0, "y": 200.0},
                {"driver_number": 1, "date": _iso(610), "x": 140.0, "y": 210.0},
                {"driver_number": 16, "date": _iso(600), "x": 90.0, "y": 190.0},
            ],
            "laps": [
                {"driver_number": 1, "lap_number": 10, "date_start": _iso(580),
                 "duration_sector_1": 28.1, "lap_duration": 74.2},
            ],
        },
    }
    p = tmp_path / "fx.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return p


def test_load_and_session_metadata(sample):
    fx = Fixture.load(sample)
    assert fx.session["session_key"] == 9999
    assert fx.session["circuit"] == "Interlagos"
    assert fx.date_start == T0


def test_session_time_conversion(sample):
    fx = Fixture.load(sample)
    assert fx.session_time(_iso(600)) == pytest.approx(600.0)
    assert fx.span() == (pytest.approx(600.0), pytest.approx(780.0))


def test_series_indexes_by_driver_and_time(sample):
    fx = Fixture.load(sample)
    idx = fx.series("position")
    rec = idx.at(1, 605)
    assert rec["x"] == 100.0
    rec = idx.at(1, 610)
    assert rec["x"] == 140.0
    assert idx.at(16, 605)["x"] == 90.0
    assert idx.at(44, 605) is None


def test_series_with_value_extractor(sample):
    fx = Fixture.load(sample)
    xs = fx.series("position", value="x")
    assert xs.at(1, 999) == 140.0
    assert xs.at(16, 999) == 90.0


def test_series_with_callable(sample):
    fx = Fixture.load(sample)
    pos = fx.series("position", value=lambda r: (r["x"], r["y"]))
    assert pos.at(1, 610) == (140.0, 210.0)


def test_frame_returns_raw_records(sample):
    fx = Fixture.load(sample)
    assert len(fx.frame("laps")) == 1
    assert fx.frame("inexistente") == []
