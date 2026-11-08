"""Fonte de replay — transforma uma fixture em timeline de eventos.

O relógio manda: um evento é emitido quando `clock.now()` alcança o seu tempo.
É isso que faz live e replay serem o mesmo código.
"""

from __future__ import annotations

import bisect
import time
from collections import defaultdict
from typing import Callable, Iterable

from ..clock import Clock
from ..fixture import Fixture
from .base import Capabilities, RawEvent, validate_timeline

# campo de data por endpoint
TIME_FIELD = {
    "location": "date",
    "car_data": "date",
    "position": "date",
    "intervals": "date",
    "weather": "date",
    "race_control": "date",
    "team_radio": "date",
    "laps": "date_start",
    "stints": "date_start",
    "pit": "date",
}


def _t(fx: Fixture, rec: dict, endpoint: str) -> float | None:
    f = TIME_FIELD.get(endpoint, "date")
    iso = rec.get(f) or rec.get("date")
    if iso is None:
        return None
    return fx.session_time(iso)


def build_timeline(fx: Fixture, hz: float = 5.0) -> list[RawEvent]:
    """Converte a fixture em eventos ordenados.

    `location` é agregada em lotes de 1/hz s — emitir por amostra individual
    geraria ~90 eventos/s sem ganho (o E-01 mostrou que a 5,6 Hz já se interpola).
    """
    ev: list[RawEvent] = []
    _dropped = 0

    # Indexa telemetria de DRS de `car_data` para associar à posição dos carros
    drs_times: dict[int, list[float]] = {}
    drs_vals: dict[int, list[int]] = {}
    for rec in fx.frame("car_data"):
        ts = rec.get("date")
        if not ts:
            continue
        t_cd = fx.session_time(ts)
        if t_cd < 0:
            continue
        try:
            dn = int(rec["driver_number"])
            drs_times.setdefault(dn, []).append(t_cd)
            drs_vals.setdefault(dn, []).append(int(rec.get("drs", 0)))
        except (KeyError, ValueError, TypeError):
            continue

    def _get_car_drs(dn: int, t_pos: float) -> int:
        times = drs_times.get(dn)
        vals = drs_vals.get(dn)
        if not times or not vals:
            return 0
        idx = bisect.bisect_right(times, t_pos) - 1
        if idx < 0 or idx >= len(vals) or abs(t_pos - times[idx]) > 1.5:
            return 0
        return vals[idx]

    # --- posições em lotes com interpolação contínua (elimina travamentos e saltos) ---
    driver_locs: dict[int, list[tuple[float, float, float]]] = defaultdict(list)
    for rec in fx.frame("location"):
        t = _t(fx, rec, "location")
        if t is None or t < 0:
            continue
        try:
            dn = int(rec["driver_number"])
            driver_locs[dn].append((t, float(rec["x"]), float(rec["y"])))
        except (KeyError, ValueError, TypeError):
            continue

    driver_times: dict[int, list[float]] = {}
    driver_xs: dict[int, list[float]] = {}
    driver_ys: dict[int, list[float]] = {}
    for n, pts in driver_locs.items():
        pts.sort(key=lambda x: x[0])
        driver_times[n] = [p[0] for p in pts]
        driver_xs[n] = [p[1] for p in pts]
        driver_ys[n] = [p[2] for p in pts]

    if driver_locs:
        all_t = [p[0] for pts in driver_locs.values() for p in pts]
        k_min = round(min(all_t) * hz)
        k_max = round(max(all_t) * hz)

        for k in range(k_min, k_max + 1):
            t_bucket = round(k / hz, 6)
            cars = []
            for n, times in driver_times.items():
                if t_bucket < times[0] or t_bucket > times[-1]:
                    continue
                idx = bisect.bisect_right(times, t_bucket) - 1
                if idx >= len(times) - 1:
                    x, y = driver_xs[n][-1], driver_ys[n][-1]
                elif idx < 0:
                    x, y = driver_xs[n][0], driver_ys[n][0]
                else:
                    t0_seg, t1_seg = times[idx], times[idx + 1]
                    alpha = (t_bucket - t0_seg) / (t1_seg - t0_seg) if t1_seg > t0_seg else 0.0
                    x = driver_xs[n][idx] + alpha * (driver_xs[n][idx + 1] - driver_xs[n][idx])
                    y = driver_ys[n][idx] + alpha * (driver_ys[n][idx + 1] - driver_ys[n][idx])

                cars.append({
                    "n": n,
                    "x": float(x),
                    "y": float(y),
                    "drs": _get_car_drs(n, t_bucket),
                })

            if cars:
                cars.sort(key=lambda c: c["n"])
                ev.append(RawEvent(t=t_bucket, kind="positions", payload=cars))

    # --- eventos pontuais ---
    # /intervals repete a mesma informação a ~5,6 Hz por piloto. 1 Hz basta para
    # a torre e derruba o volume em ~6x sem perder nenhuma mudança relevante.
    last_emitted: dict[int, float] = {}

    # /stints não tem campo de data: o instante é derivado da volta em que começa.
    lap_start_time: dict[tuple[int, int], float] = {}
    for rec in fx.frame("laps"):
        tl = _t(fx, rec, "laps")
        if tl is None or tl < 0:
            continue
        try:
            lap_start_time[(int(rec["driver_number"]), int(rec.get("lap_number") or 0))] = tl
        except (KeyError, TypeError, ValueError):
            continue

    for endpoint, kind in (
        ("position", "position"),
        ("weather", "weather"),
        ("race_control", "race_control"),
        ("team_radio", "radio"),
        ("laps", "lap"),
        ("pit", "pit"),
        ("stints", "stint"),
        ("intervals", "intervals"),
    ):
        for rec in fx.frame(endpoint):
            if endpoint == "stints":
                try:
                    key = (int(rec["driver_number"]), int(rec.get("lap_start") or 0))
                except (KeyError, TypeError, ValueError):
                    continue
                t = lap_start_time.get(key)
            else:
                t = _t(fx, rec, endpoint)
            if t is None:
                continue
            if t < 0:
                _dropped += 1
                continue
            if endpoint == "intervals":
                key = int(rec.get("driver_number", -1))
                if t - last_emitted.get(key, -1e9) < 1.0:
                    continue
                last_emitted[key] = t
            ev.append(RawEvent(t=t, kind=kind, payload=rec))

    ev.sort(key=lambda e: (e.t, e.kind))
    return validate_timeline(ev)


class ReplaySource:
    """Emite a timeline conforme o relógio avança."""

    def __init__(self, fixture: Fixture, hz: float = 5.0) -> None:
        self.fixture = fixture
        self._events = build_timeline(fixture, hz=hz)

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(
            tier="A", telemetry=True, location=True, radio=True,
            weather=True, sectors="derived", tyre=True,
        )

    def timeline(self) -> list[RawEvent]:
        return list(self._events)

    @property
    def duration(self) -> float:
        return self._events[-1].t - self._events[0].t if self._events else 0.0

    # -- execução ---------------------------------------------------
    def emit_until(self, clock: Clock, cursor: int, until: float | None = None):
        """Emite todos os eventos devidos. Retorna (novo_cursor, eventos)."""
        out: list[RawEvent] = []
        n = len(self._events)
        now = clock.now()
        while cursor < n and self._events[cursor].t <= now:
            out.append(self._events[cursor])
            cursor += 1
        return cursor, out

    def run(
        self,
        clock: Clock,
        on_event: Callable[[RawEvent], None],
        until: float | None = None,
        poll: float = 0.01,
        max_events: int | None = None,
        cursor: int = 0,
    ) -> int:
        """Loop de replay em tempo real. Retorna quantos eventos foram emitidos."""
        total = 0
        alive = getattr(clock, "playing", True)
        while cursor < len(self._events):
            cursor, batch = self.emit_until(clock, cursor)
            for e in batch:
                on_event(e)
                total += 1
                if max_events is not None and total >= max_events:
                    return total
            if not alive:
                break
            if until is not None and clock.now() >= until:
                break
            time.sleep(poll)
        return total

    def run_virtual(self, on_event: Callable[[RawEvent], None],
                    limit: int | None = None) -> int:
        """Emite tudo de uma vez, sem relógio. Determinístico — usado em testes."""
        n = 0
        for e in self._events:
            if limit is not None and n >= limit:
                break
            on_event(e)
            n += 1
        return n
