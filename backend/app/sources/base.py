"""Interface de fonte de dados — live e replay são a mesma coisa.

Referência: ARQUITETURA_TECNICA.md §12.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class RawEvent:
    """Evento carimbado em tempo de sessão (segundos)."""

    t: float
    kind: str
    payload: Any = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Capabilities:
    tier: str = "A"
    telemetry: bool = False
    location: bool = False
    radio: bool = False
    weather: bool = False
    sectors: str = "none"      # exact | derived | none
    tyre: bool = False


@runtime_checkable
class LiveSource(Protocol):
    """Qualquer coisa que produza eventos de sessão."""

    @property
    def capabilities(self) -> Capabilities: ...

    def timeline(self) -> list[RawEvent]: ...


class TimelineError(ValueError):
    pass


def validate_timeline(events: list[RawEvent]) -> list[RawEvent]:
    """Garante ordenação e tempo não-negativo. Falha alto — é erro de programação."""
    last = -1e18
    for e in events:
        if e.t < last:
            raise TimelineError(f"timeline fora de ordem em t={e.t} (anterior {last})")
        if e.t < 0:
            raise TimelineError(f"tempo negativo: {e.t}")
        last = e.t
    return events
