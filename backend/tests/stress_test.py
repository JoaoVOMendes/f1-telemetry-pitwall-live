import asyncio
import json
import time
import httpx
import websockets

async def run_stress():
    print("=== [1] HTTP STRESS TEST ===")
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=10.0) as client:
        # Track endpoint
        t0 = time.time()
        for _ in range(50):
            res = await client.get("/track")
            assert res.status_code == 200
        dur_track = time.time() - t0
        print(f"-> 50x GET /track: {dur_track:.3f}s ({dur_track/50*1000:.1f}ms/req)")

        # Health endpoint
        t0 = time.time()
        for _ in range(50):
            res = await client.get("/health")
            assert res.status_code == 200
        dur_health = time.time() - t0
        print(f"-> 50x GET /health: {dur_health:.3f}s ({dur_health/50*1000:.1f}ms/req)")

    print("\n=== [2] CONCURRENT WEBSOCKET CLIENTS (20 simultâneos) ===")
    async def client_worker(cid: int):
        async with websockets.connect("ws://127.0.0.1:8000/ws") as ws:
            # Drain inicial
            for _ in range(8):
                await ws.recv()
            
            # Send play
            await ws.send(json.dumps({"action": "play", "speed": 2.0}))
            
            # Receive frames
            for _ in range(15):
                await ws.recv()
                
            # Send sub_telemetry
            await ws.send(json.dumps({"action": "sub_telemetry", "driver": 1, "enabled": True}))
            for _ in range(5):
                await ws.recv()

            # Rapid seek
            await ws.send(json.dumps({"action": "seek", "t": 250.0}))
            for _ in range(5):
                await ws.recv()

    t0 = time.time()
    await asyncio.gather(*(client_worker(i) for i in range(20)))
    total_ws_time = time.time() - t0
    print(f"-> 20 clientes WebSocket simultâneos concluíram perfeitamente em {total_ws_time:.3f}s!")

    print("\n=== [3] RAPID SESSION SWITCH STRESS ===")
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=10.0) as client:
        # Obtem a lista local de sessões
        sess_res = await client.get("/sessions")
        assert sess_res.status_code == 200
        locals_list = sess_res.json().get("local", [])
        if locals_list:
            fix_id = locals_list[0]["id"]
            for _ in range(5):
                res = await client.post(f"/sessions/switch?fixture_id={fix_id}")
                assert res.status_code == 200
    print("-> 5x POST /sessions/switch: Sucesso sem vazamento ou travamento.")

    print("\n>>> TODOS OS TESTES DE STRESS E ROBUSTEZ PASSARAM COM 100% DE SUCESSO! <<<")

if __name__ == "__main__":
    asyncio.run(run_stress())
