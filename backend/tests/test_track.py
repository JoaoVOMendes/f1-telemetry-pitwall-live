from __future__ import annotations

import json
import math

import numpy as np
import pytest

from app.domain.track import (
    Track,
    compare_telemetry_by_distance,
    compute_sector_splits,
    fit_similarity,
    interpolate_telemetry,
    lonlat_to_m,
    normalize_lap_distance,
    summarize_telemetry_zones,
)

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


def test_normalize_and_interpolate_telemetry():
    assert normalize_lap_distance([]).size == 0
    p = normalize_lap_distance([100.0, 200.0, 300.0, 500.0], length_m=400.0)
    assert np.allclose(p, [0.0, 0.25, 0.5, 1.0])

    interp = interpolate_telemetry([1.0, 0.0], {"speed": [300.0, 100.0]}, samples=5)
    assert interp["p"] == [0.0, 0.25, 0.5, 0.75, 1.0]
    assert interp["speed"] == [100.0, 150.0, 200.0, 250.0, 300.0]

    with pytest.raises(ValueError):
        interpolate_telemetry([0.0, 1.0], {"speed": [100.0]})


def test_track_compare_telemetry_corners(track):
    track.turns = [
        {"n": 1, "name": "Curva 1", "x": 100.0, "y": 0.0, "p": 0.25},
        {"n": 2, "name": "Curva 2", "x": 100.0, "y": 100.0, "p": 0.50},
    ]
    s1 = {"n": 1, "d": [0.0, 200.0, 400.0], "t": [0.0, 5.0, 10.0], "speed": [200.0, 120.0, 280.0],
          "throttle": [100.0, 20.0, 100.0], "brake": [0.0, 80.0, 0.0], "gear": [6, 3, 8]}
    s2 = {"n": 16, "d": [0.0, 200.0, 400.0], "t": [0.0, 5.4, 10.6], "speed": [190.0, 140.0, 260.0],
          "throttle": [100.0, 40.0, 100.0], "brake": [0.0, 60.0, 0.0], "gear": [6, 4, 8]}

    res = track.compare_telemetry([s1, s2], samples=5)
    assert res["circuit"] == "Quadrado"
    assert res["samples"] == 5
    assert [s["n"] for s in res["series"]] == [1, 16]
    assert res["series"][1]["delta_t"][-1] == pytest.approx(0.6)
    assert len(res["corners"]) == 2
    assert res["corners"][1]["fastest_driver"] == 16
    assert res["corners"][1]["speed_delta"] == pytest.approx(20.0)


def test_telemetry_compare_route(tmp_path):
    import gzip
    from datetime import datetime, timedelta, timezone
    from fastapi.testclient import TestClient
    from app.main import create_app

    t0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)
    iso = lambda s: (t0 + timedelta(seconds=s)).isoformat()
    doc = {
        "session": {"session_key": 7, "year": 2026, "circuit": "Quadrado",
                    "session_name": "Race", "date_start": t0.isoformat()},
        "window": {"from": iso(0), "to": iso(10)},
        "endpoints": {
            "drivers": [
                {"driver_number": 1, "name_acronym": "VER", "full_name": "Max", "team_name": "RBR"},
                {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles", "team_name": "Ferrari"},
            ],
            "location": [], "position": [], "intervals": [], "stints": [],
            "weather": [], "race_control": [], "team_radio": [], "pit": [],
            "laps": [
                {"driver_number": 1, "lap_number": 1, "date_start": iso(0), "lap_duration": 8.0},
                {"driver_number": 16, "lap_number": 1, "date_start": iso(0), "lap_duration": 8.0},
            ],
            "car_data": [
                {"driver_number": d, "date": iso(i * 0.5), "speed": spd + i * 5,
                 "throttle": 90.0, "brake": 0.0, "n_gear": 6}
                for d, spd in ((1, 220.0), (16, 200.0)) for i in range(16)
            ],
        },
    }
    fx = tmp_path / "fx.json.gz"
    with gzip.open(fx, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)

    with TestClient(create_app(fx, speed=1.0)) as client:
        client.app.state.hub.runner.track = Track.from_points("Quadrado", SQUARE)
        client.app.state.hub.runner.track.turns = [{"n": 1, "name": "T1", "x": 100.0, "y": 0.0, "p": 0.25}]

        bad = client.get("/telemetry/compare?drivers=abc")
        assert bad.status_code == 400

        r = client.get("/telemetry/compare?drivers=1,16&lap=1&samples=11")
        assert r.status_code == 200
        body = r.json()
        assert body["lap"] == 1
        assert body["samples"] == 11
        assert [s["n"] for s in body["series"]] == [1, 16]
        assert len(body["corners"]) == 1
        assert body["corners"][0]["fastest_driver"] == 1
        assert len(body["sectors"]) == 3


def test_compute_sector_splits_and_compare_integration(track):
    s1 = {
        "n": 1,
        "d": [0.0, 200.0, 400.0],
        "t": [0.0, 5.0, 10.0],
        "speed": [200.0, 120.0, 280.0],
    }
    s2 = {
        "n": 16,
        "d": [0.0, 200.0, 400.0],
        "t": [0.0, 5.4, 10.6],
        "speed": [190.0, 140.0, 260.0],
    }

    assert compute_sector_splits([]) == []

    sectors = compute_sector_splits([s1, s2], track=track)
    assert len(sectors) == 3
    assert [s["name"] for s in sectors] == ["S1", "S2", "S3"]
    assert sectors[0]["p_start"] == pytest.approx(0.0)
    assert sectors[0]["p_end"] == pytest.approx(0.3333, abs=1e-4)
    assert sectors[2]["p_end"] == pytest.approx(1.0)
    assert sectors[0]["fastest_driver"] == 1
    assert sectors[0]["drivers"]["1"]["delta_t"] == pytest.approx(0.0)
    assert sectors[0]["drivers"]["16"]["delta_t"] == pytest.approx(0.267, abs=1e-3)
    assert sectors[1]["drivers"]["16"]["delta_t"] == pytest.approx(0.200, abs=1e-3)
    assert sectors[2]["drivers"]["16"]["delta_t"] == pytest.approx(0.133, abs=1e-3)
    assert sectors[0]["drivers"]["1"]["avg_speed"] == pytest.approx(173.33, abs=0.01)
    assert sectors[2]["drivers"]["1"]["avg_speed"] > sectors[2]["drivers"]["16"]["avg_speed"]

    compared = compare_telemetry_by_distance([s1, s2], track=track, samples=5)
    assert compared["sectors"] == sectors
    total_delta = sum(sec["drivers"]["16"]["delta_t"] for sec in compared["sectors"])
    assert total_delta == pytest.approx(compared["series"][1]["delta_t"][-1], abs=1e-2)


def test_summarize_telemetry_zones_and_compare_integration(track):
    assert summarize_telemetry_zones([]) == {}

    s1 = {
        "n": 1,
        "d": [0.0, 100.0, 200.0, 300.0, 400.0],
        "t": [0.0, 2.0, 4.0, 6.0, 8.0],
        "speed": [100.0, 200.0, 250.0, 300.0, 320.0],
        "throttle": [0.0, 95.0, 100.0, 100.0, 90.0],
        "brake": [100.0, 0.0, 0.0, 0.0, 10.0],
    }
    s2 = {
        "n": 16,
        "d": [0.0, 100.0, 200.0, 300.0, 400.0],
        "t": [0.0, 2.1, 4.2, 6.3, 8.4],
        "speed": [120.0, 180.0, 240.0, 280.0, 290.0],
        "throttle": [100.0, 100.0, 50.0, 80.0, 100.0],
        "brake": [0.0, 0.0, 50.0, 0.0, 0.0],
    }

    summary = summarize_telemetry_zones([s1, s2])
    assert summary["1"]["full_throttle_ratio"] == pytest.approx(0.6)
    assert summary["1"]["braking_ratio"] == pytest.approx(0.4)
    assert summary["1"]["max_speed"] == pytest.approx(320.0)
    assert summary["1"]["p95_speed"] == pytest.approx(316.0)

    assert summary["16"]["full_throttle_ratio"] == pytest.approx(0.6)
    assert summary["16"]["braking_ratio"] == pytest.approx(0.2)
    assert summary["16"]["max_speed"] == pytest.approx(290.0)
    assert summary["16"]["p95_speed"] == pytest.approx(288.0)

    compared = compare_telemetry_by_distance([s1, s2], track=track, samples=5)
    assert compared["zone_summary"] == summary
