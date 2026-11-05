"""Runner de sessão — liga fixture → relógio → torre → mensagens do contrato.

É o coração do servidor: um único objeto compartilhado por todos os clientes
(o app é local e de usuário único — ver D-10).
"""

from __future__ import annotations

import os
import re
import time
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .clock import ReplayClock
from .contracts import (
    CarPos,
    Fidelity,
    Hello,
    Positions,
    SessionMeta,
    Span,
    Telemetry,
    TelemetrySeries,
    Timing,
    TrackMeta,
    TowerRow,
)
from .domain.roster import build_roster
from .domain.tower import Tower
from .domain.track import Track
from .fixture import Fixture
from .sources.replay import ReplaySource


@dataclass
class RunnerStats:
    events_emitted: int = 0
    messages_sent: int = 0
    started_at: float = field(default_factory=time.time)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _load_track(fixture_path: str | Path, circuit: str) -> Track | None:
    """Procura `data/tracks/<circuito>.json`. Sem traçado, o mapa roda sem `p`."""
    env = os.environ.get("PITWALL_TRACK")
    if env:
        p = Path(env)
        return Track.load(p) if p.exists() else None

    data_dir = Path(fixture_path).resolve().parents[1]
    tracks = data_dir / "tracks"
    cand = tracks / f"{_slug(circuit)}.json"
    if cand.exists():
        return Track.load(cand)
    if tracks.is_dir():
        for f in tracks.glob("*.json"):
            try:
                t = Track.load(f)
            except Exception:
                continue
            if t.circuit.lower() == circuit.lower():
                return t
    return None


class Runner:
    """Estado vivo de uma sessão em replay."""

    TICK = 0.05                 # granularidade do loop de emissão (s)
    TIMING_EVERY = 0.5          # a torre não precisa de 5 Hz

    def __init__(self, fixture_path: str | Path, speed: float = 1.0,
                 start: float | None = None) -> None:
        self.fixture = Fixture.load(fixture_path)
        self.source = ReplaySource(self.fixture, hz=5.0)
        self.events = self.source.timeline()
        self.roster = build_roster(self.fixture.frame("drivers"))
        self.tower = Tower(self.roster)
        self.track = _load_track(fixture_path, self.fixture.session["circuit"])
        self.units_to_m = 0.1      # unidades OpenF1 → metros (validado no E-01)

        first = self.events[0].t if self.events else 0.0
        window_start, _ = self.fixture.span()
        # começa onde há movimento de pista, não no primeiro evento da sessão
        t_start = start if start is not None else max(first, window_start)

        self.clock = ReplayClock(start=t_start, rate=speed)
        self.cursor = 0
        self.stats = RunnerStats()
        self._last_timing = -1e9
        self._last_positions: list[CarPos] = []
        self._tel_time: dict[int, list[float]] = {}
        self._tel_fields: dict[int, dict[str, list[float]]] = {}
        self._build_telemetry_index()
        self.seek(t_start)          # reconstrói o estado até o ponto de partida

    # -- ciclo de vida ---------------------------------------------
    def play(self) -> None:
        self.clock.play()

    def pause(self) -> None:
        self.clock.pause()

    def seek(self, t: float) -> None:
        """Reposiciona o replay reconstruindo o estado até `t`.

        Também recompõe as **posições** e libera a próxima torre: sem isso, um
        seek pausado deixaria a tela mostrando o estado anterior ao salto.
        """
        t = max(0.0, float(t))
        self.cursor = 0
        self.tower = Tower(self.roster)
        last_pos: list[dict] | None = None
        for e in self.events:
            if e.t > t:
                break
            self.tower.feed(e)
            if e.kind == "positions":
                last_pos = e.payload
            self.cursor += 1
        if last_pos is not None:
            self._last_positions = [
                CarPos(n=c["n"], x=c["x"], y=c["y"], p=self._progress(c["x"], c["y"]))
                for c in last_pos
            ]
        self._last_timing = -1e9      # força a emissão da torre no próximo tick
        self.clock.seek(t)
        self.stats.events_emitted = self.cursor

    def set_rate(self, x: float) -> None:
        self.clock.set_rate(x)

    # -- mensagens --------------------------------------------------
    @property
    def span(self) -> tuple[float, float] | None:
        """Faixa navegável: a janela gravada, não o extremo da timeline.

        `laps` e `intervals` cobrem a corrida inteira, então o último evento fica
        horas à frente do último dado de posição. Usar o extremo da timeline daria
        um scrubber em que 95% do curso é vazio — a janela é o que existe de fato.
        """
        lo, hi = self.fixture.span()
        if hi > lo:
            return (lo, hi)
        if not self.events:
            return None
        return (self.events[0].t, self.events[-1].t)

    def hello(self) -> Hello:
        s = self.fixture.session
        return Hello(
            t=self.clock.now(),
            session=SessionMeta(
                session_key=s["session_key"],
                year=s["year"],
                circuit=s["circuit"],
                session_name=s["session_name"],
                date_start=s["date_start"],
                tier="A",
            ),
            roster=list(self.roster.values()),
            track=(
                TrackMeta(
                    circuit=self.track.circuit,
                    length_m=self.track.length_m,
                    splits_m=list(self.track.splits_m),
                    drs_zones=[list(z) for z in self.track.drs_zones],
                )
                if self.track
                else None
            ),
            fidelity=Fidelity(
                tier="A", sectors="derived", telemetry_hz=5.6,
                radio=True, drs=True, tyre=True,
            ),
            span=Span(start=sp[0], end=sp[1]) if (sp := self.span) else None,
        )

    # -- telemetria -------------------------------------------------
    def _build_telemetry_index(self) -> None:
        """Indexa `car_data` por piloto, uma vez. Serve o canal sob demanda."""
        per: dict[int, list[tuple[float, dict]]] = {}
        for rec in self.fixture.frame("car_data"):
            ts = rec.get("date")
            if not ts:
                continue
            try:
                n = int(rec["driver_number"])
            except (KeyError, TypeError, ValueError):
                continue
            t = self.fixture.session_time(ts)
            if t < 0:
                continue
            per.setdefault(n, []).append((t, rec))

        for n, items in per.items():
            items.sort(key=lambda x: x[0])
            self._tel_time[n] = [t for t, _ in items]
            self._tel_fields[n] = {
                field: [float(r.get(field) or 0.0) for _, r in items]
                for field in ("speed", "throttle", "brake", "n_gear")
            }

    def telemetry_window(self, drivers: list[int], frm: float, to: float,
                         max_points: int = 400) -> Telemetry:
        """Recorta a telemetria de cada piloto e devolve no contrato.

        Decimação uniforme: uma volta tem ~500 amostras; 400 pontos por série
        é folgado para o gráfico e mantém o payload em poucos KB.
        """
        series: list[TelemetrySeries] = []
        for n in drivers:
            times = self._tel_time.get(n)
            if not times:
                continue
            lo = bisect_left(times, frm)
            hi = bisect_right(times, to)
            if hi - lo < 2:
                continue
            step = max(1, (hi - lo) // max_points)
            idx = range(lo, hi, step)
            flds = self._tel_fields[n]
            series.append(TelemetrySeries(
                n=n,
                t=[round(times[i], 3) for i in idx],
                speed=[flds["speed"][i] for i in idx],
                throttle=[flds["throttle"][i] for i in idx],
                brake=[flds["brake"][i] for i in idx],
                gear=[flds["n_gear"][i] for i in idx],
            ))
        return Telemetry(frm=frm, to=to, series=series)

    def snapshot_messages(self) -> list[Any]:
        """Estado atual, para um cliente que acabou de conectar não esperar o próximo tick."""
        now = self.clock.now()
        out: list[Any] = []
        if self._last_positions:
            out.append(Positions(t=now, cars=list(self._last_positions)))
        rows = [TowerRow(**r.model_dump()) for r in self.tower.snapshot(now=now)]
        out.append(Timing(t=now, rows=rows))
        return out

    def _progress(self, x: float, y: float) -> float:
        if self.track is None:
            return 0.0
        return self.track.progress(x * self.units_to_m, y * self.units_to_m)

    def step(self) -> list[Any]:
        """Emite o que estiver no passado do relógio. Retorna mensagens do contrato."""
        out: list[Any] = []
        cursor, batch = self.source.emit_until(self.clock, self.cursor)
        self.cursor = cursor

        for e in batch:
            self.tower.feed(e)
            self.stats.events_emitted += 1
            if e.kind == "positions":
                cars = [
                    CarPos(n=c["n"], x=c["x"], y=c["y"],
                           p=self._progress(c["x"], c["y"]))
                    for c in e.payload
                ]
                self._last_positions = cars
                out.append(Positions(t=e.t, cars=cars))

        now = self.clock.now()
        if now - self._last_timing >= self.TIMING_EVERY:
            self._last_timing = now
            rows = [
                TowerRow(**r.model_dump())
                for r in self.tower.snapshot(now=now)
            ]
            out.append(Timing(t=now, rows=rows))
        return out

    @property
    def finished(self) -> bool:
        return self.cursor >= len(self.events)

    def state(self) -> dict[str, Any]:
        return {
            "playing": self.clock.playing,
            "rate": self.clock.rate,
            "t": round(self.clock.now(), 3),
            "events_total": len(self.events),
            "events_emitted": self.stats.events_emitted,
            "finished": self.finished,
            "drivers": len(self.roster),
            "circuit": self.fixture.session["circuit"],
        }
