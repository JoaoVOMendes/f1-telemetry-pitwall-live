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

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter

from .contracts import ClientMsg, Pause, Play, Rate, Seek, SubTelemetry
from .health import HealthMonitor
from .logging import get_logger
from .runner import Runner

_CLIENT = TypeAdapter(ClientMsg)
log = get_logger("server")

DEFAULT_FIXTURE = (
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
        self._task: asyncio.Task | None = None

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)

    async def broadcast_loop(self) -> None:
        tick = self.runner.TICK
        while True:
            await asyncio.sleep(tick)
            try:
                msgs = self.runner.step()
            except Exception:
                continue
            for m in msgs:
                payload = m.model_dump(mode="json")
                for q in list(self.queues):
                    if q.full():
                        continue
                    q.put_nowait(payload)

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
    path = fixture_path or os.environ.get("PITWALL_FIXTURE") or DEFAULT_FIXTURE
    runner = Runner(path, speed=speed)
    hub = Hub(runner)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI):
        runner.play()
        hub.start()
        log.info("sessão carregada: %s %s · %d pilotos · %d eventos",
                 runner.fixture.session["circuit"], runner.fixture.session["year"],
                 len(runner.roster), len(runner.events))
        try:
            yield
        finally:
            await hub.stop()
            log.info("servidor encerrado")

    app = FastAPI(title="F1 PitWall Live", version="0.1.0", lifespan=lifespan)
    app.state.runner = runner
    app.state.hub = hub
    app.state.health = HealthMonitor()

    @app.get("/health")
    async def health() -> JSONResponse:
        state = runner.state()
        state["clients"] = len(hub.queues)
        state["sources"] = [s.model_dump() for s in app.state.health.snapshot()]
        state["degraded"] = app.state.health.is_degraded()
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
        if runner.track is None:
            return JSONResponse({"error": "sem traçado para este circuito"}, status_code=404)
        return JSONResponse(runner.track.to_dict())

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        q = hub.subscribe()
        log.info("cliente conectado (%d no total)", len(hub.queues))
        sender: asyncio.Task | None = None
        try:
            await ws.send_json(runner.hello().model_dump(mode="json"))
            for msg in runner.snapshot_messages():
                await ws.send_json(msg.model_dump(mode="json"))
            await ws.send_json({"kind": "clock", "t": round(runner.clock.now(), 3),
                                "rate": runner.clock.rate, "playing": runner.clock.playing})

            async def _sender() -> None:
                while True:
                    msg = await q.get()
                    await ws.send_json(msg)

            sender = asyncio.create_task(_sender())
            while True:
                raw = await ws.receive_json()
                try:
                    cmd = _CLIENT.validate_python(raw)
                except Exception:
                    cmd = None
                if isinstance(cmd, SubTelemetry):
                    msg = runner.telemetry_window(cmd.drivers, cmd.frm, cmd.to)
                    await ws.send_json(msg.model_dump(mode="json"))
                    continue
                if cmd is not None:
                    _handle(runner, raw)
                    if isinstance(cmd, Seek):
                        # o cliente que saltou não pode esperar o próximo tick
                        for msg in runner.snapshot_messages():
                            await ws.send_json(msg.model_dump(mode="json"))
                await ws.send_json({"kind": "clock", "t": round(runner.clock.now(), 3),
                                    "rate": runner.clock.rate,
                                    "playing": runner.clock.playing})
        except WebSocketDisconnect:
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

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
