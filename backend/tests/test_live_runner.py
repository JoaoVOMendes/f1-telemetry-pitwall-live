import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.sources.live_runner import OpenF1LiveRunner


def test_openf1_live_runner_step():
    def handler(request: httpx.Request) -> httpx.Response:
        ep = request.url.path.split("/")[-1]
        if ep == "sessions":
            return httpx.Response(200, json=[{
                "session_key": 9999,
                "year": 2026,
                "circuit_short_name": "Interlagos",
                "session_name": "Race",
                "date_start": "2026-11-05T18:00:00Z"
            }])
        if ep == "drivers":
            return httpx.Response(200, json=[{
                "driver_number": 1,
                "name_acronym": "VER",
                "team_name": "Red Bull Racing"
            }])
        if ep == "position":
            return httpx.Response(200, json=[{
                "date": "2026-11-05T18:01:00Z",
                "driver_number": 1,
                "position": 1
            }])
        if ep == "location":
            return httpx.Response(200, json=[{
                "date": "2026-11-05T18:01:00Z",
                "driver_number": 1,
                "x": 0.0,
                "y": 0.0
            }])
        return httpx.Response(200, json=[])

    cl = httpx.Client(transport=httpx.MockTransport(handler))
    runner = OpenF1LiveRunner(9999, client=cl)
    msgs = runner.step()
    hello = runner.hello()
    assert hello.session.circuit == "Interlagos"
    assert len(runner.roster) == 1
    assert runner.state()["live"] is True
    assert len(msgs) >= 1


def test_switch_live_endpoint(monkeypatch, tmp_path):
    fx_file = tmp_path / "dummy.json.gz"
    import gzip, json
    with gzip.open(fx_file, "wt") as f:
        json.dump({
            "session": {"session_key": 1, "year": 2026, "circuit": "Test", "session_name": "Race", "date_start": "2026-01-01T00:00:00Z"},
            "window": {"from": "2026-01-01T00:00:00Z", "to": "2026-01-01T00:05:00Z"},
            "endpoints": {"drivers": [], "location": [], "position": [], "intervals": [], "stints": [], "laps": [], "weather": [], "race_control": [], "team_radio": [], "pit": [], "car_data": []}
        }, f)

    app = create_app(fx_file)
    with TestClient(app) as client:
        # Testa endpoint /sessions
        resp = client.get("/sessions")
        assert resp.status_code == 200
        assert resp.json()["is_live"] is False

        # Testa switch_live com mock no OpenF1LiveRunner
        def dummy_init(self, session_key, **kwargs):
            self.session_key = session_key
            self.session = {"session_key": session_key, "circuit_short_name": "Sakhir", "year": 2024}
            self.roster = {}
            self.clock = type("DummyClock", (), {"now": lambda s: 0.0, "rate": 1.0, "playing": True})()
            self.hello = lambda: type("DummyHello", (), {"model_dump": lambda s, mode: {"kind": "hello"}})()
            self.snapshot_messages = lambda: []
            self.state = lambda: {"live": True, "circuit": "Sakhir"}
            self.step = lambda: []
            self.TICK = 0.5
            self.play = lambda: None

        monkeypatch.setattr(OpenF1LiveRunner, "__init__", dummy_init)

        switch_resp = client.post("/sessions/switch_live?session_key=9472")
        assert switch_resp.status_code == 200
        data = switch_resp.json()
        assert data["ok"] is True
        assert data["live"] is True
        assert data["circuit"] == "Sakhir"
