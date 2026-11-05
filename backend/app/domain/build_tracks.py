"""Extrai volta única e limpa usando o endpoint /laps da OpenF1."""
from pathlib import Path
from datetime import datetime, timedelta
import httpx
import numpy as np
from app.domain.track import Track

TRACKS_CONFIG = {
    "monaco": {"session_key": 9523, "driver_number": 1, "lap": 10, "splits": [1150.0, 2250.0]},
    "suzuka": {"session_key": 9496, "driver_number": 1, "lap": 10, "splits": [1750.0, 3600.0]},
    "spielberg": {"session_key": 9550, "driver_number": 1, "lap": 10, "splits": [1350.0, 2900.0]},
    "yas_marina": {"session_key": 9662, "driver_number": 1, "lap": 10, "splits": [1800.0, 3650.0]},
}

def generate_tracks():
    out_dir = Path("data/tracks")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    for circuit_name, cfg in TRACKS_CONFIG.items():
        target_path = out_dir / f"{circuit_name}.json"
        
        print(f"[*] Buscando informações da volta {cfg['lap']} para {circuit_name}...")
        lap_url = f"https://api.openf1.org/v1/laps?session_key={cfg['session_key']}&driver_number={cfg['driver_number']}&lap_number={cfg['lap']}"
        r_lap = httpx.get(lap_url, timeout=20.0)
        if r_lap.status_code != 200 or not r_lap.json():
            print(f"[ERRO] Falha ao obter volta de {circuit_name}")
            continue
            
        lap_info = r_lap.json()[0]
        date_start = lap_info.get("date_start")
        dur = lap_info.get("lap_duration") or 90.0
        
        t_start = datetime.fromisoformat(date_start)
        t_end = t_start + timedelta(seconds=dur)
        
        url_loc = f"https://api.openf1.org/v1/location?session_key={cfg['session_key']}&driver_number={cfg['driver_number']}&date>={t_start.isoformat()}&date<={t_end.isoformat()}"
        r_loc = httpx.get(url_loc, timeout=30.0)
        if r_loc.status_code != 200 or not r_loc.json():
            print(f"[ERRO] Falha nos pontos de {circuit_name}")
            continue
            
        pts = [[p["x"], p["y"]] for p in r_loc.json() if p.get("x") is not None and p.get("y") is not None]
        if len(pts) < 50:
            print(f"[WARN] Poucos pontos para {circuit_name}: {len(pts)}")
            continue
            
        # Garante fechamento
        step = max(1, len(pts) // 180)
        sampled = pts[::step]
        if sampled[0] != sampled[-1]:
            sampled.append(sampled[0])
            
        track = Track.from_points(
            circuit=circuit_name,
            points=sampled,
            splits_m=cfg["splits"],
            source="openf1_gps"
        )
        track.to_json(target_path)
        print(f"[OK] {circuit_name}.json gerado ({track.length_m:.1f} m, {len(sampled)} pontos) -> {target_path}")

if __name__ == "__main__":
    generate_tracks()
