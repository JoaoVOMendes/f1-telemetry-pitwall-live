"""Teste de fumaça contra a fixture real — sem rede.

Pula automaticamente se a fixture não existir (clone limpo).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.fixture import Fixture

FX = Path(__file__).resolve().parents[2] / "data" / "fixtures" / "mexico2026_r_20m.json.gz"

pytestmark = pytest.mark.skipif(not FX.exists(), reason="fixture não gravada")


@pytest.fixture(scope="module")
def fx() -> Fixture:
    return Fixture.load(FX)


def test_fixture_has_all_endpoints(fx):
    for ep in ("car_data", "location", "position", "intervals", "laps", "drivers"):
        assert fx.frame(ep), f"endpoint vazio: {ep}"


def test_position_covers_whole_grid(fx):
    idx = fx.series("position", value="x")
    assert len(idx.keys()) >= 20


def test_car_data_is_dense(fx):
    assert len(fx.frame("car_data")) > 10_000


def test_session_time_lookup_is_ordered(fx):
    idx = fx.series("location", value=lambda r: (r["x"], r["y"]))
    driver = idx.keys()[0]
    t_from, t_to = fx.span()
    a = idx.at(driver, t_from + 1)
    b = idx.at(driver, t_to - 1)
    assert a is not None and b is not None
    assert a != b


def test_laps_have_sector_times(fx):
    laps = [l for l in fx.frame("laps") if l.get("duration_sector_1") is not None]
    assert laps, "nenhuma volta com tempo de setor"
    assert all(l["duration_sector_2"] is not None for l in laps[:10])
