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

from .contracts import ClientMsg, Pause, Play, Rate, Seek
from .runner import Runner

_CLIENT = TypeAdapter(ClientMsg)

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
        runner.seek(cmd.t)
        runner.play()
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
        try:
            yield
        finally:
            await hub.stop()

    app = FastAPI(title="F1 PitWall Live", version="0.1.0", lifespan=lifespan)
    app.state.runner = runner
    app.state.hub = hub

    @app.get("/health")
    async def health() -> JSONResponse:
        state = runner.state()
        state["clients"] = len(hub.queues)
        return JSONResponse(state)

    @app.get("/")
    async def root() -> JSONResponse:
        return JSONResponse({
            "app": "f1-pitwall",
            "ws": "/ws",
            "health": "/health",
            "hint": "conecte no WebSocket para receber o contrato",
        })

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        await ws.accept()
        q = hub.subscribe()
        sender: asyncio.Task | None = None
        try:
            await ws.send_json(runner.hello().model_dump(mode="json"))

            async def _sender() -> None:
                while True:
                    msg = await q.get()
                    await ws.send_json(msg)

            sender = asyncio.create_task(_sender())
            while True:
                raw = await ws.receive_json()
                _handle(runner, raw)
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
