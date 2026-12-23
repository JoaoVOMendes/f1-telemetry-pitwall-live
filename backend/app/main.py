"""Servidor do PitWall — FastAPI + WebSocket.

Sobe uma sessão em replay e serve o contrato de `contracts.py` para qualquer
cliente conectado. É o que transforma a biblioteca num app.

Uso:
    uvicorn app.main:app --port 8000
    # ou
    python -m app.main
"""

from __future__ import annotations

import asyncio
import contextlib
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import TypeAdapter

from .contracts import ClientMsg, Pause, Play, Rate, Seek, SubTelemetry
from .domain.voice import EngineerVoice
from .health import HealthMonitor
from .logging import get_logger
from .runner import Runner
from .sources.fastf1_signalr import FastF1SignalRRunner
from .sources.live_runner import OpenF1LiveRunner

_CLIENT = TypeAdapter(ClientMsg)
log = get_logger("server")

WS_HEARTBEAT_INTERVAL = 15.0
WS_SEND_TIMEOUT = 5.0
WS_QUEUE_MAXSIZE = 256


def _is_demo_mode() -> bool:
    """Retorna True quando F1_DEMO_MODE está habilitado via variável de ambiente."""
    return (os.environ.get("F1_DEMO_MODE") or "").strip().lower() in ("1", "true", "yes", "on")

_FULL_FX = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "fixtures"
    / "mexico2026_full.json.gz"
)
DEFAULT_FIXTURE = _FULL_FX if _FULL_FX.exists() else (
    Path(__file__).resolve().parents[2]
    / "data"
    / "fixtures"
    / "mexico2026_r_20m.json.gz"
)


class Hub:
    """Distribui mensagens para todos os clientes conectados."""

    def __init__(self, runner: Runner) -> None:
        self.runner = runner
        self.queues: set[asyncio.Queue] = set()
        self.dropped_frames: int = 0
        self._task: asyncio.Task | None = None
        self._scheduled_radios: set[str] = set()
        self._radio_sem = asyncio.Semaphore(1)

    def subscribe(self, maxsize: int | None = None) -> asyncio.Queue:
        cap = WS_QUEUE_MAXSIZE if maxsize is None else max(1, maxsize)
        q: asyncio.Queue = asyncio.Queue(maxsize=cap)
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)

    def _publish(self, payload: Any) -> None:
        """Enfileira payload descartando o frame mais antigo em consumidores lentos."""
        for q in list(self.queues):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
                    self.dropped_frames += 1
            with contextlib.suppress(asyncio.QueueFull):
                q.put_nowait(payload)

    def broadcast_sync(self, msg: Any) -> None:
        """Envia mensagem serializada para todas as filas conectadas."""
        payload = msg.model_dump(mode="json") if hasattr(msg, "model_dump") else msg
        self._publish(payload)

    def switch_runner(self, new_runner: Runner) -> None:
        """Substitui o runner ativo de forma thread-safe e sincroniza clientes."""
        old_runner = self.runner
        self.runner = new_runner
        self.runner.play()

        # Envia Hello e snapshots da nova sessão para todos os clientes
        self.broadcast_sync(self.runner.hello())
        for m in self.runner.snapshot_messages():
            if hasattr(m, "kind") and m.kind == "radio" and hasattr(m, "item") and m.item.state == "transcribing":
                self._schedule_radio_processing(m.item.n, m.item.url)
            self.broadcast_sync(m)
        self.broadcast_sync({
            "kind": "clock",
            "t": round(self.runner.clock.now(), 3),
            "rate": self.runner.clock.rate,
            "playing": self.runner.clock.playing,
        })

    async def broadcast_loop(self) -> None:
        tick = self.runner.TICK
        last_clock_emit = 0.0
        while True:
            await asyncio.sleep(tick)
            try:
                msgs = self.runner.step()
            except Exception:
                continue
            for m in msgs:
                # Se for evento de rádio ainda sem transcrição, dispara processamento em background
                if hasattr(m, "kind") and m.kind == "radio" and hasattr(m, "item") and m.item.state == "transcribing":
                    self._schedule_radio_processing(m.item.n, m.item.url)
                self._publish(m.model_dump(mode="json"))

            # Emite batimento regular do relógio a 2 Hz como heartbeat
            now_loop = asyncio.get_running_loop().time()
            if now_loop - last_clock_emit >= 0.5:
                last_clock_emit = now_loop
                clock_msg = {
                    "kind": "clock",
                    "t": round(self.runner.clock.now(), 3),
                    "rate": self.runner.clock.rate,
                    "playing": self.runner.clock.playing,
                }
                self._publish(clock_msg)

    def _schedule_radio_processing(self, driver_number: int, url: str) -> None:
        if url in self._scheduled_radios:
            return
        self._scheduled_radios.add(url)

        async def _job():
            try:
                async with self._radio_sem:
                    loop = asyncio.get_running_loop()
                    # Executa 1 por vez no threadpool para não saturar a CPU/GIL durante o streaming
                    item = await loop.run_in_executor(None, self.runner.radio_mgr.process_radio, driver_number, url)
                if item and item.get("state") in ("ready", "rejected"):
                    from .contracts import Radio, RadioItem
                    update_msg = Radio(
                        t=self.runner.clock.now(),
                        item=RadioItem(
                            n=item["n"],
                            url=item["url"],
                            text=item.get("text"),
                            translation=item.get("translation"),
                            state=item.get("state", "ready"),
                        ),
                    )
                    self.broadcast_sync(update_msg)
            except Exception as e:
                log.warning("Falha na transcrição de rádio em background: %s", e)

        asyncio.create_task(_job())

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self.broadcast_loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


def _handle(runner: Runner, raw: dict[str, Any]) -> None:
    try:
        cmd = _CLIENT.validate_python(raw)
    except Exception:
        return
    if isinstance(cmd, Play):
        runner.play()
    elif isinstance(cmd, Pause):
        runner.pause()
    elif isinstance(cmd, Seek):
        # preserva o estado: dar seek pausado mantém pausado (permite inspecionar)
        runner.seek(cmd.t)
    elif isinstance(cmd, Rate):
        runner.set_rate(cmd.x)


def create_app(fixture_path: str | Path | None = None, speed: float = 1.0) -> FastAPI:
    source_env = (os.environ.get("PITWALL_SOURCE") or "").lower()
    live_key_env = os.environ.get("PITWALL_SESSION_KEY")
    if source_env in ("signalr", "fastf1"):
        circuit_env = os.environ.get("PITWALL_CIRCUIT", "Mexico City")
        runner: Any = FastF1SignalRRunner(circuit_hint=circuit_env)
    elif source_env == "openf1":
        sess_key = int(live_key_env) if live_key_env else 9472
        runner = OpenF1LiveRunner(session_key=sess_key)
    else:
        path = fixture_path or os.environ.get("PITWALL_FIXTURE") or DEFAULT_FIXTURE
        runner = Runner(path, speed=speed)

    hub = Hub(runner)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        runner.play()
        hub.start()
        if hasattr(runner, "fixture") and hasattr(runner.fixture, "session"):
            circuit = runner.fixture.session.get("circuit", "F1")
            year = runner.fixture.session.get("year", 2026)
        elif hasattr(runner, "session"):
            circuit = runner.session.get("circuit_short_name") or runner.session.get("circuit", "Live")
            year = runner.session.get("year", 2026)
        else:
            circuit, year = "F1", 2026
        log.info("sessão carregada: %s %s · %d pilotos", circuit, year, len(runner.roster))
        try:
            yield
        finally:
            await hub.stop()
            log.info("servidor encerrado")

    app = FastAPI(title="F1 PitWall Live", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def demo_mode_guard(request: Request, call_next: Any) -> Any:
        if request.method == "POST" and _is_demo_mode():
            req_path = request.url.path.rstrip("/")
            if req_path.startswith("/sessions/switch") or req_path in {"/sessions/load_gp", "/sessions/download"}:
                return JSONResponse(
                    {
                        "ok": False,
                        "demo_mode": True,
                        "error": "Modo demo ativo (read-only): troca, carregamento ou download de sessões estão bloqueados.",
                    },
                    status_code=403,
                )
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.runner = runner
    app.state.hub = hub
    app.state.health = HealthMonitor()
    app.state.voice = EngineerVoice()

    @app.get("/tts")
    async def tts_endpoint(text: str, fx: bool = True) -> Any:
        """Sintetiza uma fala de rádio em MP3 com efeito de rádio de equipe e retorna o áudio."""
        path = await app.state.voice.synthesize(text, radio_fx=fx)
        if not path or not path.exists():
            return JSONResponse({"error": "Falha na síntese"}, status_code=500)
        return FileResponse(path, media_type="audio/mpeg")

    @app.get("/radio/history")
    async def radio_history(limit: int = 50, driver_number: int | None = None) -> JSONResponse:
        """Retorna histórico recente de rádios transcritos/traduzidos (read-only)."""
        radio_mgr = getattr(hub.runner, "radio_mgr", None)
        items = radio_mgr.list_history(limit=limit, driver_number=driver_number) if radio_mgr is not None else []
        return JSONResponse({"items": items, "count": len(items), "driver_number": driver_number, "limit": limit})

    @app.get("/health")
    async def health() -> JSONResponse:
        current_runner = hub.runner
        state = current_runner.state()
        state["clients"] = len(hub.queues)
        state["dropped_frames"] = hub.dropped_frames
        state["sources"] = [s.model_dump() for s in app.state.health.snapshot()]
        state["degraded"] = app.state.health.is_degraded()
        state["demo_mode"] = _is_demo_mode()
        return JSONResponse(state)

    @app.get("/")
    async def root() -> JSONResponse:
        return JSONResponse({
            "app": "f1-pitwall",
            "ws": "/ws",
            "health": "/health",
            "hint": "conecte no WebSocket para receber o contrato",
        })

    @app.get("/track")
    async def track() -> JSONResponse:
        """Centroline em metros — o cliente desenha e projeta localmente."""
        current_runner = hub.runner
        if current_runner.track is None:
            return JSONResponse({"error": "sem traçado para este circuito"}, status_code=404)
        return JSONResponse(current_runner.track.to_dict())

    @app.get("/telemetry/compare")
    async def telemetry_compare(
        drivers: str,
        lap: int | None = None,
        frm: float | None = None,
        to: float | None = None,
        samples: int = 101,
    ) -> JSONResponse:
        """Compara telemetria entre pilotos alinhada por distância normalizada (0.0..1.0) e curva a curva."""
        from .domain.track import compare_telemetry_by_distance

        try:
            driver_ids = [int(tok.strip()) for tok in drivers.split(",") if tok.strip()]
        except ValueError:
            return JSONResponse({"error": "parâmetro 'drivers' inválido; use inteiros separados por vírgula"}, status_code=400)
        if not driver_ids:
            return JSONResponse({"error": "informe ao menos um piloto em 'drivers'"}, status_code=400)

        current_runner = hub.runner
        t_frm = 0.0 if frm is None else float(frm)
        if to is not None:
            t_to = float(to)
        elif lap is not None:
            t_to = float(getattr(current_runner, "duration", 0.0) or 3600.0)
        else:
            now = float(current_runner.clock.now())
            t_to = max(now, float(getattr(current_runner, "duration", 0.0) or 60.0))

        tel = current_runner.telemetry_window(driver_ids, t_frm, t_to, lap=lap)
        comparison = compare_telemetry_by_distance(
            tel.series,
            track=current_runner.track,
            samples=samples,
        )
        return JSONResponse({"lap": tel.lap, "frm": tel.frm, "to": tel.to, **comparison})

    @app.get("/positions_timeline")
    async def positions_timeline() -> JSONResponse:
        """Timeline completa pré-carregada das posições dos carros para replay 100% liso."""
        current_runner = hub.runner
        if hasattr(current_runner, "positions_timeline"):
            data = await asyncio.to_thread(current_runner.positions_timeline)
            return JSONResponse(data)
        return JSONResponse([])

    @app.get("/strategy")
    async def get_strategy() -> JSONResponse:
        """Retorna previsões de pit stop, undercut/overcut e janelas de tráfego."""
        from .domain.strategy import StrategyEngine
        current_runner = hub.runner
        circuit_name = "mexico_city"
        if hasattr(current_runner, "fixture") and hasattr(current_runner.fixture, "session"):
            circuit_name = current_runner.fixture.session.get("circuit", "mexico_city")
        elif hasattr(current_runner, "session"):
            circuit_name = current_runner.session.get("circuit_short_name", "mexico_city")

        engine = StrategyEngine(circuit=str(circuit_name).lower().replace(" ", "_"))
        # Verifica condição de pista (safety car etc)
        condition = "green"
        if hasattr(current_runner, "race_control") and hasattr(current_runner.race_control, "current_status"):
            condition = current_runner.race_control.current_status()

        predictions = engine.grid_predictions(current_runner.tower, condition=condition)
        return JSONResponse({
            "circuit": circuit_name,
            "track_condition": condition,
            "pit_lane_loss_s": engine.pit_delta.total_under_condition(condition),
            "predictions": [
                {
                    "driver_number": p.driver_number,
                    "code": p.code,
                    "current_pos": p.current_pos,
                    "predicted_return_pos": p.predicted_return_pos,
                    "gap_to_leader": p.gap_to_leader,
                    "pit_loss_s": p.pit_loss_s,
                    "rejoin_behind_code": p.rejoin_behind_code,
                    "rejoin_ahead_code": p.rejoin_ahead_code,
                    "undercut_target": p.undercut_target,
                    "undercut_viable": p.undercut_viable,
                    "insight": p.insight,
                }
                for p in predictions
            ]
        })

    @app.get("/sessions")
    async def get_sessions(year: int = 2026) -> JSONResponse:
        """Lista fixtures locais disponíveis e o calendário oficial da Fórmula 1 (2026, 2025, 2024)."""
        from .domain.session_catalog import fetch_openf1_sessions, list_local_fixtures, get_season_calendar
        fixtures_dir = Path(__file__).resolve().parents[2] / "data" / "fixtures"
        locals_list = list_local_fixtures(fixtures_dir)
        calendar_list = get_season_calendar(year=year, fixtures_dir=fixtures_dir)
        remote_list = fetch_openf1_sessions(year=year)
        if not remote_list:
            remote_list = calendar_list

        if hasattr(hub.runner, "fixture") and hasattr(hub.runner.fixture, "session"):
            current_circuit = hub.runner.fixture.session.get("circuit")
        elif hasattr(hub.runner, "session"):
            current_circuit = hub.runner.session.get("circuit_short_name") or hub.runner.session.get("circuit", "Live")
        else:
            current_circuit = "F1"
        is_live = isinstance(hub.runner, (OpenF1LiveRunner, FastF1SignalRRunner))
        is_signalr = isinstance(hub.runner, FastF1SignalRRunner)
        return JSONResponse({
            "current": current_circuit,
            "is_live": is_live,
            "is_signalr": is_signalr,
            "year": year,
            "local": [
                {
                    "id": s.id,
                    "name": s.name,
                    "circuit": s.circuit,
                    "year": s.year,
                    "tier": s.tier,
                    "path": s.path,
                    "laps_total": s.laps_total,
                    "is_full_race": s.is_full_race,
                }
                for s in locals_list
            ],
            "calendar": calendar_list,
            "remote": remote_list,
        })

    @app.post("/sessions/switch_signalr")
    async def switch_signalr(circuit: str = "Mexico City") -> JSONResponse:
        """Conecta o dashboard diretamente ao feed ao vivo oficial da F1 via SignalR."""
        try:
            new_runner = FastF1SignalRRunner(circuit_hint=circuit)
            hub.switch_runner(new_runner)
            app.state.runner = new_runner
            log.info("Conectado ao vivo com sucesso ao feed SignalR da F1 (%s)", circuit)
            return JSONResponse({
                "ok": True,
                "circuit": circuit,
                "year": new_runner.session_info.get("year", 2024),
                "name": f"SignalR F1 Oficial - {circuit}",
                "live": True,
                "source": "signalr",
            })
        except Exception as e:
            log.error("Erro ao conectar ao SignalR: %s", e)
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/sessions/switch_live")
    async def switch_live(session_key: int) -> JSONResponse:
        """Conecta o dashboard diretamente à sessão ao vivo da OpenF1."""
        try:
            new_runner = OpenF1LiveRunner(session_key=session_key)
            hub.switch_runner(new_runner)
            app.state.runner = new_runner
            circuit_name = new_runner.session.get("circuit_short_name") or new_runner.session.get("circuit", "Live")
            log.info("Conectado ao vivo com sucesso à sessão OpenF1 %d (%s)", session_key, circuit_name)
            return JSONResponse({
                "ok": True,
                "circuit": circuit_name,
                "year": new_runner.session.get("year", 2026),
                "name": f"Ao Vivo - {circuit_name}",
                "live": True,
            })
        except Exception as e:
            log.error("Erro ao conectar à sessão ao vivo %d: %s", session_key, e)
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/sessions/load_gp")
    async def load_gp(circuit: str, year: int = 2026, round_num: int = 1) -> JSONResponse:
        """Carrega qualquer Grande Prêmio do calendário (gerando a sessão completa se necessário)."""
        from .domain.session_catalog import ensure_race_fixture
        try:
            target = ensure_race_fixture(circuit=circuit, year=year, round_num=round_num)
            new_runner = Runner(target.path)
            hub.switch_runner(new_runner)
            app.state.runner = new_runner
            log.info("GP carregado com sucesso: %s (%s)", target.name, target.path)
            return JSONResponse({
                "ok": True,
                "circuit": new_runner.fixture.session.get("circuit"),
                "year": new_runner.fixture.session.get("year"),
                "name": target.name,
                "fixture_id": target.id,
            })
        except Exception as e:
            log.error("Erro ao carregar GP %s: %s", circuit, e)
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/sessions/switch")
    async def switch_session(fixture_id: str) -> JSONResponse:
        """Troca a sessão/corrida ativa em tempo real sem derrubar o servidor."""
        from .domain.session_catalog import list_local_fixtures
        fixtures_dir = Path(__file__).resolve().parents[2] / "data" / "fixtures"
        locals_list = list_local_fixtures(fixtures_dir)

        # Localiza o arquivo da fixture
        target = next((s for s in locals_list if s.id == fixture_id or Path(s.path).stem.replace(".json", "") == fixture_id), None)
        if not target:
            return JSONResponse({"ok": False, "error": f"Fixture '{fixture_id}' não encontrada no acervo local"}, status_code=404)

        try:
            new_runner = Runner(target.path)
            hub.switch_runner(new_runner)
            app.state.runner = new_runner
            log.info("Sessão trocada com sucesso para %s (%s)", target.name, target.path)
            return JSONResponse({
                "ok": True,
                "circuit": new_runner.fixture.session.get("circuit"),
                "year": new_runner.fixture.session.get("year"),
                "name": target.name,
            })
        except Exception as e:
            log.error("Erro ao alternar para fixture %s: %s", target.path, e)
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/sessions/download")
    async def download_session(session_key: int) -> JSONResponse:
        """Baixa uma nova corrida da OpenF1 sob demanda para o acervo local."""
        from .domain.session_catalog import download_openf1_fixture
        fixtures_dir = Path(__file__).resolve().parents[2] / "data" / "fixtures"
        dest_file = fixtures_dir / f"openf1_{session_key}.json.gz"
        try:
            download_openf1_fixture(session_key=session_key, out_path=dest_file, minutes=3.0, offset_min=5.0)
            return JSONResponse({"ok": True, "path": str(dest_file), "id": f"openf1_{session_key}"})
        except Exception as e:
            log.error("Erro ao baixar GP %d: %s", session_key, e)
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        q = hub.subscribe()
        log.info("cliente conectado (%d no total)", len(hub.queues))
        sender: asyncio.Task | None = None
        send_lock = asyncio.Lock()

        async def _safe_send(payload: dict[str, Any]) -> None:
            async with send_lock:
                await asyncio.wait_for(ws.send_json(payload), timeout=WS_SEND_TIMEOUT)

        try:
            curr = hub.runner
            await _safe_send(curr.hello().model_dump(mode="json"))
            for msg in curr.snapshot_messages():
                # Dispara transcrição de rádios do histórico inicial que ainda estejam pendentes
                if hasattr(msg, "kind") and msg.kind == "radio" and hasattr(msg, "item") and msg.item.state == "transcribing":
                    hub._schedule_radio_processing(msg.item.n, msg.item.url)
                await _safe_send(msg.model_dump(mode="json"))
            await _safe_send({"kind": "clock", "t": round(curr.clock.now(), 3),
                              "rate": curr.clock.rate, "playing": curr.clock.playing})

            async def _sender() -> None:
                while True:
                    msg = await q.get()
                    await _safe_send(msg)

            sender = asyncio.create_task(_sender())
            while True:
                if sender.done():
                    break
                try:
                    raw = await asyncio.wait_for(
                        ws.receive_json(),
                        timeout=WS_HEARTBEAT_INTERVAL,
                    )
                except asyncio.TimeoutError:
                    if sender.done():
                        break
                    await _safe_send({
                        "kind": "ping",
                        "t": round(hub.runner.clock.now(), 3),
                    })
                    continue

                curr = hub.runner
                if isinstance(raw, dict):
                    kind = raw.get("kind")
                    if kind == "ping":
                        pong: dict[str, Any] = {
                            "kind": "pong",
                            "t": round(curr.clock.now(), 3),
                        }
                        if "ts" in raw:
                            pong["ts"] = raw["ts"]
                        await _safe_send(pong)
                        continue
                    if kind == "pong":
                        continue

                try:
                    cmd = _CLIENT.validate_python(raw)
                except Exception:
                    cmd = None
                if isinstance(cmd, SubTelemetry):
                    msg = curr.telemetry_window(cmd.drivers, cmd.frm, cmd.to, lap=getattr(cmd, "lap", None))
                    await _safe_send(msg.model_dump(mode="json"))
                    continue
                if cmd is not None:
                    _handle(curr, raw)
                    if isinstance(cmd, Seek):
                        # o cliente que saltou não pode esperar o próximo tick
                        for msg in curr.snapshot_messages():
                            await _safe_send(msg.model_dump(mode="json"))
                        hub.broadcast_sync({
                            "kind": "clock",
                            "t": round(curr.clock.now(), 3),
                            "rate": curr.clock.rate,
                            "playing": curr.clock.playing,
                        })
                await _safe_send({"kind": "clock", "t": round(curr.clock.now(), 3),
                                  "rate": curr.clock.rate,
                                  "playing": curr.clock.playing})
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass
        except Exception:
            pass
        finally:
            if sender is not None:
                sender.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await sender
            hub.unsubscribe(q)

    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
