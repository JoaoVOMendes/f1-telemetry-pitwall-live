from __future__ import annotations

import pytest

from app.sources.jolpica import (
    JolpicaSource,
    build_tier_b_timeline,
    merge_laps,
    parse_lap_time,
)

DOC = {
    "MRData": {
        "RaceTable": {
            "Races": [{
                "season": "2021", "round": "15",
                "raceName": "São Paulo Grand Prix",
                "Laps": [
                    {"number": "1", "Timings": [
                        {"driverId": "hamilton", "position": "1", "time": "1:30.000"},
                        {"driverId": "verstappen", "position": "2", "time": "1:31.500"},
                    ]},
                    {"number": "2", "Timings": [
                        {"driverId": "verstappen", "position": "1", "time": "1:29.000"},
                        {"driverId": "hamilton", "position": "2", "time": "1:30.500"},
                    ]},
                ],
            }]
        }
    }
}


def test_parse_lap_time_variants():
    assert parse_lap_time("1:23.456") == pytest.approx(83.456)
    assert parse_lap_time("23.456") == pytest.approx(23.456)
    assert parse_lap_time("1:02:03.400") == pytest.approx(3723.4)
    assert parse_lap_time(None) is None
    assert parse_lap_time("abc") is None


def test_timeline_builds_cumulative_times():
    tl = build_tier_b_timeline(DOC)
    laps = [e for e in tl if e.kind == "lap"]
    assert len(laps) == 4
    ham = [e for e in laps if e.payload["driver_id"] == "hamilton"]
    assert ham[0].payload["cumulative"] == pytest.approx(90.0)
    assert ham[1].payload["cumulative"] == pytest.approx(180.5)


def test_standings_are_emitted_per_lap():
    tl = build_tier_b_timeline(DOC)
    st = [e for e in tl if e.kind == "standings"]
    assert len(st) == 2
    rows = st[0].payload["rows"]
    assert rows[0]["driver_id"] == "hamilton"      # 90.0 < 91.5
    assert rows[1]["gap"] == pytest.approx(1.5)


def test_timeline_is_sorted_and_monotonic():
    tl = build_tier_b_timeline(DOC)
    assert all(tl[i].t <= tl[i + 1].t for i in range(len(tl) - 1))


def test_capabilities_are_tier_b():
    caps = JolpicaSource(DOC).capabilities
    assert caps.tier == "B"
    assert caps.location is False
    assert caps.radio is False
    assert caps.sectors == "none"


def test_empty_doc_is_safe():
    assert build_tier_b_timeline({}) == []
    assert JolpicaSource({}).duration == 0.0


# ---------------------------------------------------------------- paginação


def test_merge_laps_consolida_paginas_parciais():
    p1 = [{"number": "1", "Timings": [{"driverId": "hamilton", "time": "1:30.000"}]}]
    p2 = [{"number": "1", "Timings": [{"driverId": "verstappen", "time": "1:31.000"}]},
          {"number": "2", "Timings": [{"driverId": "hamilton", "time": "1:29.000"}]}]
    merged = merge_laps([p1, p2])
    assert [l["number"] for l in merged] == ["1", "2"]
    assert len(merged[0]["Timings"]) == 2          # os dois pilotos na volta 1
    assert merged[1]["Timings"][0]["driverId"] == "hamilton"


def test_merge_laps_nao_duplica_piloto():
    p = [{"number": "1", "Timings": [{"driverId": "a", "time": "1:00.000"}]}]
    merged = merge_laps([p, p])
    assert len(merged[0]["Timings"]) == 1


def test_standings_excluem_quem_abandonou():
    doc = {
        "laps": [
            {"number": "1", "Timings": [
                {"driverId": "a", "time": "1:30.000", "position": "1"},
                {"driverId": "b", "time": "1:31.000", "position": "2"},
            ]},
            {"number": "2", "Timings": [
                {"driverId": "b", "time": "1:30.000", "position": "1"},
            ]},
        ]
    }
    st = [e for e in build_tier_b_timeline(doc) if e.kind == "standings"]
    # na volta 2, "a" abandonou: só "b" aparece e lidera
    assert [r["driver_id"] for r in st[-1].payload["rows"]] == ["b"]
    assert st[-1].payload["rows"][0]["gap"] == 0.0


def test_aceita_dump_normalizado():
    doc = {"laps": [{"number": "1", "Timings": [
        {"driverId": "x", "time": "1:00.000", "position": "1"}]}]}
    tl = build_tier_b_timeline(doc)
    assert [e.kind for e in tl] == ["lap", "standings"]
