"""Saúde das fontes — o que evita "GP travado" ser confundido com bandeira vermelha.

Cada endpoint tem um lag (agora − último dado recebido). A UI mostra isso no
topo: um pit wall que não sabe se está atrasado é pior que um desligado.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .contracts import SourceHealth


@dataclass
class _Endpoint:
    last_seen: float | None = None
    last_lag_ms: int = 0
    ok: bool = True
    errors: int = 0


@dataclass
class HealthMonitor:
    """Coleta lag e falhas por endpoint."""

    warn_ms: int = 2_000
    fail_ms: int = 10_000
    clock: callable = time.time
    _eps: dict[str, _Endpoint] = field(default_factory=dict)

    def record(self, endpoint: str, data_time: float, now: float | None = None) -> None:
        t = self.clock() if now is None else now
        ep = self._eps.setdefault(endpoint, _Endpoint())
        ep.last_seen = data_time
        ep.last_lag_ms = max(0, int((t - data_time) * 1000))
        ep.ok = ep.last_lag_ms < self.fail_ms

    def error(self, endpoint: str) -> None:
        ep = self._eps.setdefault(endpoint, _Endpoint())
        ep.errors += 1
        ep.ok = False

    def snapshot(self, now: float | None = None) -> list[SourceHealth]:
        t = self.clock() if now is None else now
        out: list[SourceHealth] = []
        for name, ep in sorted(self._eps.items()):
            lag = ep.last_lag_ms
            if ep.last_seen is not None:
                lag = max(0, int((t - ep.last_seen) * 1000))
            out.append(SourceHealth(endpoint=name, lag_ms=lag,
                                    ok=ep.ok and lag < self.fail_ms))
        return out

    def worst_lag_ms(self, now: float | None = None) -> int:
        return max((h.lag_ms for h in self.snapshot(now)), default=0)

    def is_degraded(self, now: float | None = None) -> bool:
        return any(not h.ok for h in self.snapshot(now))