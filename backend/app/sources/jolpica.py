"""Fonte Tier B — Jolpica (sucessor do Ergast).

Cobre 1950 → hoje, mas entrega apenas cronometragem: voltas, posições e pit stops.
Sem GPS, sem rádio, sem pneus. O contrato declara isso em `Capabilities`.

Referência: VIABILIDADE_E_FIDELIDADE.md §2.2.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any, Iterable

import httpx

from .base import Capabilities, RawEvent, validate_timeline

BASE = "https://api.jolpi.ca/ergast/f1"
UA = {"User-Agent": "f1-pitwall/0.1"}


# ------------------------------------------------------------------ parsing


def parse_lap_time(value: str | None) -> float | None:
    """'1:23.456' -> 83.456 · '23.456' -> 23.456 · '1:02:03.4' -> 3723.4"""
    if not value:
        return None
    parts = value.strip().split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return total


def _laps(doc: dict) -> list[dict]:
    """Aceita o dump normalizado (`{"laps": [...]}`) ou o MRData cru."""
    if isinstance(doc.get("laps"), list):
        return doc["laps"]
    races = doc.get("MRData", {}).get("RaceTable", {}).get("Races", [])
    return races[0].get("Laps", []) if races else []


def merge_laps(pages: Iterable[list[dict]]) -> list[dict]:
    """Consolida páginas de voltas — cada página traz voltas parciais.

    A Jolpica pagina por *timing* (uma entrada por piloto por volta), não por
    volta. Uma página de `limit=100` costuma trazer 5 voltas completas.
    """
    by_number: dict[int, list[dict]] = {}
    for page in pages:
        for lap in page:
            n = int(lap.get("number", 0))
            by_number.setdefault(n, [])
            seen = {t.get("driverId") for t in by_number[n]}
            for tm in lap.get("Timings", []):
                if tm.get("driverId") not in seen:
                    by_number[n].append(tm)
    return [{"number": str(n), "Timings": by_number[n]} for n in sorted(by_number)]


def build_tier_b_timeline(doc: dict) -> list[RawEvent]:
    """Converte um dump Jolpica em eventos de sessão.

    O tempo de sessão é reconstruído somando os tempos de volta por piloto —
    o Ergast/Jolpica não traz timestamp absoluto.

    Cuidado com o abandono: quem parou na volta 40 tem tempo cumulativo *menor*
    e apareceria "na frente". Por isso a classificação só inclui pilotos que
    completaram a volta corrente.
    """
    cum: dict[str, float] = {}
    last_lap: dict[str, int] = {}
    events: list[RawEvent] = []

    for lap in _laps(doc):
        number = int(lap.get("number", 0))
        for tm in lap.get("Timings", []):
            drv = tm.get("driverId", "?")
            dt = parse_lap_time(tm.get("time"))
            if dt is None:
                continue
            cum[drv] = cum.get(drv, 0.0) + dt
            last_lap[drv] = number
            events.append(
                RawEvent(
                    t=round(cum[drv], 3),
                    kind="lap",
                    payload={
                        "driver_id": drv,
                        "lap": number,
                        "lap_time": dt,
                        "cumulative": round(cum[drv], 3),
                        "position": int(tm.get("position", 0)) or None,
                    },
                )
            )

        # classificação: apenas quem completou esta volta
        running = {d: t for d, t in cum.items() if last_lap.get(d) == number}
        if running:
            order = sorted(running.items(), key=lambda kv: kv[1])
            leader = order[0][1]
            events.append(
                RawEvent(
                    t=round(max(running.values()), 3),
                    kind="standings",
                    payload={
                        "lap": number,
                        "rows": [
                            {"driver_id": d, "gap": round(t - leader, 3)}
                            for d, t in order
                        ],
                    },
                )
            )

    events.sort(key=lambda e: (e.t, e.kind))
    return validate_timeline(events)


# ------------------------------------------------------------------ fetch


def _paginate(cl: httpx.Client, path: str, page: int = 100,
              max_pages: int = 80) -> list[list[dict]]:
    """Baixa todas as páginas de um endpoint que pagina por timing."""
    out: list[list[dict]] = []
    offset = 0
    for _ in range(max_pages):
        r = cl.get(f"{BASE}/{path}", params={"limit": page, "offset": offset})
        r.raise_for_status()
        md = r.json()["MRData"]
        races = md.get("RaceTable", {}).get("Races", [])
        chunk = races[0].get("Laps", []) if races else []
        if not chunk:
            break
        out.append(chunk)
        offset += page
        if offset >= int(md.get("total") or 0):
            break
    return out


def fetch_race(year: int, rnd: int, *, client: httpx.Client | None = None) -> dict:
    """Baixa uma corrida inteira, já paginada e normalizada."""
    own = client is None
    cl = client or httpx.Client(timeout=60.0, headers=UA)
    try:
        res = cl.get(f"{BASE}/{year}/{rnd}/results.json")
        res.raise_for_status()
        results = res.json()["MRData"]["RaceTable"]["Races"]

        pits = cl.get(f"{BASE}/{year}/{rnd}/pitstops.json", params={"limit": 200})
        pits.raise_for_status()
        pit_list = pits.json()["MRData"]["RaceTable"]["Races"]

        pages = _paginate(cl, f"{year}/{rnd}/laps.json")
        laps = merge_laps(pages)

        return {
            "race": results[0] if results else {},
            "laps": laps,
            "results": results,
            "pitstops": pit_list,
            "pages": len(pages),
        }
    finally:
        if own:
            cl.close()


def save(doc: dict, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)


def load(path: str | Path) -> dict:
    with gzip.open(Path(path), "rt", encoding="utf-8") as fh:
        return json.load(fh)


# ------------------------------------------------------------------ fonte


class JolpicaSource:
    """Fonte Tier B a partir de um dump local."""

    def __init__(self, doc: dict) -> None:
        self.doc = doc
        self._events = build_tier_b_timeline(doc)

    @classmethod
    def from_file(cls, path: str | Path) -> "JolpicaSource":
        return cls(load(path))

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(
            tier="B", telemetry=False, location=False, radio=False,
            weather=False, sectors="none", tyre=False,
        )

    def timeline(self) -> list[RawEvent]:
        return list(self._events)

    @property
    def duration(self) -> float:
        return self._events[-1].t if self._events else 0.0
