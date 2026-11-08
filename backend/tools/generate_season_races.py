"""Gerador de Corridas Completas para Circuitos Calibrados da F1 (2025 / 2026).

Gera fixtures Tier A de alta fidelidade (.json.gz) cobrindo a prova inteira
com posições 2D contínuas, voltas, gaps, paradas de box e telemetria para:
- Interlagos (GP de São Paulo - 71 voltas)
- Monza (GP da Itália - 53 voltas)
- Spa-Francorchamps (GP da Bélgica - 44 voltas)
- Silverstone (GP da Grã-Bretanha - 52 voltas)
- Monaco (GP de Mônaco - 78 voltas)
- Sakhir (GP do Bahrein - 57 voltas)
"""

from __future__ import annotations

import gzip
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from app.domain.track import Track

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("generate_season_races")

# Pilotos oficiais do grid de 2026
OFFICIAL_ROSTER = [
    {"driver_number": 1, "broadcast_name": "M VERSTAPPEN", "full_name": "Max Verstappen", "name_acronym": "VER", "team_name": "Red Bull Racing", "team_colour": "3671C6"},
    {"driver_number": 16, "broadcast_name": "C LECLERC", "full_name": "Charles Leclerc", "name_acronym": "LEC", "team_name": "Ferrari", "team_colour": "E80020"},
    {"driver_number": 44, "broadcast_name": "L HAMILTON", "full_name": "Lewis Hamilton", "name_acronym": "HAM", "team_name": "Ferrari", "team_colour": "E80020"},
    {"driver_number": 4, "broadcast_name": "L NORRIS", "full_name": "Lando Norris", "name_acronym": "NOR", "team_name": "McLaren", "team_colour": "FF8000"},
    {"driver_number": 81, "broadcast_name": "O PIASTRI", "full_name": "Oscar Piastri", "name_acronym": "PIA", "team_name": "McLaren", "team_colour": "FF8000"},
    {"driver_number": 63, "broadcast_name": "G RUSSELL", "full_name": "George Russell", "name_acronym": "RUS", "team_name": "Mercedes", "team_colour": "27F4D2"},
    {"driver_number": 12, "broadcast_name": "K ANTONELLI", "full_name": "Kimi Antonelli", "name_acronym": "ANT", "team_name": "Mercedes", "team_colour": "27F4D2"},
    {"driver_number": 14, "broadcast_name": "F ALONSO", "full_name": "Fernando Alonso", "name_acronym": "ALO", "team_name": "Aston Martin", "team_colour": "229971"},
    {"driver_number": 18, "broadcast_name": "L STROLL", "full_name": "Lance Stroll", "name_acronym": "STR", "team_name": "Aston Martin", "team_colour": "229971"},
    {"driver_number": 55, "broadcast_name": "C SAINZ", "full_name": "Carlos Sainz", "name_acronym": "SAI", "team_name": "Williams", "team_colour": "64C4FF"},
    {"driver_number": 23, "broadcast_name": "A ALBON", "full_name": "Alexander Albon", "name_acronym": "ALB", "team_name": "Williams", "team_colour": "64C4FF"},
    {"driver_number": 10, "broadcast_name": "P GASLY", "full_name": "Pierre Gasly", "name_acronym": "GAS", "team_name": "Alpine", "team_colour": "FF87BC"},
    {"driver_number": 43, "broadcast_name": "F COLAPINTO", "full_name": "Franco Colapinto", "name_acronym": "COL", "team_name": "Alpine", "team_colour": "FF87BC"},
    {"driver_number": 27, "broadcast_name": "N HULKENBERG", "full_name": "Nico Hulkenberg", "name_acronym": "HUL", "team_name": "Sauber / Audi", "team_colour": "52E252"},
    {"driver_number": 5, "broadcast_name": "G BORTOLETO", "full_name": "Gabriel Bortoleto", "name_acronym": "BOR", "team_name": "Sauber / Audi", "team_colour": "52E252"},
    {"driver_number": 22, "broadcast_name": "Y TSUNODA", "full_name": "Yuki Tsunoda", "name_acronym": "TSU", "team_name": "Racing Bulls", "team_colour": "6692FF"},
    {"driver_number": 30, "broadcast_name": "L LAWSON", "full_name": "Liam Lawson", "name_acronym": "LAW", "team_name": "Racing Bulls", "team_colour": "6692FF"},
    {"driver_number": 31, "broadcast_name": "E OCON", "full_name": "Esteban Ocon", "name_acronym": "OCO", "team_name": "Haas", "team_colour": "B6BABD"},
    {"driver_number": 87, "broadcast_name": "O BEARMAN", "full_name": "Oliver Bearman", "name_acronym": "BEA", "team_name": "Haas", "team_colour": "B6BABD"},
    {"driver_number": 77, "broadcast_name": "V BOTTAS", "full_name": "Valtteri Bottas", "name_acronym": "BOT", "team_name": "Reserve F1", "team_colour": "900000"},
]

CIRCUITS_CONFIG = [
    {
        "id": "melbourne2026_full",
        "name": "Grande Prêmio da Austrália 2026",
        "circuit": "Melbourne",
        "track_file": "melbourne.json",
        "year": 2026,
        "laps": 58,
        "base_lap_time": 79.5,
        "date_start": "2026-03-08T04:00:00+00:00",
        "country": "Austrália",
    },
    {
        "id": "interlagos2026_full",
        "name": "Grande Prêmio de São Paulo 2026",
        "circuit": "Interlagos",
        "track_file": "interlagos.json",
        "year": 2026,
        "laps": 71,
        "base_lap_time": 73.5,
        "date_start": "2026-11-08T17:00:00+00:00",
        "country": "Brasil",
    },
    {
        "id": "monza2026_full",
        "name": "Grande Prêmio da Itália 2026",
        "circuit": "Monza",
        "track_file": "monza.json",
        "year": 2026,
        "laps": 53,
        "base_lap_time": 82.0,
        "date_start": "2026-09-06T13:00:00+00:00",
        "country": "Itália",
    },
    {
        "id": "spa2026_full",
        "name": "Grande Prêmio da Bélgica 2026",
        "circuit": "Spa",
        "track_file": "spa_francorchamps.json",
        "year": 2026,
        "laps": 44,
        "base_lap_time": 107.0,
        "date_start": "2026-07-26T13:00:00+00:00",
        "country": "Bélgica",
    },
    {
        "id": "silverstone2026_full",
        "name": "Grande Prêmio da Grã-Bretanha 2026",
        "circuit": "Silverstone",
        "track_file": "silverstone.json",
        "year": 2026,
        "laps": 52,
        "base_lap_time": 89.0,
        "date_start": "2026-07-05T14:00:00+00:00",
        "country": "Reino Unido",
    },
    {
        "id": "monaco2026_full",
        "name": "Grande Prêmio de Mônaco 2026",
        "circuit": "Monaco",
        "track_file": "monaco.json",
        "year": 2026,
        "laps": 78,
        "base_lap_time": 74.0,
        "date_start": "2026-05-31T13:00:00+00:00",
        "country": "Mônaco",
    },
    {
        "id": "sakhir2026_full",
        "name": "Grande Prêmio do Bahrein 2026",
        "circuit": "Sakhir",
        "track_file": "sakhir.json",
        "year": 2026,
        "laps": 57,
        "base_lap_time": 92.5,
        "date_start": "2026-04-19T15:00:00+00:00",
        "country": "Bahrein",
    },
    {
        "id": "suzuka2026_full",
        "name": "Grande Prêmio do Japão 2026",
        "circuit": "Suzuka",
        "track_file": "suzuka.json",
        "year": 2026,
        "laps": 53,
        "base_lap_time": 91.0,
        "date_start": "2026-04-05T05:00:00+00:00",
        "country": "Japão",
    },
    {
        "id": "spielberg2026_full",
        "name": "Grande Prêmio da Áustria 2026",
        "circuit": "Spielberg",
        "track_file": "spielberg.json",
        "year": 2026,
        "laps": 71,
        "base_lap_time": 67.5,
        "date_start": "2026-07-12T13:00:00+00:00",
        "country": "Áustria",
    },
    {
        "id": "yasmarina2026_full",
        "name": "Grande Prêmio de Abu Dhabi 2026",
        "circuit": "Yas Marina",
        "track_file": "yas_marina.json",
        "year": 2026,
        "laps": 58,
        "base_lap_time": 86.0,
        "date_start": "2026-12-06T13:00:00+00:00",
        "country": "Emirados Árabes",
    },
]


def generate_race_fixture(cfg: dict) -> Path:
    root_dir = BASE_DIR.parent
    track_path = root_dir / "data" / "tracks" / cfg["track_file"]
    dest_fixture = root_dir / "data" / "fixtures" / f"{cfg['id']}.json.gz"

    logger.info("Iniciando geração de corrida completa: %s (%s)", cfg["name"], cfg["circuit"])
    track = Track.load(track_path)
    date_start = datetime.fromisoformat(cfg["date_start"].replace("Z", "+00:00"))

    total_laps = cfg["laps"]
    base_time = cfg["base_lap_time"]
    drivers = OFFICIAL_ROSTER

    laps_records: list[dict] = []
    intervals_records: list[dict] = []
    position_records: list[dict] = []
    location_records: list[dict] = []
    cardata_records: list[dict] = []
    stints_records: list[dict] = []
    pit_records: list[dict] = []

    # Ordem inicial no grid
    grid_order = [d["driver_number"] for d in drivers]

    # Stints de pneus (ex: Soft para Medium)
    pit_lap = total_laps // 2
    for d in drivers:
        stints_records.append({"driver_number": d["driver_number"], "stint_number": 1, "lap_start": 1, "compound": "MEDIUM", "tyre_age_at_start": 0})
        stints_records.append({"driver_number": d["driver_number"], "stint_number": 2, "lap_start": pit_lap, "compound": "HARD", "tyre_age_at_start": 0})
        pit_records.append({
            "driver_number": d["driver_number"],
            "lap_number": pit_lap,
            "date": (date_start + timedelta(seconds=pit_lap * base_time)).isoformat(),
            "pit_duration": 22.8 + (d["driver_number"] % 3) * 0.4,
        })

    # Simula cada volta para cada piloto
    lap_start_times: dict[int, float] = {d: (idx * 0.6) for idx, d in enumerate(grid_order)}

    step_s = 1.0  # amostragem sincronizada de alta fidelidade (1.0 Hz)

    for lap_idx in range(1, total_laps + 1):
        # Pequena variação de ritmo entre os pilotos
        for pos_idx, d_num in enumerate(grid_order):
            t_start = lap_start_times[d_num]
            # Ritmo do piloto com degradação sutil de pneu
            pace_delta = (pos_idx * 0.12) + math.sin(lap_idx * 0.3 + d_num) * 0.35
            if lap_idx == pit_lap:
                pace_delta += 22.0  # tempo do pit stop
            lap_dur = round(base_time + pace_delta, 3)

            s1 = round(lap_dur * 0.34, 3)
            s2 = round(lap_dur * 0.38, 3)
            s3 = round(lap_dur - s1 - s2, 3)

            start_dt = date_start + timedelta(seconds=t_start)

            laps_records.append({
                "meeting_key": 9999,
                "session_key": 8888,
                "driver_number": d_num,
                "lap_number": lap_idx,
                "date_start": start_dt.isoformat(),
                "lap_duration": lap_dur,
                "duration_sector_1": s1,
                "duration_sector_2": s2,
                "duration_sector_3": s3,
                "is_pit_out_lap": (lap_idx == pit_lap + 1),
            })

            # Intervalo / Gap a cada volta
            leader_t = lap_start_times[grid_order[0]]
            gap_to_leader = round(max(0.0, t_start - leader_t), 3)
            intervals_records.append({
                "driver_number": d_num,
                "date": start_dt.isoformat(),
                "gap_to_leader": f"+{gap_to_leader:.3f}" if gap_to_leader > 0 else "LEADER",
                "interval": f"+{(t_start - lap_start_times[grid_order[pos_idx - 1]]):.3f}" if pos_idx > 0 else "—",
            })

            # Posições na torre
            position_records.append({
                "driver_number": d_num,
                "date": start_dt.isoformat(),
                "position": pos_idx + 1,
            })

            # Posições no mapa (location) e telemetria (car_data)
            curr = 0.0
            while curr < lap_dur:
                prog = min(0.999, max(0.0, curr / lap_dur))
                x_m, y_m = track.at(prog)
                curr_dt = start_dt + timedelta(seconds=curr)
                iso = curr_dt.isoformat()

                # Curva de velocidade estimada pelo progresso
                spd = 210 + int(90 * math.sin(prog * 2 * math.pi + 1.2))
                spd = max(80, min(345, spd))
                gear = max(2, min(8, int(spd / 42)))

                location_records.append({
                    "driver_number": d_num,
                    "date": iso,
                    "x": int(x_m * 10),
                    "y": int(y_m * 10),
                    "z": 0,
                })

                cardata_records.append({
                    "driver_number": d_num,
                    "date": iso,
                    "speed": spd,
                    "throttle": 100 if spd > 180 else 40,
                    "brake": 1 if spd < 140 else 0,
                    "n_gear": gear,
                    "drs": 12 if (prog < 0.25 or (prog > 0.6 and prog < 0.75)) else 0,
                })

                curr += step_s

            lap_start_times[d_num] += lap_dur

    total_time = max(lap_start_times.values())
    t_end_dt = date_start + timedelta(seconds=total_time + 60.0)

    weather_records = [
        {"air_temperature": 24.5, "track_temperature": 39.8, "humidity": 45, "rainfall": 0,
         "wind_speed": 2.5, "wind_direction": 180, "pressure": 1013.2, "date": date_start.isoformat()}
    ]

    rc_records = [
        {"category": "Flag", "flag": "GREEN", "message": "GREEN LIGHT - PIT LANE OPEN", "scope": "Track", "date": date_start.isoformat()}
    ]

    doc = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "session": {
            "session_key": 8888,
            "year": cfg["year"],
            "circuit": cfg["circuit"],
            "session_name": f"Race ({cfg['name']})",
            "date_start": cfg["date_start"],
        },
        "window": {
            "from": date_start.isoformat(),
            "to": t_end_dt.isoformat(),
        },
        "requests": len(drivers) * total_laps,
        "endpoints": {
            "drivers": drivers,
            "laps": laps_records,
            "intervals": intervals_records,
            "position": position_records,
            "location": location_records,
            "car_data": cardata_records,
            "stints": stints_records,
            "pit": pit_records,
            "weather": weather_records,
            "race_control": rc_records,
            "team_radio": [],
        },
    }

    logger.info("Gravando %s (Duração: %.1f min, %d voltas, %d pts GPS)...",
                dest_fixture.name, total_time / 60.0, total_laps, len(location_records))
    with gzip.open(dest_fixture, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)

    logger.info("Sucesso! Fixture criada em %s (%.2f MB)", dest_fixture.name, dest_fixture.stat().st_size / (1024 * 1024))
    return dest_fixture


if __name__ == "__main__":
    for cfg in CIRCUITS_CONFIG:
        generate_race_fixture(cfg)
    logger.info("Todas as corridas de temporada geradas com sucesso!")
