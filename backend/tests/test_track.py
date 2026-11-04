from __future__ import annotations

import json
import math

import numpy as np
import pytest

from app.domain.track import Track, fit_similarity, lonlat_to_m

SQUARE = [(0, 0), (100, 0), (100, 100), (0, 100)]


@pytest.fixture()
def track() -> Track:
    return Track.from_points("Quadrado", SQUARE, splits_m=[100, 200])


def test_length_of_closed_loop(track):
    assert track.length_m == pytest.approx(400.0)


def test_project_along_edges(track):
    assert track.project(50, 0) == pytest.approx(50.0, abs=1e-6)
    assert track.project(100, 50) == pytest.approx(150.0, abs=1e-6)
    assert track.project(50, 100) == pytest.approx(250.0, abs=1e-6)
    assert track.project(0, 50) == pytest.approx(350.0, abs=1e-6)


def test_project_offtrack_uses_nearest(track):
    assert track.project(50, -20) == pytest.approx(50.0, abs=1e-6)
    assert track.project(120, 50) == pytest.approx(150.0, abs=1e-6)


def test_progress_is_normalized(track):
    assert track.progress(0, 0) == pytest.approx(0.0, abs=1e-6)
    assert track.progress(50, 0) == pytest.approx(0.125)
    assert track.progress(100, 50) == pytest.approx(0.375)


def test_at_is_inverse_of_progress(track):
    for p in (0.0, 0.1, 0.25, 0.5, 0.75, 0.99):
        x, y = track.at(p)
        assert track.progress(x, y) == pytest.approx(p, abs=1e-6)


def test_at_wraps(track):
    a = track.at(0.25)
    b = track.at(1.25)
    assert a == pytest.approx(b)


def test_sector_of(track):
    assert track.sector_of(0.10) == 0        # s=40
    assert track.sector_of(0.30) == 1        # s=120
    assert track.sector_of(0.80) == 2        # s=320


def test_sector_without_splits_is_last():
    t = Track.from_points("X", SQUARE)
    assert t.sector_of(0.1) == 2


def test_json_roundtrip(track, tmp_path):
    p = tmp_path / "t.json"
    track.to_json(p)
    back = Track.load(p)
    assert back.circuit == track.circuit
    assert back.length_m == pytest.approx(track.length_m)
    assert back.splits_m == pytest.approx(track.splits_m)
    assert np.allclose(back.xy, track.xy, atol=0.02)
    assert back.progress(50, 0) == pytest.approx(track.progress(50, 0), abs=1e-3)


def test_rejects_degenerate_input():
    with pytest.raises(ValueError):
        Track.from_points("X", [(0, 0), (1, 1)])
    with pytest.raises(ValueError):
        Track.from_points("X", [(0, 0)] * 5)


def test_rejects_bad_shape():
    with pytest.raises(ValueError):
        Track(circuit="X", xy=np.zeros((3, 3)), cum=np.zeros(3), length_m=10)


def test_lonlat_projection_is_metric():
    base = np.array([[0.0, 0.0], [0.001, 0.0], [0.0, 0.001]])
    m = lonlat_to_m(base)
    # 0.001° de longitude em ~SP ≈ 111 m; de latitude ≈ 111 m
    assert 100 < abs(m[1, 0] - m[0, 0]) < 125
    assert 100 < abs(m[2, 1] - m[0, 1]) < 125


def test_fit_similarity_recovers_transform():
    src = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0]])
    theta = math.radians(30)
    R = np.array([[math.cos(theta), -math.sin(theta)],
                  [math.sin(theta), math.cos(theta)]])
    dst = 2.5 * (src @ R) + np.array([7.0, -3.0])
    R_hat, t_hat, s_hat = fit_similarity(src, dst)
    assert s_hat == pytest.approx(2.5, rel=1e-6)
    # a transformação é composta: dst ≈ scale·(src @ R) + t
    assert np.allclose(s_hat * (src @ R_hat) + t_hat, dst, atol=1e-6)
