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
    Radio,
    RadioItem,
    RaceControl,
    RaceControlEvent,
    SessionMeta,
    Span,
    StrategyItem,
    StrategyMsg,
    Telemetry,
    TelemetrySeries,
    Timing,
    TrackMeta,
    TowerRow,
    Weather,
    WeatherMsg,
)
from .domain.roster import build_roster
from .domain.radio import RadioManager
from .domain.strategy import StrategyEngine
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
        self.radio_mgr = RadioManager()
        self.strategy_engine = StrategyEngine(circuit=self.fixture.session.get("circuit", "mexico_city"))
        self.track = _load_track(fixture_path, self.fixture.session["circuit"])
        self.units_to_m = 0.1      # unidades OpenF1 → metros (validado no E-01)

        pos_events = [e for e in self.events if e.kind == "positions"]
        self._pos_span = (pos_events[0].t, pos_events[-1].t) if pos_events else None
        first_pos = pos_events[0].t if pos_events else None
        first = first_pos if first_pos is not None else (self.events[0].t if self.events else 0.0)
        window_start, _ = self.fixture.span()
        # começa onde há movimento de pista de fato
        t_start = start if start is not None else (first_pos if first_pos is not None else max(first, window_start))

        self.clock = ReplayClock(start=t_start, rate=speed)
        self.cursor = 0
        self.stats = RunnerStats()
        self._last_timing = -1e9
        self._last_positions: list[CarPos] = []
        self._last_weather: Weather | None = None
        self._rc_history: list[RaceControl] = []
        self._tel_time: dict[int, list[float]] = {}
        self._tel_dist: dict[int, list[float]] = {}
        self._tel_fields: dict[int, dict[str, list[float]]] = {}
        self._laps_by_driver: dict[int, list[dict[str, Any]]] = {}
        self._loc_times: dict[int, list[float]] = {}
        self._loc_xy: dict[int, list[tuple[float, float]]] = {}
        self._loc_p_cache: dict[tuple[int, int], float] = {}
        self._radio_history: list[Radio] = []
        self._build_telemetry_index()
        self._build_location_index()

        self.seek(t_start)          # reconstrói o estado até o ponto de partida

    # -- ciclo de vida ---------------------------------------------
    def play(self) -> None:
        self.clock.play()

    def pause(self) -> None:
        self.clock.pause()

    def _parse_race_control(self, p: dict[str, Any]) -> RaceControlEvent:
        cat = str(p.get("category") or "Other")
        msg = str(p.get("message") or "")
        flag = str(p["flag"]) if p.get("flag") else None
        scope = str(p["scope"]) if p.get("scope") else None
        sector = int(p["sector"]) if p.get("sector") is not None else None
        driver_num = int(p["driver_number"]) if p.get("driver_number") is not None else None
        return RaceControlEvent(
            category=cat,
            flag=flag,
            message=msg,
            scope=scope,
            sector=sector,
            driver_number=driver_num,
        )

    def _parse_weather(self, p: dict[str, Any]) -> Weather:
        rainfall = p.get("rainfall")
        is_raining = bool(rainfall) if rainfall is not None else False
        return Weather(
            air_c=float(p["air_temperature"]) if p.get("air_temperature") is not None else None,
            track_c=float(p["track_temperature"]) if p.get("track_temperature") is not None else None,
            humidity=float(p["humidity"]) if p.get("humidity") is not None else None,
            rain=is_raining,
            wind_speed=float(p["wind_speed"]) if p.get("wind_speed") is not None else None,
            wind_direction=int(p["wind_direction"]) if p.get("wind_direction") is not None else None,
            pressure=float(p["pressure"]) if p.get("pressure") is not None else None,
        )

    def seek(self, t: float) -> None:
        """Reposiciona o replay reconstruindo o estado até `t`.

        Também recompõe as **posições** e libera a próxima torre: sem isso, um
        seek pausado deixaria a tela mostrando o estado anterior ao salto.
        """
        t = max(0.0, float(t))
        self.cursor = 0
        self.tower = Tower(self.roster)
        last_pos: list[dict] | None = None
        self._last_weather = None
        self._rc_history = []
        self._radio_history = []
        for e in self.events:
            if e.t > t:
                break
            self.tower.feed(e)
            if e.kind == "positions":
                last_pos = e.payload
            elif e.kind == "weather" and isinstance(e.payload, dict):
                self._last_weather = self._parse_weather(e.payload)
            elif e.kind == "race_control" and isinstance(e.payload, dict):
                rc_item = RaceControl(t=e.t, event=self._parse_race_control(e.payload))
                self._rc_history.append(rc_item)
                if len(self._rc_history) > 30:
                    self._rc_history.pop(0)
            elif e.kind == "radio" and isinstance(e.payload, dict):
                p = e.payload
                if "recording_url" in p and "driver_number" in p:
                    item = self.radio_mgr.get_or_create(int(p["driver_number"]), str(p["recording_url"]))
                    self._radio_history.append(Radio(
                        t=e.t,
                        item=RadioItem(
                            n=item["n"],
                            url=item["url"],
                            text=item.get("text"),
                            translation=item.get("translation"),
                            state=item.get("state", "ready"),
                            t=e.t,
                        ),
                    ))
                    if len(self._radio_history) > 30:
                        self._radio_history.pop(0)
            self.cursor += 1
        if last_pos is not None:
            self._last_positions = [
                CarPos(
                    n=c["n"],
                    x=c["x"],
                    y=c["y"],
                    p=self._driver_progress_at(int(c["n"]), t, c["x"], c["y"]),
                    drs=int(c.get("drs", 0)),
                )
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
        """Faixa navegável: a janela com dados de corrida na pista."""
        if hasattr(self, "_pos_span") and self._pos_span is not None:
            return self._pos_span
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
                    drs_zones=self.track.drs_zones,
                    turns=self.track.turns,
                    xy=[[round(float(a), 2), round(float(b), 2)] for a, b in self.track.xy] if self.track.xy is not None else [],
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
        """Indexa `car_data` e `laps` por piloto, uma vez. Serve o canal sob demanda."""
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
            times = [t for t, _ in items]
            speeds = [float(r.get("speed") or 0.0) for _, r in items]
            dists = [0.0]
            for i in range(1, len(times)):
                dt = times[i] - times[i - 1]
                v_avg = (speeds[i] + speeds[i - 1]) / 2.0 / 3.6
                dists.append(dists[-1] + v_avg * max(0.0, dt))

            self._tel_time[n] = times
            self._tel_dist[n] = dists
            self._tel_fields[n] = {
                field: [float(r.get(field) or 0.0) for _, r in items]
                for field in ("speed", "throttle", "brake", "n_gear")
            }

        # Indexa voltas por piloto para alinhamento métrico corner-by-corner (Spatial Alignment)
        laps_raw: dict[int, list[dict[str, Any]]] = {}
        for rec in self.fixture.frame("laps"):
            try:
                n = int(rec["driver_number"])
                lap_num = int(rec.get("lap_number") or 0)
            except (KeyError, TypeError, ValueError):
                continue
            ds = rec.get("date_start")
            if not ds:
                continue
            t_start = self.fixture.session_time(ds)
            dur = float(rec.get("lap_duration") or 0.0)
            t_end = t_start + dur if dur > 0 else t_start + 120.0
            laps_raw.setdefault(n, []).append({
                "lap_number": lap_num,
                "t_start": t_start,
                "t_end": t_end,
                "duration": dur,
            })
        for n in laps_raw:
            laps_raw[n].sort(key=lambda x: x["t_start"])
        self._laps_by_driver = laps_raw

    def telemetry_window(self, drivers: list[int], frm: float, to: float,
                         lap: int | None = None, max_points: int = 450) -> Telemetry:
        """Recorta a telemetria de cada piloto e devolve no contrato com alinhamento espacial.

        Se `lap` for fornecido (ou inferido a partir do piloto de referência no tempo `to`),
        alinhamos as séries pela volta indicada:
        - Para cada piloto, recortamos do `t_start` ao `t_end` daquela volta.
        - `d` é medido a partir de 0.0m no início da volta (linha de largada/chegada).
        - Com isso, Curva 1, Curva 2, etc. coincidem exatamente na mesma coordenada em metros.
        """
        ref_n = drivers[0] if drivers else None
        target_lap = lap

        if target_lap is None and ref_n is not None and ref_n in self._laps_by_driver:
            ref_laps = self._laps_by_driver[ref_n]
            for lp in reversed(ref_laps):
                if lp["t_start"] <= to:
                    target_lap = lp["lap_number"]
                    break

        series: list[TelemetrySeries] = []
        for n in drivers:
            times = self._tel_time.get(n)
            if not times:
                continue

            lap_item: dict[str, Any] | None = None
            if target_lap is not None and n in self._laps_by_driver:
                for lp in self._laps_by_driver[n]:
                    if lp["lap_number"] == target_lap:
                        lap_item = lp
                        break

            if lap_item is not None:
                t_lo = lap_item["t_start"]
                # Se for volta em andamento, corta no cursor atual `to`, senão mostra a volta inteira
                is_active = (lap_item["duration"] == 0 or to < lap_item["t_end"])
                t_hi = min(lap_item["t_end"], to) if is_active else lap_item["t_end"]
                if t_hi <= t_lo:
                    t_hi = lap_item["t_end"]
            else:
                t_lo = frm
                t_hi = to

            lo = bisect_left(times, t_lo)
            hi = bisect_right(times, t_hi)
            if hi - lo < 2:
                lo = bisect_left(times, frm)
                hi = bisect_right(times, to)
                if hi - lo < 2:
                    continue

            step = max(1, (hi - lo) // max_points)
            idx = range(lo, hi, step)
            flds = self._tel_fields[n]
            dists = self._tel_dist.get(n, [])
            d_zero = dists[lo] if (dists and lo < len(dists)) else 0.0

            series.append(TelemetrySeries(
                n=n,
                t=[round(times[i], 3) for i in idx],
                d=[round(dists[i] - d_zero, 1) for i in idx] if dists else [],
                speed=[flds["speed"][i] for i in idx],
                throttle=[flds["throttle"][i] for i in idx],
                brake=[flds["brake"][i] for i in idx],
                gear=[flds["n_gear"][i] for i in idx],
            ))

        return Telemetry(frm=frm, to=to, lap=target_lap, series=series)

    def snapshot_messages(self) -> list[Any]:
        """Estado atual, para um cliente que acabou de conectar não esperar o próximo tick."""
        now = self.clock.now()
        out: list[Any] = []
        if self._last_positions:
            out.append(Positions(t=now, cars=list(self._last_positions)))
        if self._last_weather:
            out.append(WeatherMsg(t=now, w=self._last_weather))
        rows = [TowerRow(**r.model_dump()) for r in self.tower.snapshot(now=now)]
        out.append(Timing(t=now, rows=rows))

        # Envia histórico recente de eventos de Race Control
        for rc in self._rc_history:
            out.append(rc)

        # Envia histórico de rádios que realmente já aconteceram até este ponto da corrida
        for r_msg in self._radio_history:
            out.append(r_msg)
        return out

    def _build_location_index(self) -> None:
        """Indexa amostras brutas de `location` por piloto para interpolação de arco `p`."""
        per: dict[int, list[tuple[float, float, float]]] = {}
        for rec in self.fixture.frame("location"):
            ts = rec.get("date")
            if not ts:
                continue
            try:
                n = int(rec["driver_number"])
                x = float(rec["x"])
                y = float(rec["y"])
            except (KeyError, TypeError, ValueError):
                continue
            if x == 0.0 and y == 0.0:
                continue
            t = self.fixture.session_time(ts)
            if t < 0:
                continue
            per.setdefault(n, []).append((t, x, y))

        for n, items in per.items():
            items.sort(key=lambda item: item[0])
            dedup_t: list[float] = []
            dedup_xy: list[tuple[float, float]] = []
            for t, x, y in items:
                if dedup_t and abs(t - dedup_t[-1]) < 1e-6:
                    dedup_xy[-1] = (x, y)
                else:
                    dedup_t.append(t)
                    dedup_xy.append((x, y))
            self._loc_times[n] = dedup_t
            self._loc_xy[n] = dedup_xy

    def _get_raw_loc_p(self, n: int, idx: int) -> float:
        key = (n, idx)
        if key not in self._loc_p_cache:
            x, y = self._loc_xy[n][idx]
            self._loc_p_cache[key] = self._progress(x, y)
        return self._loc_p_cache[key]

    def _driver_progress_at(self, n: int, t: float, fallback_x: float, fallback_y: float) -> float:
        """Interpola o progresso de arco `p` diretamente entre os pontos reais de GPS no asfalto,
        evitando que a reta euclidiana (x, y) corte por dentro de curvas fechadas (hairpins)."""
        if self.track is None:
            return 0.0
        times = self._loc_times.get(n)
        if not times:
            return self._progress(fallback_x, fallback_y)
        idx = bisect_right(times, t) - 1
        if idx < 0:
            return self._get_raw_loc_p(n, 0)
        if idx >= len(times) - 1:
            return self._get_raw_loc_p(n, len(times) - 1)
        t0 = times[idx]
        t1 = times[idx + 1]
        dt = t1 - t0
        if dt <= 1e-6 or dt > 10.0:
            return self._progress(fallback_x, fallback_y)
        p0 = self._get_raw_loc_p(n, idx)
        p1 = self._get_raw_loc_p(n, idx + 1)
        dp = p1 - p0
        if dp < -0.5:
            dp += 1.0
        elif dp > 0.5:
            dp -= 1.0
        if abs(dp) > 0.25:
            return self._progress(fallback_x, fallback_y)
        alpha = max(0.0, min(1.0, (t - t0) / dt))
        return (p0 + alpha * dp) % 1.0

    def _progress(self, x: float, y: float) -> float:
        if self.track is None:
            return 0.0
        return self.track.progress(x * self.units_to_m, y * self.units_to_m)

    def step(self) -> list[Any]:
        """Emite o que estiver no passado do relógio. Retorna mensagens do contrato."""
        out: list[Any] = []

        # Se alcançou o final do replay gravado (span), pausa e faz loop para o início
        sp = self.span
        now = self.clock.now()
        if sp and now >= sp[1]:
            self.seek(sp[0])
            now = sp[0]

        cursor, batch = self.source.emit_until(self.clock, self.cursor)
        self.cursor = cursor

        for e in batch:
            self.tower.feed(e)
            self.stats.events_emitted += 1
            if e.kind == "positions":
                cars = [
                    CarPos(
                        n=c["n"],
                        x=c["x"],
                        y=c["y"],
                        p=self._driver_progress_at(int(c["n"]), e.t, c["x"], c["y"]),
                        drs=int(c.get("drs", 0)),
                    )
                    for c in e.payload
                ]
                self._last_positions = cars
                out.append(Positions(t=e.t, cars=cars))
            elif e.kind == "radio":
                p = e.payload
                if isinstance(p, dict) and "recording_url" in p and "driver_number" in p:
                    num = int(p["driver_number"])
                    url = str(p["recording_url"])
                    item = self.radio_mgr.get_or_create(num, url)
                    radio_msg = Radio(
                        t=e.t,
                        item=RadioItem(
                            n=item["n"],
                            url=item["url"],
                            text=item.get("text"),
                            translation=item.get("translation"),
                            state=item.get("state", "transcribing"),
                            t=e.t,
                        ),
                    )
                    self._radio_history.append(radio_msg)
                    if len(self._radio_history) > 30:
                        self._radio_history.pop(0)
                    out.append(radio_msg)
            elif e.kind == "weather":
                if isinstance(e.payload, dict):
                    w = self._parse_weather(e.payload)
                    self._last_weather = w
                    out.append(WeatherMsg(t=e.t, w=w))
            elif e.kind == "race_control":
                if isinstance(e.payload, dict):
                    rc_item = RaceControl(t=e.t, event=self._parse_race_control(e.payload))
                    self._rc_history.append(rc_item)
                    if len(self._rc_history) > 30:
                        self._rc_history.pop(0)
                    out.append(rc_item)

        now = self.clock.now()
        if now - self._last_timing >= self.TIMING_EVERY:
            self._last_timing = now
            rows = [
                TowerRow(**r.model_dump())
                for r in self.tower.snapshot(now=now)
            ]
            out.append(Timing(t=now, rows=rows))

            # Emite cálculo de estratégia a cada 2 segundos
            if not hasattr(self, "_last_strat") or now - self._last_strat >= 2.0:
                self._last_strat = now
                preds = self.strategy_engine.grid_predictions(self.tower)
                if preds:
                    items = [
                        StrategyItem(
                            n=p.driver_number,
                            code=p.code,
                            current_pos=p.current_pos,
                            predicted_return_pos=p.predicted_return_pos,
                            gap_to_leader=p.gap_to_leader,
                            pit_loss_s=p.pit_loss_s,
                            rejoin_behind_code=p.rejoin_behind_code,
                            rejoin_ahead_code=p.rejoin_ahead_code,
                            undercut_target=p.undercut_target,
                            undercut_viable=p.undercut_viable,
                            insight=p.insight,
                        )
                        for p in preds
                    ]
                    out.append(StrategyMsg(t=now, predictions=items))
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

    def positions_timeline(self) -> list[dict[str, Any]]:
        """Extrai toda a timeline compacta de posições para pré-carregamento no frontend."""
        if hasattr(self, "_cached_positions_timeline"):
            return self._cached_positions_timeline

        # Cache de projeção métrica para evitar recalcular numpy 430.000 vezes
        proj_cache: dict[tuple[int, int], float] = {}

        def _get_p(x: float, y: float) -> float:
            key = (int(x), int(y))
            if key not in proj_cache:
                proj_cache[key] = round(float(self._progress(x, y)), 5)
            return proj_cache[key]

        timeline: list[dict[str, Any]] = []
        for e in self.events:
            if e.kind == "positions":
                cars: list[dict[str, Any]] = []
                for c in e.payload:
                    cars.append({
                        "n": int(c["n"]),
                        "p": _get_p(c["x"], c["y"]),
                        "drs": int(c.get("drs", 0)),
                        "pit": int(c.get("pit", 0)),
                    })
                timeline.append({
                    "t": round(float(e.t), 2),
                    "cars": cars,
                })

        self._cached_positions_timeline = timeline
        return timeline
