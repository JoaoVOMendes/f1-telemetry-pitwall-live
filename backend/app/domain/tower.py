"""Timing Tower — o painel que valida o contrato inteiro.

Consome eventos de replay/live de forma incremental e produz um retrato
consistente a qualquer instante.

Referência: ARQUITETURA_TECNICA.md §5 (setores derivados) e §10 (roster).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..contracts import Driver, TowerRow
from ..sources.base import RawEvent

_NUM = re.compile(r"^\+?(\d+(?:\.\d+)?)$")
_CLOCK = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")


@dataclass(frozen=True)
class Gap:
    """Resultado do parse de um gap da OpenF1."""

    seconds: float | None
    lapped: bool = False
    raw: str = ""

    @property
    def known(self) -> bool:
        return self.seconds is not None


def parse_gap(value: Any) -> Gap:
    """Converte `"+1.234"`, `"+1 LAP"`, `"1:02.334"`, `None` e `""`."""
    if value is None:
        return Gap(None, raw="")
    s = str(value).strip()
    if not s or s in {"-", "—"}:
        return Gap(None, raw=s)
    if "LAP" in s.upper():
        return Gap(None, lapped=True, raw=s)
    s = s.lstrip("+")

    m = _NUM.match("+" + s) if not s.startswith("+") else _NUM.match(s)
    if m:
        return Gap(float(m.group(1)), raw=value if isinstance(value, str) else str(value))

    m = _CLOCK.match(s)
    if m:
        h, mm, ss = m.groups()
        total = (int(h) * 3600 if h else 0) + int(mm) * 60 + float(ss)
        return Gap(total, raw=s)
    return Gap(None, raw=s)


@dataclass
class _DriverState:
    position: int | None = None
    gap_leader: Gap = field(default_factory=lambda: Gap(None))
    gap_ahead: Gap = field(default_factory=lambda: Gap(None))
    lap: int = 0
    last_lap: float | None = None
    sectors: list[float | None] = field(default_factory=lambda: [None, None, None])
    best_sectors: list[float | None] = field(default_factory=lambda: [None, None, None])
    stints: list[tuple[int, str]] = field(default_factory=list)
    in_pit: bool = False
    status: str = "RUN"


class Tower:
    """Estado incremental da torre de cronometragem."""

    # Um piloto sem nenhum evento por este tempo é considerado fora da corrida.
    STALE_AFTER_S = 120.0

    def __init__(self, roster: dict[int, Driver]) -> None:
        self.roster = roster
        self.state: dict[int, _DriverState] = {n: _DriverState() for n in roster}
        self.session_best: list[float | None] = [None, None, None]
        self._last_seen: dict[int, float] = {}
        self._now: float = 0.0

    # -- ingestão ---------------------------------------------------
    def feed(self, e: RawEvent) -> None:
        self._now = max(self._now, e.t)
        handler = getattr(self, f"_on_{e.kind}", None)
        if handler is not None:
            handler(e.payload)
        if isinstance(e.payload, dict):
            try:
                n = int(e.payload["driver_number"])
            except (KeyError, TypeError, ValueError):
                return
            self._last_seen[n] = max(self._last_seen.get(n, -1e9), e.t)

    def feed_all(self, events: list[RawEvent], until: float | None = None) -> None:
        for e in events:
            if until is not None and e.t > until:
                break
            self.feed(e)

    def _st(self, n: Any) -> _DriverState | None:
        try:
            key = int(n)
        except (TypeError, ValueError):
            return None
        return self.state.get(key)

    def _on_intervals(self, p: dict) -> None:
        st = self._st(p.get("driver_number"))
        if st is None:
            return
        st.gap_ahead = parse_gap(p.get("interval"))
        st.gap_leader = parse_gap(p.get("gap_to_leader"))

    def _on_position(self, p: dict) -> None:
        st = self._st(p.get("driver_number"))
        if st is not None and p.get("position") is not None:
            st.position = int(p["position"])

    def _on_stint(self, p: dict) -> None:
        st = self._st(p.get("driver_number"))
        if st is None:
            return
        try:
            start = int(p.get("lap_start") or 0)
        except (TypeError, ValueError):
            return
        compound = (p.get("compound") or "?").upper()[:1]
        if st.stints and st.stints[-1][0] == start:
            st.stints[-1] = (start, compound)
        else:
            st.stints.append((start, compound))

    def _on_lap(self, p: dict) -> None:
        st = self._st(p.get("driver_number"))
        if st is None:
            return
        st.lap = int(p.get("lap_number") or st.lap)
        dur = p.get("lap_duration")
        if dur is not None:
            st.last_lap = float(dur)
        secs = [p.get(f"duration_sector_{i}") for i in (1, 2, 3)]
        if any(s is not None for s in secs):
            for i, s in enumerate(secs):
                if s is None:
                    continue
                st.sectors[i] = float(s)
                pb = st.best_sectors[i]
                if pb is None or s < pb:
                    st.best_sectors[i] = float(s)
                sb = self.session_best[i]
                if sb is None or s < sb:
                    self.session_best[i] = float(s)

    def _on_pit(self, p: dict) -> None:
        st = self._st(p.get("driver_number"))
        if st is not None:
            st.in_pit = True

    # -- leitura ----------------------------------------------------
    def _tyre(self, st: _DriverState) -> tuple[str | None, int]:
        if not st.stints:
            return None, 0
        start, compound = st.stints[-1]
        age = max(0, st.lap - start + 1) if st.lap else 0
        return compound, age

    def _sector_states(self, st: _DriverState) -> list[str]:
        out: list[str] = []
        for i, s in enumerate(st.sectors):
            if s is None:
                out.append("none")
            elif s == self.session_best[i]:
                out.append("best")
            elif s == st.best_sectors[i]:
                out.append("personal")
            else:
                out.append("slower")
        return out

    def is_out(self, n: int, now: float | None = None) -> bool:
        t = self._now if now is None else now
        last = self._last_seen.get(n)
        return last is not None and (t - last) > self.STALE_AFTER_S

    def snapshot(self, now: float | None = None) -> list[TowerRow]:
        t = self._now if now is None else now
        rows: list[TowerRow] = []
        for n, st in self.state.items():
            drv = self.roster[n]
            compound, age = self._tyre(st)
            out = self.is_out(n, t)
            rows.append(
                TowerRow(
                    n=n,
                    code=drv.code,
                    pos=st.position,
                    gap_leader=None if out else st.gap_leader.seconds,
                    gap_ahead=None if out else st.gap_ahead.seconds,
                    lap=st.lap,
                    compound=compound if compound in {"S", "M", "H", "I", "W"} else None,
                    tyre_age=age,
                    last_lap=st.last_lap,
                    sectors=list(st.sectors),
                    sector_state=self._sector_states(st),
                    in_pit=1 if st.in_pit else 0,
                    status="OUT" if out else st.status,
                )
            )
        rows.sort(key=lambda r: (r.status == "OUT", r.pos is None, r.pos or 999, r.code))
        return rows
