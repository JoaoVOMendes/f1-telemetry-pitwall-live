"""Leitura de fixtures gravadas por tools/record.py.

Uma fixture é um `.json.gz` com a sessão, a janela e os endpoints brutos.
Serve para: testes determinísticos, replay offline e desenvolvimento sem rede.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .index import FrameIndex, TimeSeries


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


@dataclass
class Fixture:
    session: dict[str, Any]
    window: dict[str, str]
    endpoints: dict[str, list[dict[str, Any]]]
    recorded_at: str = ""

    # -- carga -----------------------------------------------------
    @classmethod
    def load(cls, path: str | Path) -> "Fixture":
        with gzip.open(Path(path), "rt", encoding="utf-8") as fh:
            doc = json.load(fh)
        return cls(
            session=doc["session"],
            window=doc["window"],
            endpoints=doc["endpoints"],
            recorded_at=doc.get("recorded_at", ""),
        )

    # -- tempo -----------------------------------------------------
    @property
    def date_start(self) -> datetime:
        return _parse(self.session["date_start"])

    def session_time(self, iso: str) -> float:
        """Converte um timestamp ISO em segundos de sessão."""
        return (_parse(iso) - self.date_start).total_seconds()

    # -- dados -----------------------------------------------------
    def frame(self, endpoint: str) -> list[dict[str, Any]]:
        return self.endpoints.get(endpoint, [])

    def series(
        self,
        endpoint: str,
        value: Any | None = None,
        key: str = "driver_number",
        time_field: str = "date",
    ) -> FrameIndex:
        """Indexa um endpoint por piloto e por tempo de sessão.

        `value` pode ser o nome do campo (ex.: "x") ou um callable recebendo o dict.
        Sem `value`, o valor guardado é o próprio registro.
        """
        buckets: dict[int, list[tuple[float, Any]]] = {}
        for rec in self.frame(endpoint):
            k = rec.get(key)
            ts = rec.get(time_field) or rec.get("date_start")
            if k is None or ts is None:
                continue
            if callable(value):
                v = value(rec)
            elif value is None:
                v = rec
            else:
                v = rec.get(value)
            buckets.setdefault(int(k), []).append((self.session_time(ts), v))
        return FrameIndex({k: TimeSeries.from_pairs(v) for k, v in buckets.items()})

    def span(self) -> tuple[float, float]:
        """Duração coberta pela janela gravada, em segundos de sessão."""
        return (self.session_time(self.window["from"]), self.session_time(self.window["to"]))
