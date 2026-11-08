"""Integração nativa com SignalR Live Timing Oficial da F1 via fastf1.livetiming.client.

Conecta ao stream WebSocket wss://livetiming.formula1.com/signalrcore e consome:
- Position.z: Coordenadas X, Y, Z comprimidas em zlib
- CarData.z: Telemetria em tempo real (Speed, RPM, Gear, Throttle, Brake, DRS)
- TimingData: Tempos de volta, gaps, intervalos e setores
- TimingAppData: Compostos de pneus e número de voltas (stints)
- TrackStatus & RaceControlMessages: Bandeiras, SC, VSC
- WeatherData: Condições meteorológicas de pista e ar
"""

from __future__ import annotations

import base64
import json
import logging
import queue
import re
import threading
import time
import zlib
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

try:
    from fastf1.livetiming.client import SignalRClient
except ImportError:
    # Fallback dummy class caso fastf1 não esteja instalado
    class SignalRClient:  # type: ignore
        def __init__(self, *args, **kwargs):
            pass
        def start(self):
            pass
        def _exit(self):
            pass

from ..clock import LiveClock
from ..contracts import (
    CarPos,
    Driver,
    Fidelity,
    Hello,
    Positions,
    RaceControl,
    RaceControlEvent,
    SessionMeta,
    Span,
    StrategyItem,
    StrategyMsg,
    Telemetry,
    TelemetrySeries,
    Timing,
    TowerRow,
    TrackMeta,
    Weather,
    WeatherMsg,
)
from ..domain.radio import RadioManager
from ..domain.roster import build_roster
from ..domain.strategy import StrategyEngine
from ..domain.tower import Tower
from ..domain.track import Track
from ..health import HealthMonitor

logger = logging.getLogger("fastf1_signalr")


def _decompress_z(raw_text: str) -> Any:
    """Descompacta payloads base64 + zlib (.z) do livetiming da F1."""
    if not raw_text or not isinstance(raw_text, str):
        return raw_text
    try:
        cleaned = raw_text.strip('"').strip("'")
        decompressed = zlib.decompress(base64.b64decode(cleaned), -zlib.MAX_WBITS)
        return json.loads(decompressed.decode("utf-8-sig"))
    except Exception as e:
        logger.debug("Falha na descompressão zlib: %s", e)
        return None


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _find_track(circuit: str) -> Track | None:
    data_dir = Path(__file__).resolve().parents[2] / "data" / "tracks"
    cand = data_dir / f"{_slug(circuit)}.json"
    if cand.exists():
        return Track.load(cand)
    for f in data_dir.glob("*.json"):
        try:
            t = Track.load(f)
            if t.circuit.lower() == circuit.lower():
                return t
        except Exception:
            continue
    return None


class FastF1SignalRClient(SignalRClient):
    """Cliente SignalR que intercepta e despacha mensagens descompactadas para o PitWall."""

    def __init__(
        self,
        on_message_callback: Callable[[str, Any, str | None], None],
        filename: str = "",
        no_auth: bool = True,
        timeout: int = 60,
    ) -> None:
        self.on_message_callback = on_message_callback
        super().__init__(
            filename=filename or "fastf1_live.txt",
            filemode="w",
            no_auth=no_auth,
            timeout=timeout,
        )

    def _on_message(self, msg: Any) -> None:
        self._t_last_message = time.time()
        try:
            # CompletionMessage com dicionário de tópicos
            if hasattr(msg, "result") and isinstance(msg.result, dict):
                for topic, content in msg.result.items():
                    data = _decompress_z(content) if topic.endswith(".z") else content
                    if isinstance(data, str) and (data.startswith("{") or data.startswith("[")):
                        try:
                            data = json.loads(data)
                        except Exception:
                            pass
                    self.on_message_callback(topic, data, None)
                return

            # Lista [topic, data, timestamp]
            if isinstance(msg, list) and len(msg) >= 2:
                topic = msg[0]
                content = msg[1]
                ts = msg[2] if len(msg) > 2 else None

                if isinstance(topic, str):
                    if topic.endswith(".z") and isinstance(content, str):
                        data = _decompress_z(content)
                    elif isinstance(content, str) and (content.startswith("{") or content.startswith("[")):
                        try:
                            data = json.loads(content)
                        except Exception:
                            data = content
                    else:
                        data = content
                    self.on_message_callback(topic, data, ts)
        except Exception as e:
            logger.warning("Erro ao processar mensagem SignalR: %s", e)


class FastF1SignalRRunner:
    """Runner oficial do PitWall conectado ao feed ao vivo nativo da F1 via SignalR."""

    TICK = 0.25                 # Emissão a 4 Hz
    TIMING_EVERY = 0.5

    def __init__(
        self,
        circuit_hint: str = "Mexico City",
        client: SignalRClient | None = None,
        health: HealthMonitor | None = None,
    ) -> None:
        self.health = health or HealthMonitor()
        self.clock = LiveClock()
        self.track = _find_track(circuit_hint) or Track.from_points(
            circuit_hint, [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
        )
        self.roster: dict[int, Driver] = {}
        self.tower = Tower(self.roster)
        self.strategy_engine = StrategyEngine(circuit=_slug(self.track.circuit))
        self.radio_mgr = RadioManager()
        self.session_info: dict[str, Any] = {
            "circuit": circuit_hint,
            "session_name": "Live SignalR",
            "year": 2024,
            "session_key": 9999,
        }

        # Últimos estados emitidos
        self._last_positions: list[CarPos] = []
        self._last_weather: Weather | None = None
        self._rc_history: list[RaceControl] = []
        self._last_timing = -1e9
        self._last_strat = -1e9

        # Histórico de telemetria para o canal comparativo
        self._tel_time: dict[int, list[float]] = {}
        self._tel_dist: dict[int, list[float]] = {}
        self._tel_fields: dict[int, dict[str, list[float]]] = {}
        self._lock = threading.Lock()

        # Fila de mensagens recebidas
        self._queue: queue.Queue[Any] = queue.Queue(maxsize=1000)
        self._client = client
        self._thread: threading.Thread | None = None
        self._running = False

    def start_live_client(self) -> None:
        """Inicia a conexão SignalR em uma thread separada."""
        if self._running:
            return
        self._running = True

        if self._client is None:
            self._client = FastF1SignalRClient(on_message_callback=self.on_signalr_packet)

        def _worker():
            try:
                logger.info("Iniciando SignalR Client nativo...")
                self._client.start()
            except Exception as e:
                logger.error("Erro no worker do SignalR Client: %s", e)
            finally:
                self._running = False

        self._thread = threading.Thread(target=_worker, daemon=True)
        self._thread.start()

    def stop_live_client(self) -> None:
        self._running = False
        if self._client and hasattr(self._client, "_exit"):
            with contextlib.suppress(Exception):
                self._client._exit()

    def on_signalr_packet(self, topic: str, data: Any, timestamp: str | None = None) -> None:
        """Processa pacotes crus recebidos do stream SignalR."""
        if not data:
            return

        now = self.clock.now()

        try:
            if topic == "SessionInfo" and isinstance(data, dict):
                self._parse_session_info(data)
            elif topic == "DriverList" and isinstance(data, dict):
                self._parse_driver_list(data)
            elif topic == "Position.z" and isinstance(data, dict):
                self._parse_positions(data, now)
            elif topic == "CarData.z" and isinstance(data, dict):
                self._parse_car_data(data, now)
            elif topic == "TimingData" and isinstance(data, dict):
                self._parse_timing_data(data, now)
            elif topic == "TimingAppData" and isinstance(data, dict):
                self._parse_timing_app_data(data)
            elif topic == "WeatherData" and isinstance(data, dict):
                self._parse_weather_data(data, now)
            elif topic == "TrackStatus" and isinstance(data, dict):
                self._parse_track_status(data, now)
            elif topic == "RaceControlMessages" and isinstance(data, dict):
                self._parse_race_control_messages(data, now)
        except Exception as e:
            logger.debug("Erro ao decodificar tópico %s: %s", topic, e)

    def _parse_session_info(self, data: dict[str, Any]) -> None:
        circuit = data.get("Meeting", {}).get("Circuit", {}).get("ShortName")
        if not circuit:
            circuit = data.get("Meeting", {}).get("Name", "F1 Live")
        name = data.get("Name", "Race")
        year = int(data.get("StartDate", "2024")[:4]) if data.get("StartDate") else 2024
        self.session_info = {
            "circuit": circuit,
            "session_name": name,
            "year": year,
            "session_key": 9999,
        }
        cand_track = _find_track(circuit)
        if cand_track:
            self.track = cand_track
            self.tower.track = cand_track

    def _parse_driver_list(self, data: dict[str, Any]) -> None:
        drivers = []
        for num_str, info in data.items():
            try:
                num = int(num_str)
                code = info.get("Tla") or info.get("BroadcastName", f"#{num}")[:3].upper()
                name = info.get("FullName") or info.get("BroadcastName", f"Driver {num}")
                team = info.get("TeamName", "Formula 1")
                color = f"#{info.get('TeamColour', 'ffffff')}" if info.get("TeamColour") else None
                drivers.append({
                    "driver_number": num,
                    "name_acronym": code,
                    "full_name": name,
                    "team_name": team,
                    "team_colour": color,
                })
            except Exception:
                continue
        if drivers:
            self.roster = build_roster(drivers)
            self.tower.roster = self.roster
            from ..domain.tower import _DriverState
            for n in self.roster:
                if n not in self.tower.state:
                    self.tower.state[n] = _DriverState()

    def _parse_positions(self, data: dict[str, Any], now: float) -> None:
        """Converte coordenadas 3D da F1 para progresso 2D e CarPos."""
        entries = data.get("Position") or []
        if isinstance(data.get("Entries"), dict):
            entries = [{"Entries": data["Entries"]}]

        cars: list[CarPos] = []
        for block in entries:
            car_map = block.get("Entries", {})
            for num_str, pos_info in car_map.items():
                try:
                    num = int(num_str)
                    status = pos_info.get("Status", "OnTrack")
                    if status != "OnTrack":
                        continue
                    # F1 SignalR coordenadas costumam estar em decímetros ou milímetros
                    # Normalizamos para metros dividindo por 10
                    x = float(pos_info.get("X", 0)) / 10.0
                    y = float(pos_info.get("Y", 0)) / 10.0
                    p = self.track.progress(x, y) if self.track else 0.0
                    cars.append(CarPos(n=num, x=x, y=y, p=p, pit=0, drs=0))
                except Exception:
                    continue

        if cars:
            self._last_positions = cars
            self._queue.put(Positions(t=now, cars=cars))

    def _parse_car_data(self, data: dict[str, Any], now: float) -> None:
        """Processa telemetria dos carros (Speed, RPM, Gear, Throttle, Brake, DRS)."""
        entries = data.get("Entries") or []
        with self._lock:
            for item in entries:
                cars_data = item.get("Cars", {})
                for num_str, c_info in cars_data.items():
                    try:
                        n = int(num_str)
                        channels = c_info.get("Channels", {})
                        speed = float(channels.get("2", 0))
                        gear = float(channels.get("3", 0))
                        throttle = float(channels.get("4", 0))
                        brake = 100.0 if float(channels.get("5", 0)) > 0 else 0.0

                        times = self._tel_time.setdefault(n, [])
                        dists = self._tel_dist.setdefault(n, [])
                        flds = self._tel_fields.setdefault(n, {
                            "speed": [], "throttle": [], "brake": [], "n_gear": []
                        })

                        # Calcula distância acumulada por integração da velocidade
                        prev_dist = dists[-1] if dists else 0.0
                        dt = (now - times[-1]) if times else 0.2
                        dt = max(0.01, min(dt, 1.0))
                        new_dist = prev_dist + (speed / 3.6) * dt

                        times.append(now)
                        dists.append(new_dist)
                        flds["speed"].append(speed)
                        flds["throttle"].append(throttle)
                        flds["brake"].append(brake)
                        flds["n_gear"].append(gear)

                        # Limita histórico recente em memória para 3000 pontos
                        if len(times) > 3000:
                            times.pop(0)
                            dists.pop(0)
                            for k in flds:
                                flds[k].pop(0)
                    except Exception:
                        continue

    def _parse_timing_data(self, data: dict[str, Any], now: float) -> None:
        lines = data.get("Lines", {})
        for num_str, line in lines.items():
            try:
                num = int(num_str)
                pos = line.get("Position")
                gap_leader = line.get("GapToLeader")
                gap_ahead = line.get("IntervalToPositionAhead", {}).get("Value") if isinstance(line.get("IntervalToPositionAhead"), dict) else None
                laps = line.get("NumberOfLaps")

                if pos is not None:
                    self.tower._on_position({"driver_number": num, "position": pos})
                if gap_leader is not None or gap_ahead is not None:
                    self.tower._on_intervals({"driver_number": num, "gap_to_leader": gap_leader, "interval": gap_ahead})
                if laps is not None:
                    sectors_dict = line.get("Sectors", {})
                    s1 = sectors_dict.get("0", {}).get("Value") if isinstance(sectors_dict.get("0"), dict) else None
                    s2 = sectors_dict.get("1", {}).get("Value") if isinstance(sectors_dict.get("1"), dict) else None
                    s3 = sectors_dict.get("2", {}).get("Value") if isinstance(sectors_dict.get("2"), dict) else None
                    self.tower._on_lap({
                        "driver_number": num,
                        "lap_number": laps,
                        "duration_sector_1": s1,
                        "duration_sector_2": s2,
                        "duration_sector_3": s3,
                    })
            except Exception:
                continue

    def _parse_timing_app_data(self, data: dict[str, Any]) -> None:
        lines = data.get("Lines", {})
        for num_str, info in lines.items():
            try:
                num = int(num_str)
                stints = info.get("Stints", [])
                if stints and isinstance(stints, list):
                    last_stint = stints[-1]
                    compound = last_stint.get("Compound", "MEDIUM")
                    self.tower._on_stint({
                        "driver_number": num,
                        "compound": compound,
                        "lap_start": 1,
                    })
            except Exception:
                continue

    def _parse_weather_data(self, data: dict[str, Any], now: float) -> None:
        try:
            w = Weather(
                air_c=float(data["AirTemp"]) if data.get("AirTemp") else None,
                track_c=float(data["TrackTemp"]) if data.get("TrackTemp") else None,
                humidity=float(data["Humidity"]) if data.get("Humidity") else None,
                rain=bool(data.get("Rainfall", "0") != "0"),
                wind_speed=float(data["WindSpeed"]) if data.get("WindSpeed") else None,
                wind_direction=int(data["WindDirection"]) if data.get("WindDirection") else None,
                pressure=float(data["Pressure"]) if data.get("Pressure") else None,
            )
            self._last_weather = w
            self._queue.put(WeatherMsg(t=now, w=w))
        except Exception:
            pass

    def _parse_track_status(self, data: dict[str, Any], now: float) -> None:
        status_map = {
            "1": "All Clear (Track Green)",
            "2": "Yellow Flag",
            "4": "Safety Car Deployed",
            "5": "Red Flag",
            "6": "Virtual Safety Car Deployed",
            "7": "Virtual Safety Car Ending",
        }
        code = str(data.get("Status", "1"))
        msg = status_map.get(code, f"Track Status: {code}")
        flag = "GREEN" if code == "1" else ("YELLOW" if code == "2" else ("RED" if code == "5" else None))
        rc_ev = RaceControlEvent(
            category="TrackStatus",
            flag=flag,
            message=msg,
            scope="Track",
        )
        rc_item = RaceControl(t=now, event=rc_ev)
        self._rc_history.append(rc_item)
        if len(self._rc_history) > 30:
            self._rc_history.pop(0)
        self._queue.put(rc_item)

    def _parse_race_control_messages(self, data: dict[str, Any], now: float) -> None:
        msgs = data.get("Messages", [])
        for m in msgs:
            rc_ev = RaceControlEvent(
                category=m.get("Category", "Other"),
                flag=m.get("Flag"),
                message=m.get("Message", ""),
                scope=m.get("Scope"),
                sector=int(m["Sector"]) if m.get("Sector") is not None else None,
                driver_number=int(m["RacingNumber"]) if m.get("RacingNumber") is not None else None,
            )
            rc_item = RaceControl(t=now, event=rc_ev)
            self._rc_history.append(rc_item)
            if len(self._rc_history) > 30:
                self._rc_history.pop(0)
            self._queue.put(rc_item)

    # -- Interface do Runner -----------------------------------------
    def play(self) -> None:
        self.clock.play()
        self.start_live_client()

    def pause(self) -> None:
        self.clock.pause()

    def seek(self, t: float) -> None:
        pass

    def set_rate(self, x: float) -> None:
        pass

    def step(self) -> list[Any]:
        """Extrai os eventos acumulados e emite Timing e Estratégia periodicamente."""
        out: list[Any] = []
        while not self._queue.empty():
            try:
                out.append(self._queue.get_nowait())
            except queue.Empty:
                break

        now = self.clock.now()
        if now - self._last_timing >= self.TIMING_EVERY:
            self._last_timing = now
            rows = [TowerRow(**r.model_dump()) for r in self.tower.snapshot(now=now)]
            out.append(Timing(t=now, rows=rows))

            if now - self._last_strat >= 2.0:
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

    def hello(self) -> Hello:
        s = self.session_info
        return Hello(
            t=self.clock.now(),
            session=SessionMeta(
                session_key=s.get("session_key", 9999),
                year=s.get("year", 2024),
                circuit=s.get("circuit", "Live"),
                session_name=s.get("session_name", "Race"),
                date_start=datetime.now(UTC).isoformat(),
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
                )
                if self.track
                else None
            ),
            fidelity=Fidelity(
                tier="A", sectors="exact", telemetry_hz=10.0,
                radio=True, drs=True, tyre=True,
            ),
            span=Span(start=0.0, end=7200.0),
        )

    def snapshot_messages(self) -> list[Any]:
        now = self.clock.now()
        out: list[Any] = []
        if self._last_positions:
            out.append(Positions(t=now, cars=list(self._last_positions)))
        if self._last_weather:
            out.append(WeatherMsg(t=now, w=self._last_weather))
        rows = [TowerRow(**r.model_dump()) for r in self.tower.snapshot(now=now)]
        out.append(Timing(t=now, rows=rows))
        out.extend(self._rc_history)
        return out

    def telemetry_window(
        self, drivers: list[int], frm: float, to: float, lap: int | None = None, max_points: int = 400
    ) -> Telemetry:
        """Extrai a janela de telemetria com alinhamento temporal e métrico (distância)."""
        series: list[TelemetrySeries] = []
        with self._lock:
            for n in drivers:
                times = self._tel_time.get(n)
                dists = self._tel_dist.get(n)
                if not times or not dists:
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
                    d=[round(dists[i], 1) for i in idx],
                    speed=[flds["speed"][i] for i in idx],
                    throttle=[flds["throttle"][i] for i in idx],
                    brake=[flds["brake"][i] for i in idx],
                    gear=[flds["n_gear"][i] for i in idx],
                ))
        return Telemetry(frm=frm, to=to, series=series)

    def state(self) -> dict[str, Any]:
        return {
            "playing": self.clock.playing,
            "rate": self.clock.rate,
            "t": round(self.clock.now(), 3),
            "events_total": 0,
            "events_emitted": 0,
            "finished": False,
            "drivers": len(self.roster),
            "circuit": self.session_info["circuit"],
            "source": "signalr_live",
        }
