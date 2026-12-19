# F1 Telemetry PitWall Live

Formula 1 live timing, telemetry, and race strategy pit-wall dashboard.
Supports **live sessions** and **deterministic local replay** using recorded fixtures.

> Portuguese documentation: [README.md](README.md) · License: [LICENSE](LICENSE) (MIT)

---

## Architecture

- **Backend (`backend/app/`)**: Python 3.12 + FastAPI + Uvicorn + Pydantic (`contracts.py`).
  - `Hub` + `Runner` stream session state over `/ws` with non-blocking slow-consumer frame dropping and 2 Hz `clock` heartbeats.
  - **Sources (`backend/app/sources/`)**:
    - Replay runner reading compressed `.json.gz` fixtures (`data/fixtures/`).
    - Live runners for **OpenF1** (`PITWALL_SOURCE=openf1`) and **FastF1 SignalR** (`PITWALL_SOURCE=signalr`).
  - **Domain (`backend/app/domain/`)**: Timing tower, track geometry/progress, pit-window strategy engine, session catalog, and optional CPU team-radio transcription/TTS.
- **Frontend (`frontend/src/`)**: React 19 + TypeScript + Vite 7 + Tailwind CSS 4 + Canvas + uPlot.
  - Components: `TopBar`, `Transport`, `RaceControlTicker`, `TimingTower`, `TrackMap`, `RadioFeed` / `PitWindowWidget`, `TelemetryCompare`, and `SessionSelectorModal`.
  - Vite dev server proxies `/ws`, `/track`, `/positions_timeline`, `/strategy`, `/health`, `/sessions`, and `/tts` to `PITWALL_BACKEND` (default `http://127.0.0.1:8000`).
  - Includes EN / PT-BR interface language toggle in the top bar.

---

## Quickstart (Local)

### 1. Backend

```bash
# Create Python 3.12 virtual environment
python -m venv .venv
.venv\Scripts\python -m pip install -r backend\requirements.txt

# Run backend tests (offline, no network required)
cd backend
..\.venv\Scripts\python -m pytest

# Start API & WebSocket server
..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install

# Type-check & production build
npm run build

# Start dev server on http://127.0.0.1:5174
npm run dev
```

---

## Docker Compose

`docker-compose.yml` orchestrates both services:

```bash
docker compose up --build
```

- **`backend`** (port `${BACKEND_PORT:-8000}:8000`): runs `uvicorn app.main:app --host 0.0.0.0 --port 8000` with a healthcheck on `GET /health`. Supports `PITWALL_SOURCE` and `PITWALL_SESSION_KEY`.
- **`frontend`** (port `${FRONTEND_PORT:-5174}:5174`): runs Vite dev server on `0.0.0.0:5174` and proxies backend calls to `PITWALL_BACKEND=http://backend:8000`.

---

## Read-Only Demo Mode (`F1_DEMO_MODE=true`)

Set `F1_DEMO_MODE=true` (accepts `1`, `true`, `yes`, `on`) to run a public read-only instance:

- `GET /health` reports `"demo_mode": true`.
- Mutating `POST` endpoints (`/sessions/switch*`, `/sessions/load_gp`, `/sessions/download`) are blocked with **HTTP 403** (`{"ok": false, "demo_mode": true, "error": "..."}`).
- Read endpoints (`GET /health`, `GET /sessions`, `GET /track`, `GET /positions_timeline`, `GET /strategy`, `GET /tts`) and WebSocket `/ws` playback controls remain available.

---

## WebSocket & HTTP API Overview

### WebSocket (`/ws`)

On connect, the server sends a `hello` handshake (session metadata, driver roster, preloaded track geometry, fidelity flags, and seekable `span`), initial state snapshots, and a `clock` message.

- **Server → Client (`kind`)**: `hello`, `clock`, `positions`, `timing`, `radio`, `strategy`, `race_control`, `weather`, `telemetry`, `health`, `ping`, `pong`.
- **Client → Server (`kind`)**:
  - `{"kind": "play"}` / `{"kind": "pause"}`
  - `{"kind": "seek", "t": <seconds>}`
  - `{"kind": "rate", "x": <0..32>}`
  - `{"kind": "sub_telemetry", "drivers": [1, 16], "frm": <t0>, "to": <t1>, "lap": <optional>}`
  - `{"kind": "ping", "ts": <optional>}`

### HTTP Endpoints

| Method | Path | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Service discovery (`ws` and `health` paths) |
| `GET` | `/health` | Runner state, connected clients, dropped frames, source health, and `demo_mode` flag |
| `GET` | `/track` | Track centerline, turns, splits, and DRS zones |
| `GET` | `/positions_timeline` | Preloaded car position timeline for smooth replay scrubbing |
| `GET` | `/strategy` | Pit-window, rejoin position, and undercut/overcut predictions |
| `GET` | `/sessions` | Lists local fixtures and season calendar (`?year=2026`) |
| `GET` | `/tts` | Synthesizes team radio speech audio (`?text=...&fx=true`) |
| `POST` | `/sessions/switch` | Switch active replay fixture (`?fixture_id=...`; guarded by `F1_DEMO_MODE`) |
| `POST` | `/sessions/switch_live` | Connect to live OpenF1 session (`?session_key=...`; guarded by `F1_DEMO_MODE`) |
| `POST` | `/sessions/switch_signalr` | Connect to official SignalR feed (`?circuit=...`; guarded by `F1_DEMO_MODE`) |
| `POST` | `/sessions/load_gp` | Load or generate a calendar GP (`?circuit=...&year=...&round_num=...`; guarded by `F1_DEMO_MODE`) |
| `POST` | `/sessions/download` | Download an OpenF1 window locally (`?session_key=...`; guarded by `F1_DEMO_MODE`) |
