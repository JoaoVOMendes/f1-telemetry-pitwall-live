from __future__ import annotations

import gzip
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

T0 = datetime(2026, 11, 1, 20, 0, 0, tzinfo=timezone.utc)


def _iso(s: float) -> str:
    return (T0 + timedelta(seconds=s)).isoformat()


@pytest.fixture()
def fixture_path(tmp_path) -> Path:
    doc = {
        "session": {"session_key": 7, "year": 2026, "circuit": "Testelândia",
                    "session_name": "Race", "date_start": T0.isoformat()},
        "window": {"from": _iso(0), "to": _iso(30)},
        "endpoints": {
            "drivers": [
                {"driver_number": 1, "name_acronym": "VER", "full_name": "Max",
                 "team_name": "Red Bull Racing"},
                {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles",
                 "team_name": "Ferrari"},
            ],
            "location": [
                {"driver_number": 1, "date": _iso(i * 0.2), "x": float(i * 10), "y": 0.0}
                for i in range(50)
            ] + [
                {"driver_number": 16, "date": _iso(i * 0.2), "x": float(i * 11), "y": 5.0}
                for i in range(50)
            ],
            "position": [
                {"driver_number": 1, "date": _iso(0), "position": 1},
                {"driver_number": 16, "date": _iso(0), "position": 2},
            ],
            "intervals": [
                {"driver_number": 1, "date": _iso(0), "interval": 0.0, "gap_to_leader": 0.0},
                {"driver_number": 16, "date": _iso(0), "interval": 2.5, "gap_to_leader": 2.5},
            ],
            "stints": [{"driver_number": 1, "lap_start": 1, "lap_end": 5, "compound": "MEDIUM"}],
            "laps": [{"driver_number": 1, "lap_number": 3, "date_start": _iso(0),
                      "lap_duration": 70.0, "duration_sector_1": 25.0,
                      "duration_sector_2": 25.0, "duration_sector_3": 20.0}],
            "weather": [], "race_control": [], "team_radio": [], "pit": [],
            "car_data": [
                {"driver_number": 1, "date": _iso(i * 0.2), "speed": 200.0 + i,
                 "throttle": 90.0, "brake": 0.0, "n_gear": 5}
                for i in range(30)
            ],
        },
    }
    p = tmp_path / "fx.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return p


@pytest.fixture()
def client(fixture_path):
    app = create_app(fixture_path, speed=1.0)
    with TestClient(app) as c:
        yield c


def _handshake(ws) -> dict:
    """Consome hello + snapshot inicial e devolve a mensagem de hello."""
    hello = ws.receive_json()
    assert hello["kind"] == "hello"
    # depois do hello vem: positions?, timing, clock
    for _ in range(10):
        if ws.receive_json()["kind"] == "clock":
            return hello
    pytest.fail("handshake não terminou")


def _next_clock(ws) -> dict:
    for _ in range(40):
        m = ws.receive_json()
        if m["kind"] == "clock":
            return m
    pytest.fail("sem mensagem de clock")


def test_root_endpoint(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["ws"] == "/ws"


def test_health_reports_session(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["drivers"] == 2
    assert body["circuit"] == "Testelândia"
    assert body["events_total"] > 0
    assert body["playing"] is True
    assert "sources" in body


def test_track_endpoint_without_track(client):
    r = client.get("/track")
    assert r.status_code == 404


def test_websocket_sends_hello(client):
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["kind"] == "hello"
        assert msg["session"]["circuit"] == "Testelândia"
        assert len(msg["roster"]) == 2
        assert msg["fidelity"]["tier"] == "A"


def test_websocket_sends_snapshot_on_connect(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()                 # hello
        kinds = set()
        for _ in range(12):
            kinds.add(ws.receive_json()["kind"])
            if "clock" in kinds:
                break
        assert "timing" in kinds          # estado imediato, sem esperar tick


def test_websocket_streams_positions(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        deadline = time.time() + 5
        while time.time() < deadline:
            msg = ws.receive_json()
            if msg["kind"] == "positions":
                assert all("x" in c and "y" in c and "p" in c for c in msg["cars"])
                return
        pytest.fail("nenhuma posição recebida")


def test_websocket_pause_command(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "pause"})
        assert _next_clock(ws)["playing"] is False


def test_websocket_seek_command(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "seek", "t": 5.0})
        assert _next_clock(ws)["t"] == pytest.approx(5.0, abs=1.0)


def test_hello_carries_seek_span(client):
    """O scrubber da UI precisa da faixa navegável — contrato, não heurística."""
    with client.websocket_connect("/ws") as ws:
        hello = ws.receive_json()
        assert hello["kind"] == "hello"
        span = hello["span"]
        assert span is not None
        assert span["start"] < span["end"]
        assert span["start"] >= 0.0


def test_seek_while_paused_keeps_paused(client):
    """Dar seek pausado não pode retomar o replay: inspecionar volta é o uso."""
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "pause"})
        assert _next_clock(ws)["playing"] is False
        ws.send_json({"kind": "seek", "t": 6.0})
        clock = _next_clock(ws)
        assert clock["playing"] is False
        assert clock["t"] == pytest.approx(6.0, abs=1.0)


def test_seek_pushes_fresh_snapshot(client):
    """Depois de um seek pausado a tela precisa do estado novo, não do anterior."""
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "pause"})
        _next_clock(ws)
        ws.send_json({"kind": "seek", "t": 20.0})
        deadline = time.time() + 5
        seen: dict[str, dict] = {}
        while time.time() < deadline:
            msg = ws.receive_json()
            if msg["kind"] in ("timing", "positions"):
                seen[msg["kind"]] = msg
            if len(seen) == 2:
                break
        assert "timing" in seen, "torre não foi reenviada após o seek"
        assert seen["timing"]["t"] == pytest.approx(20.0, abs=1.5)
        assert len(seen["timing"]["rows"]) == 2


def test_unknown_command_is_ignored(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "nao_existe"})
        assert _next_clock(ws)["rate"] == pytest.approx(1.0)
        ws.send_json({"kind": "rate", "x": 4})
        assert _next_clock(ws)["rate"] == pytest.approx(4.0)


def test_timing_has_rows(client):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        deadline = time.time() + 5
        while time.time() < deadline:
            msg = ws.receive_json()
            if msg["kind"] == "timing":
                assert len(msg["rows"]) == 2
                assert {r["code"] for r in msg["rows"]} == {"VER", "LEC"}
                return
        pytest.fail("nenhuma mensagem de timing recebida")

def test_telemetry_command(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "sub_telemetry", "drivers": [1], "frm": 0.0, "to": 6.0})
        for _ in range(20):
            msg = ws.receive_json()
            if msg["kind"] == "telemetry":
                assert len(msg["series"]) == 1
                s = msg["series"][0]
                assert s["n"] == 1
                assert len(s["t"]) > 0
                assert len(s["speed"]) == len(s["t"])
                return
        pytest.fail("nenhuma mensagem de telemetria recebida")


def test_telemetry_unknown_driver_returns_empty(client):
    with client.websocket_connect("/ws") as ws:
        _handshake(ws)
        ws.send_json({"kind": "sub_telemetry", "drivers": [999], "frm": 0.0, "to": 6.0})
        for _ in range(20):
            msg = ws.receive_json()
            if msg["kind"] == "telemetry":
                assert msg["series"] == []
                return
        pytest.fail("sem resposta de telemetria")


def test_switch_signalr_endpoint(client, monkeypatch):
    from unittest.mock import MagicMock
    import app.main

    # Evita abrir socket de rede real durante o teste do endpoint
    mock_client = MagicMock()
    monkeypatch.setattr("app.sources.fastf1_signalr.FastF1SignalRClient", lambda **kwargs: mock_client)

    res = client.post("/sessions/switch_signalr?circuit=Interlagos")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["circuit"] == "Interlagos"
    assert data["live"] is True
    assert data["source"] == "signalr"


def test_positions_timeline_endpoint(client):
    res = client.get("/positions_timeline")
    assert res.status_code == 200
    timeline = res.json()
    assert isinstance(timeline, list)
    assert len(timeline) > 0
    # Verifica que o primeiro frame possui carros carregados
    assert len(timeline[0]["cars"]) >= 1


def test_websocket_ping_pong_heartbeat(fixture_path, monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "WS_HEARTBEAT_INTERVAL", 0.05)
    app = create_app(fixture_path, speed=1.0)
    with TestClient(app) as c:
        with c.websocket_connect("/ws") as ws:
            _handshake(ws)
            ws.send_json({"kind": "pause"})
            _next_clock(ws)

            ws.send_json({"kind": "ping", "ts": 12345})
            pong = None
            for _ in range(20):
                msg = ws.receive_json()
                if msg["kind"] == "pong":
                    pong = msg
                    break
            assert pong is not None
            assert pong["ts"] == 12345
            assert "t" in pong

            server_ping = None
            deadline = time.time() + 2.0
            while time.time() < deadline:
                msg = ws.receive_json()
                if msg["kind"] == "ping":
                    server_ping = msg
                    break
            assert server_ping is not None
            assert "t" in server_ping

            ws.send_json({"kind": "pong"})
            ws.send_json({"kind": "ping", "ts": 99})
            for _ in range(20):
                msg = ws.receive_json()
                if msg["kind"] == "pong" and msg.get("ts") == 99:
                    return
            pytest.fail("conexão não permaneceu saudável após pong")


def test_websocket_slow_consumer_drops_stale_frames(fixture_path, monkeypatch):
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "WS_QUEUE_MAXSIZE", 3)
    app = create_app(fixture_path, speed=1.0)
    with TestClient(app) as c:
        hub = c.app.state.hub
        slow_q = hub.subscribe(maxsize=2)
        try:
            for seq in range(1, 6):
                hub.broadcast_sync({"kind": "positions", "t": float(seq), "cars": []})
            assert slow_q.qsize() == 2
            assert hub.dropped_frames >= 3
            remaining = [slow_q.get_nowait()["t"], slow_q.get_nowait()["t"]]
            assert remaining == [4.0, 5.0]
        finally:
            hub.unsubscribe(slow_q)

        with c.websocket_connect("/ws") as ws:
            _handshake(ws)
            ws.send_json({"kind": "pause"})
            _next_clock(ws)

            for seq in range(100, 110):
                hub.broadcast_sync({"kind": "positions", "t": float(seq), "cars": []})

            health = c.get("/health").json()
            assert health["dropped_frames"] >= 3

            seen_t = []
            for _ in range(20):
                msg = ws.receive_json()
                if msg["kind"] == "positions":
                    seen_t.append(msg["t"])
                    if msg["t"] == 109.0:
                        break
            assert 109.0 in seen_t


def test_health_reports_demo_mode_flag(fixture_path, monkeypatch):
    monkeypatch.delenv("F1_DEMO_MODE", raising=False)
    app = create_app(fixture_path, speed=1.0)
    with TestClient(app) as c:
        body = c.get("/health").json()
        assert body["demo_mode"] is False

        monkeypatch.setenv("F1_DEMO_MODE", "false")
        assert c.get("/health").json()["demo_mode"] is False

        monkeypatch.setenv("F1_DEMO_MODE", "true")
        assert c.get("/health").json()["demo_mode"] is True


@pytest.mark.parametrize(
    "endpoint",
    [
        "/sessions/switch?fixture_id=mexico2026_full",
        "/sessions/switch_signalr?circuit=Interlagos",
        "/sessions/switch_live?session_key=9472",
        "/sessions/load_gp?circuit=Monza&year=2026&round_num=1",
        "/sessions/download?session_key=9472",
    ],
)
def test_demo_mode_blocks_mutating_session_endpoints(fixture_path, monkeypatch, endpoint):
    monkeypatch.setenv("F1_DEMO_MODE", "true")
    app = create_app(fixture_path, speed=1.0)
    with TestClient(app) as c:
        res = c.post(endpoint)
        assert res.status_code == 403
        data = res.json()
        assert data["ok"] is False
        assert data["demo_mode"] is True
        assert isinstance(data["error"], str) and len(data["error"]) > 0

        # Endpoints de leitura permanecem acessíveis em modo demo
        assert c.get("/health").status_code == 200
        assert c.get("/sessions").status_code == 200


def test_demo_mode_false_allows_session_switch(client, monkeypatch):
    from unittest.mock import MagicMock

    monkeypatch.setenv("F1_DEMO_MODE", "false")
    mock_client = MagicMock()
    monkeypatch.setattr("app.sources.fastf1_signalr.FastF1SignalRClient", lambda **kwargs: mock_client)

    res = client.post("/sessions/switch_signalr?circuit=Interlagos")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_radio_history_endpoint_and_demo_mode(fixture_path, tmp_path, monkeypatch):
    from unittest.mock import MagicMock
    from app.domain.radio import RadioManager, RadioTranscriptResult

    monkeypatch.setenv("F1_DEMO_MODE", "true")
    app = create_app(fixture_path, speed=1.0)
    mgr = RadioManager(
        cache_dir=tmp_path / "radio_cache",
        transcriber=MagicMock(transcribe=MagicMock(return_value=RadioTranscriptResult("Box now", "en", -0.2, 0.01, 1.2, True))),
        translator=MagicMock(translate=MagicMock(return_value="Box agora")),
        downloader=MagicMock(return_value=b"mp3"),
    )
    app.state.hub.runner.radio_mgr = mgr

    with TestClient(app) as c:
        empty = c.get("/radio/history")
        assert empty.status_code == 200 and empty.json()["items"] == []
        mgr.process_radio(16, "https://example.com/lec.mp3")
        mgr.process_radio(1, "https://example.com/ver.mp3")
        res = c.get("/radio/history?driver_number=16&limit=5")
        assert res.status_code == 200
        body = res.json()
        assert body["count"] == 1 and body["driver_number"] == 16
        assert body["items"][0]["n"] == 16 and body["items"][0]["translation"] == "Box agora"
