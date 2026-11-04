"""Testes das partes de rede e de laço — os pontos que ficaram descobertos."""

from __future__ import annotations

import gzip
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.sources.jolpica import (
    JolpicaSource,
    fetch_race,
    load,
    save,
)

T0 = datetime(2021, 11, 14, 17, 0, 0, tzinfo=timezone.utc)


def _lap(number: int, drivers: list[tuple[str, str]]):
    return {"number": str(number),
            "Timings": [{"driverId": d, "time": t, "position": str(i + 1)}
                        for i, (d, t) in enumerate(drivers)]}


def _response(laps: list[dict], total: int, offset: int, limit: int = 100) -> dict:
    return {"MRData": {
        "total": str(total), "limit": str(limit), "offset": str(offset),
        "RaceTable": {"Races": [{"season": "2021", "round": "19",
                                 "raceName": "São Paulo Grand Prix", "Laps": laps}]},
    }}


def test_fetch_race_paginates_and_merges():
    """A Jolpica pagina por timing: 100 entradas ≈ 5 voltas completas."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("results.json"):
            return httpx.Response(200, json={"MRData": {"RaceTable": {"Races": [
                {"season": "2021", "round": "19", "raceName": "Interlagos"}]}}})
        if path.endswith("pitstops.json"):
            return httpx.Response(200, json={"MRData": {"RaceTable": {"Races": [
                {"season": "2021", "round": "19", "PitStops": []}]}}})
        offset = int(request.url.params.get("offset", "0"))
        if offset == 0:
            laps = [_lap(1, [("hamilton", "1:30.000"), ("verstappen", "1:31.000")])]
        elif offset == 100:
            laps = [_lap(2, [("hamilton", "1:29.000")])]
        else:
            laps = []
        return httpx.Response(200, json=_response(laps, total=150, offset=offset))

    with httpx.Client(transport=httpx.MockTransport(handler), timeout=10) as cl:
        doc = fetch_race(2021, 19, client=cl)

    assert doc["pages"] == 2
    assert [l["number"] for l in doc["laps"]] == ["1", "2"]
    assert doc["race"]["raceName"] == "Interlagos"
    src = JolpicaSource(doc)
    assert src.duration > 0
    assert any(e.kind == "standings" for e in src.timeline())


def test_save_and_load_roundtrip(tmp_path):
    doc = {"laps": [_lap(1, [("a", "1:00.000")])], "race": {"raceName": "X"}}
    p = tmp_path / "j.json.gz"
    save(doc, p)
    assert json.loads(gzip.open(p, "rt", encoding="utf-8").read())["race"]["raceName"] == "X"
    assert load(p)["race"]["raceName"] == "X"


def test_source_from_file(tmp_path):
    doc = {"laps": [_lap(1, [("a", "1:00.000"), ("b", "1:01.000")])]}
    p = tmp_path / "j.json.gz"
    save(doc, p)
    src = JolpicaSource.from_file(p)
    assert len(src.timeline()) == 3          # 2 voltas + 1 classificação
    assert src.capabilities.tier == "B"


def test_fetch_race_without_results_is_safe():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("results.json"):
            return httpx.Response(200, json={"MRData": {"RaceTable": {"Races": []}}})
        if request.url.path.endswith("pitstops.json"):
            return httpx.Response(200, json={"MRData": {"RaceTable": {"Races": []}}})
        return httpx.Response(200, json=_response([], total=0, offset=0))

    with httpx.Client(transport=httpx.MockTransport(handler), timeout=10) as cl:
        doc = fetch_race(2021, 99, client=cl)
    assert doc["laps"] == []
    assert doc["race"] == {}


def test_http_error_propagates():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler), timeout=10) as cl:
        with pytest.raises(httpx.HTTPStatusError):
            fetch_race(2021, 19, client=cl)
