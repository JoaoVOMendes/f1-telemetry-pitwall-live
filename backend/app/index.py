"""Índice temporal — busca O(log n) sobre numpy, sem pandas no caminho quente.

O loop de broadcast lê daqui e só faz `send`. Nenhum SELECT, nenhum await de rede.

Referência: ARQUITETURA_TECNICA.md §2.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Iterator, Sequence

import numpy as np


@dataclass(frozen=True)
class TimeSeries:
    """Série indexada por tempo de sessão.

    Invariante: `t` é estritamente crescente. Construir fora de ordem é erro
    de programação, não condição de runtime — por isso falha alto.
    """

    t: np.ndarray
    v: list[Any]

    def __post_init__(self) -> None:
        if len(self.t) != len(self.v):
            raise ValueError(f"t ({len(self.t)}) e v ({len(self.v)}) divergem")
        if len(self.t) > 1 and not np.all(np.diff(self.t) > 0):
            raise ValueError("t deve ser estritamente crescente")

    # -- construção ------------------------------------------------
    @classmethod
    def from_pairs(cls, pairs: Iterable[tuple[float, Any]]) -> "TimeSeries":
        items = sorted(pairs, key=lambda p: p[0])
        ts, vs = [], []
        for t, v in items:
            if ts and t == ts[-1]:
                vs[-1] = v          # último vence em empate
                continue
            ts.append(float(t))
            vs.append(v)
        return cls(np.asarray(ts, dtype=np.float64), vs)

    def __len__(self) -> int:
        return len(self.v)

    # -- consulta --------------------------------------------------
    def at(self, t: float) -> Any | None:
        """Último valor com tempo <= t."""
        i = int(np.searchsorted(self.t, t, side="right")) - 1
        return None if i < 0 else self.v[i]

    def before(self, t: float) -> tuple[float, Any] | None:
        i = int(np.searchsorted(self.t, t, side="left")) - 1
        return None if i < 0 else (float(self.t[i]), self.v[i])

    def after(self, t: float) -> tuple[float, Any] | None:
        i = int(np.searchsorted(self.t, t, side="right"))
        return None if i >= len(self.t) else (float(self.t[i]), self.v[i])

    def between(self, a: float, b: float) -> tuple[np.ndarray, list[Any]]:
        i, j = np.searchsorted(self.t, [a, b])
        return self.t[i:j], self.v[i:j]

    def span(self) -> tuple[float, float]:
        if not len(self.v):
            return (0.0, 0.0)
        return (float(self.t[0]), float(self.t[-1]))

    def __iter__(self) -> Iterator[tuple[float, Any]]:
        return iter(zip(self.t.tolist(), self.v))


class FrameIndex:
    """Conjunto de séries por chave (ex.: por driver_number)."""

    def __init__(self, series: dict[int, TimeSeries] | None = None) -> None:
        self._s: dict[int, TimeSeries] = dict(series or {})

    def add(self, key: int, series: TimeSeries) -> None:
        self._s[key] = series

    def keys(self) -> Sequence[int]:
        return list(self._s)

    def at(self, key: int, t: float) -> Any | None:
        s = self._s.get(key)
        return None if s is None else s.at(t)

    def between(self, key: int, a: float, b: float):
        s = self._s.get(key)
        if s is None:
            return np.asarray([]), []
        return s.between(a, b)
