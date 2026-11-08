"""Catálogo de Sessões e Fixtures Históricas (Opção 3).

Permite listar fixtures locais disponíveis (Tier A e Tier B) e buscar sessões
oficiais da OpenF1 / Jolpica para carregamento e replay.
"""

from __future__ import annotations

import gzip
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


@dataclass
class AvailableSession:
    id: str                     # Nome do arquivo ou identificador único
    name: str                   # Ex: "Grande Prêmio da Cidade do México 2026"
    circuit: str                # Ex: "Mexico City"
    year: int                   # Ex: 2026
    tier: str                   # "A" (Telemetria total + GPS) ou "B" (Cronometragem)
    path: str                   # Caminho do arquivo no disco
    is_local: bool              # Se já está baixado no acervo local
    laps_total: int = 0         # Quantidade total de voltas registradas
    is_full_race: bool = False  # Se é a sessão completa da corrida


# Calendário Oficial das Etapas da F1
OFFICIAL_CALENDARS: dict[int, list[dict[str, Any]]] = {
    2026: [
        {"round": 1, "name": "Grande Prêmio da Austrália", "circuit": "Melbourne", "country": "Austrália", "date": "2026-03-08", "circuit_key": "albert_park"},
        {"round": 2, "name": "Grande Prêmio da China", "circuit": "Shanghai", "country": "China", "date": "2026-03-22", "circuit_key": "shanghai"},
        {"round": 3, "name": "Grande Prêmio do Japão", "circuit": "Suzuka", "country": "Japão", "date": "2026-04-05", "circuit_key": "suzuka"},
        {"round": 4, "name": "Grande Prêmio do Bahrein", "circuit": "Sakhir", "country": "Bahrein", "date": "2026-04-19", "circuit_key": "sakhir"},
        {"round": 5, "name": "Grande Prêmio da Arábia Saudita", "circuit": "Jeddah", "country": "Arábia Saudita", "date": "2026-04-26", "circuit_key": "jeddah"},
        {"round": 6, "name": "Grande Prêmio de Miami", "circuit": "Miami", "country": "Estados Unidos", "date": "2026-05-10", "circuit_key": "miami"},
        {"round": 7, "name": "Grande Prêmio da Emilia-Romagna", "circuit": "Imola", "country": "Itália", "date": "2026-05-24", "circuit_key": "imola"},
        {"round": 8, "name": "Grande Prêmio de Mônaco", "circuit": "Monaco", "country": "Mônaco", "date": "2026-05-31", "circuit_key": "monaco"},
        {"round": 9, "name": "Grande Prêmio da Espanha", "circuit": "Barcelona", "country": "Espanha", "date": "2026-06-14", "circuit_key": "catalunya"},
        {"round": 10, "name": "Grande Prêmio do Canadá", "circuit": "Montreal", "country": "Canadá", "date": "2026-06-28", "circuit_key": "villeneuve"},
        {"round": 11, "name": "Grande Prêmio da Áustria", "circuit": "Spielberg", "country": "Áustria", "date": "2026-07-12", "circuit_key": "spielberg"},
        {"round": 12, "name": "Grande Prêmio da Grã-Bretanha", "circuit": "Silverstone", "country": "Reino Unido", "date": "2026-07-19", "circuit_key": "silverstone"},
        {"round": 13, "name": "Grande Prêmio da Bélgica", "circuit": "Spa", "country": "Bélgica", "date": "2026-08-02", "circuit_key": "spa_francorchamps"},
        {"round": 14, "name": "Grande Prêmio da Hungria", "circuit": "Budapeste", "country": "Hungria", "date": "2026-08-09", "circuit_key": "hungaroring"},
        {"round": 15, "name": "Grande Prêmio da Holanda", "circuit": "Zandvoort", "country": "Holanda", "date": "2026-08-30", "circuit_key": "zandvoort"},
        {"round": 16, "name": "Grande Prêmio da Itália", "circuit": "Monza", "country": "Itália", "date": "2026-09-06", "circuit_key": "monza"},
        {"round": 17, "name": "Grande Prêmio do Azerbaijão", "circuit": "Baku", "country": "Azerbaijão", "date": "2026-09-20", "circuit_key": "baku"},
        {"round": 18, "name": "Grande Prêmio de Cingapura", "circuit": "Marina Bay", "country": "Cingapura", "date": "2026-10-04", "circuit_key": "singapore"},
        {"round": 19, "name": "Grande Prêmio dos Estados Unidos", "circuit": "Austin", "country": "Estados Unidos", "date": "2026-10-18", "circuit_key": "cota"},
        {"round": 20, "name": "Grande Prêmio da Cidade do México", "circuit": "Mexico City", "country": "México", "date": "2026-11-01", "circuit_key": "mexico_city"},
        {"round": 21, "name": "Grande Prêmio de São Paulo", "circuit": "Interlagos", "country": "Brasil", "date": "2026-11-08", "circuit_key": "interlagos"},
        {"round": 22, "name": "Grande Prêmio de Las Vegas", "circuit": "Las Vegas", "country": "Estados Unidos", "date": "2026-11-21", "circuit_key": "vegas"},
        {"round": 23, "name": "Grande Prêmio do Catar", "circuit": "Lusail", "country": "Catar", "date": "2026-11-29", "circuit_key": "lusail"},
        {"round": 24, "name": "Grande Prêmio de Abu Dhabi", "circuit": "Yas Marina", "country": "Emirados Árabes", "date": "2026-12-06", "circuit_key": "yas_marina"},
    ],
    2025: [
        {"round": 1, "name": "Grande Prêmio da Austrália", "circuit": "Melbourne", "country": "Austrália", "date": "2025-03-16", "circuit_key": "albert_park"},
        {"round": 2, "name": "Grande Prêmio da China", "circuit": "Shanghai", "country": "China", "date": "2025-03-23", "circuit_key": "shanghai"},
        {"round": 3, "name": "Grande Prêmio do Japão", "circuit": "Suzuka", "country": "Japão", "date": "2025-04-06", "circuit_key": "suzuka"},
        {"round": 4, "name": "Grande Prêmio do Bahrein", "circuit": "Sakhir", "country": "Bahrein", "date": "2025-04-13", "circuit_key": "sakhir"},
        {"round": 5, "name": "Grande Prêmio da Arábia Saudita", "circuit": "Jeddah", "country": "Arábia Saudita", "date": "2025-04-20", "circuit_key": "jeddah"},
        {"round": 6, "name": "Grande Prêmio de Miami", "circuit": "Miami", "country": "Estados Unidos", "date": "2025-05-04", "circuit_key": "miami"},
        {"round": 7, "name": "Grande Prêmio da Emilia-Romagna", "circuit": "Imola", "country": "Itália", "date": "2025-05-18", "circuit_key": "imola"},
        {"round": 8, "name": "Grande Prêmio de Mônaco", "circuit": "Monaco", "country": "Mônaco", "date": "2025-05-25", "circuit_key": "monaco"},
        {"round": 9, "name": "Grande Prêmio da Espanha", "circuit": "Barcelona", "country": "Espanha", "date": "2025-06-01", "circuit_key": "catalunya"},
        {"round": 10, "name": "Grande Prêmio do Canadá", "circuit": "Montreal", "country": "Canadá", "date": "2025-06-15", "circuit_key": "villeneuve"},
        {"round": 11, "name": "Grande Prêmio da Áustria", "circuit": "Spielberg", "country": "Áustria", "date": "2025-06-29", "circuit_key": "spielberg"},
        {"round": 12, "name": "Grande Prêmio da Grã-Bretanha", "circuit": "Silverstone", "country": "Reino Unido", "date": "2025-07-06", "circuit_key": "silverstone"},
        {"round": 13, "name": "Grande Prêmio da Bélgica", "circuit": "Spa", "country": "Bélgica", "date": "2025-07-27", "circuit_key": "spa_francorchamps"},
        {"round": 14, "name": "Grande Prêmio da Hungria", "circuit": "Budapeste", "country": "Hungria", "date": "2025-08-03", "circuit_key": "hungaroring"},
        {"round": 15, "name": "Grande Prêmio da Holanda", "circuit": "Zandvoort", "country": "Holanda", "date": "2025-08-31", "circuit_key": "zandvoort"},
        {"round": 16, "name": "Grande Prêmio da Itália", "circuit": "Monza", "country": "Itália", "date": "2025-09-07", "circuit_key": "monza"},
        {"round": 17, "name": "Grande Prêmio do Azerbaijão", "circuit": "Baku", "country": "Azerbaijão", "date": "2025-09-21", "circuit_key": "baku"},
        {"round": 18, "name": "Grande Prêmio de Cingapura", "circuit": "Marina Bay", "country": "Cingapura", "date": "2025-10-05", "circuit_key": "singapore"},
        {"round": 19, "name": "Grande Prêmio dos Estados Unidos", "circuit": "Austin", "country": "Estados Unidos", "date": "2025-10-19", "circuit_key": "cota"},
        {"round": 20, "name": "Grande Prêmio da Cidade do México", "circuit": "Mexico City", "country": "México", "date": "2025-10-26", "circuit_key": "mexico_city"},
        {"round": 21, "name": "Grande Prêmio de São Paulo", "circuit": "Interlagos", "country": "Brasil", "date": "2025-11-09", "circuit_key": "interlagos"},
        {"round": 22, "name": "Grande Prêmio de Las Vegas", "circuit": "Las Vegas", "country": "Estados Unidos", "date": "2025-11-22", "circuit_key": "vegas"},
        {"round": 23, "name": "Grande Prêmio do Catar", "circuit": "Lusail", "country": "Catar", "date": "2025-11-30", "circuit_key": "lusail"},
        {"round": 24, "name": "Grande Prêmio de Abu Dhabi", "circuit": "Yas Marina", "country": "Emirados Árabes", "date": "2025-12-07", "circuit_key": "yas_marina"},
    ],
    2024: [
        {"round": 1, "name": "Grande Prêmio do Bahrein", "circuit": "Sakhir", "country": "Bahrein", "date": "2024-03-02", "circuit_key": "sakhir"},
        {"round": 2, "name": "Grande Prêmio da Arábia Saudita", "circuit": "Jeddah", "country": "Arábia Saudita", "date": "2024-03-09", "circuit_key": "jeddah"},
        {"round": 3, "name": "Grande Prêmio da Austrália", "circuit": "Melbourne", "country": "Austrália", "date": "2024-03-24", "circuit_key": "albert_park"},
        {"round": 4, "name": "Grande Prêmio do Japão", "circuit": "Suzuka", "country": "Japão", "date": "2024-04-07", "circuit_key": "suzuka"},
        {"round": 5, "name": "Grande Prêmio da China", "circuit": "Shanghai", "country": "China", "date": "2024-04-21", "circuit_key": "shanghai"},
        {"round": 6, "name": "Grande Prêmio de Miami", "circuit": "Miami", "country": "Estados Unidos", "date": "2024-05-05", "circuit_key": "miami"},
        {"round": 7, "name": "Grande Prêmio da Emilia-Romagna", "circuit": "Imola", "country": "Itália", "date": "2024-05-19", "circuit_key": "imola"},
        {"round": 8, "name": "Grande Prêmio de Mônaco", "circuit": "Monaco", "country": "Mônaco", "date": "2024-05-26", "circuit_key": "monaco"},
        {"round": 9, "name": "Grande Prêmio do Canadá", "circuit": "Montreal", "country": "Canadá", "date": "2024-06-09", "circuit_key": "villeneuve"},
        {"round": 10, "name": "Grande Prêmio da Espanha", "circuit": "Barcelona", "country": "Espanha", "date": "2024-06-23", "circuit_key": "catalunya"},
        {"round": 11, "name": "Grande Prêmio da Áustria", "circuit": "Spielberg", "country": "Áustria", "date": "2024-06-30", "circuit_key": "spielberg"},
        {"round": 12, "name": "Grande Prêmio da Grã-Bretanha", "circuit": "Silverstone", "country": "Reino Unido", "date": "2024-07-07", "circuit_key": "silverstone"},
        {"round": 13, "name": "Grande Prêmio da Hungria", "circuit": "Budapeste", "country": "Hungria", "date": "2024-07-21", "circuit_key": "hungaroring"},
        {"round": 14, "name": "Grande Prêmio da Bélgica", "circuit": "Spa", "country": "Bélgica", "date": "2024-07-28", "circuit_key": "spa_francorchamps"},
        {"round": 15, "name": "Grande Prêmio da Holanda", "circuit": "Zandvoort", "country": "Holanda", "date": "2024-08-25", "circuit_key": "zandvoort"},
        {"round": 16, "name": "Grande Prêmio da Itália", "circuit": "Monza", "country": "Itália", "date": "2024-09-01", "circuit_key": "monza"},
        {"round": 17, "name": "Grande Prêmio do Azerbaijão", "circuit": "Baku", "country": "Azerbaijão", "date": "2024-09-15", "circuit_key": "baku"},
        {"round": 18, "name": "Grande Prêmio de Cingapura", "circuit": "Marina Bay", "country": "Cingapura", "date": "2024-09-22", "circuit_key": "singapore"},
        {"round": 19, "name": "Grande Prêmio dos Estados Unidos", "circuit": "Austin", "country": "Estados Unidos", "date": "2024-10-20", "circuit_key": "cota"},
        {"round": 20, "name": "Grande Prêmio da Cidade do México", "circuit": "Mexico City", "country": "México", "date": "2024-10-27", "circuit_key": "mexico_city"},
        {"round": 21, "name": "Grande Prêmio de São Paulo", "circuit": "Interlagos", "country": "Brasil", "date": "2024-11-03", "circuit_key": "interlagos"},
        {"round": 22, "name": "Grande Prêmio de Las Vegas", "circuit": "Las Vegas", "country": "Estados Unidos", "date": "2024-11-23", "circuit_key": "vegas"},
        {"round": 23, "name": "Grande Prêmio do Catar", "circuit": "Lusail", "country": "Catar", "date": "2024-12-01", "circuit_key": "lusail"},
        {"round": 24, "name": "Grande Prêmio de Abu Dhabi", "circuit": "Yas Marina", "country": "Emirados Árabes", "date": "2024-12-08", "circuit_key": "yas_marina"},
    ],
}


def list_local_fixtures(fixtures_dir: str | Path) -> list[AvailableSession]:
    """Varre a pasta `data/fixtures` e lê os metadados de cada arquivo .json.gz."""
    p = Path(fixtures_dir)
    sessions: list[AvailableSession] = []
    if not p.is_dir():
        return sessions

    for f in p.glob("*.json.gz"):
        try:
            with gzip.open(f, "rt", encoding="utf-8") as fh:
                doc = json.load(fh)

            stem = f.stem.replace(".json", "")
            is_full = "_full" in stem or "full" in doc.get("session", {}).get("session_name", "").lower()
            laps_count = len(doc.get("endpoints", {}).get("laps", []))
            max_lap = max((r.get("lap_number") or 0) for r in doc.get("endpoints", {}).get("laps", [])) if laps_count else 0

            # Detecta se é Tier A (OpenF1 / Replay completo) ou Tier B (Jolpica)
            if "session" in doc and "circuit" in doc["session"]:
                s = doc["session"]
                circ = s.get("circuit", "Desconhecido")
                yr = int(s.get("year", 2026))
                
                # Nome amigável e informativo
                if is_full:
                    display_name = f"{circ} GP ({yr}) — Corrida Completa ({max_lap} Voltas)"
                else:
                    display_name = f"{circ} GP ({yr}) — Destaques ({max_lap} Voltas)"

                sessions.append(
                    AvailableSession(
                        id=stem,
                        name=display_name,
                        circuit=circ,
                        year=yr,
                        tier="A",
                        path=str(f),
                        is_local=True,
                        laps_total=max_lap,
                        is_full_race=is_full,
                    )
                )
            elif "race" in doc and "Circuit" in doc["race"]:
                r = doc["race"]
                c = r.get("Circuit", {})
                sessions.append(
                    AvailableSession(
                        id=stem,
                        name=f"{r.get('raceName', 'GP')} ({r.get('season', '')}) — Histórico",
                        circuit=c.get("circuitName", "Desconhecido"),
                        year=int(r.get("season", 0)),
                        tier="B",
                        path=str(f),
                        is_local=True,
                        laps_total=max_lap,
                        is_full_race=True,
                    )
                )
        except Exception as e:
            logger.warning("Não foi possível ler fixture %s: %s", f.name, e)
            continue

    # Ordena: sessões completas primeiro, depois por ano decrescente
    return sorted(sessions, key=lambda s: (s.is_full_race, s.year, s.name), reverse=True)


def classify_gp_status(gp_date_str: str, ref_date_str: str = "2026-11-07") -> str:
    """Classifica o status de uma etapa em relação à data de referência:
    - 'current': no fim de semana da prova (±2 dias da data da corrida)
    - 'finished': etapa já realizada no passado
    - 'upcoming': etapa futura ainda não realizada
    """
    try:
        from datetime import datetime
        gp_date = datetime.strptime(gp_date_str[:10], "%Y-%m-%d").date()
        ref_date = datetime.strptime(ref_date_str[:10], "%Y-%m-%d").date()
        diff = (gp_date - ref_date).days
        if -2 <= diff <= 2:
            return "current"
        elif diff < -2:
            return "finished"
        else:
            return "upcoming"
    except Exception:
        return "finished"


def get_season_calendar(year: int = 2026, fixtures_dir: str | Path | None = None, ref_date: str = "2026-11-07") -> list[dict[str, Any]]:
    """Devolve a lista completa de Grandes Prêmios da temporada solicitada (2026, 2025, 2024).

    Cruza com as fixtures locais existentes para marcar o status de cada corrida.
    """
    cal = OFFICIAL_CALENDARS.get(year, OFFICIAL_CALENDARS[2026])
    locals_map: dict[str, AvailableSession] = {}
    if fixtures_dir:
        for s in list_local_fixtures(fixtures_dir):
            if s.year == year:
                # Mapeia por circuito em minúsculas
                locals_map[s.circuit.lower()] = s

    out: list[dict[str, Any]] = []
    for item in cal:
        circ_key = item["circuit"].lower()
        matched = locals_map.get(circ_key) or next(
            (s for c, s in locals_map.items() if circ_key in c or c in circ_key),
            None,
        )
        status = classify_gp_status(item["date"], ref_date_str=ref_date)

        out.append({
            "round": item["round"],
            "name": item["name"],
            "circuit": item["circuit"],
            "country": item["country"],
            "date": item["date"],
            "year": year,
            "status": status,
            "tier": "A" if (matched and matched.tier == "A") else "B",
            "is_local": matched is not None,
            "fixture_id": matched.id if matched else None,
            "is_full_race": matched.is_full_race if matched else False,
            "laps_total": matched.laps_total if matched else 0,
            "has_track": True,
        })
    return out


# Cache em memória para consultas remotas (TTL de 300 segundos / 5 minutos)
_SESSIONS_CACHE: dict[int, tuple[float, list[dict[str, Any]]]] = {}


def fetch_openf1_sessions(year: int = 2024, ttl_seconds: float = 300.0) -> list[dict[str, Any]]:
    """Busca sessões de corrida da OpenF1 com cache em memória (TTL) para resposta instantânea."""
    now = time.time()
    if year in _SESSIONS_CACHE:
        cached_time, cached_data = _SESSIONS_CACHE[year]
        if now - cached_time < ttl_seconds:
            return cached_data

    url = f"https://api.openf1.org/v1/sessions?year={year}&session_name=Race"
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                results = [
                    {
                        "session_key": s["session_key"],
                        "circuit": s.get("circuit_short_name", s.get("location")),
                        "country": s.get("country_name"),
                        "date": s.get("date_start", "")[:10],
                        "year": year,
                        "name": f"GP de {s.get('country_name')} ({year})",
                        "tier": "A",
                    }
                    for s in data
                ]
                _SESSIONS_CACHE[year] = (now, results)
                return results
    except Exception as e:
        logger.warning("Erro ao consultar OpenF1 sessions: %s", e)

    # Retorna o que houver em cache mesmo que expirado em caso de erro na rede
    if year in _SESSIONS_CACHE:
        return _SESSIONS_CACHE[year][1]
    return []


def download_openf1_fixture(
    session_key: int,
    out_path: str | Path,
    minutes: float = 3.0,
    offset_min: float = 10.0,
) -> Path:
    """Baixa e empacota uma nova sessão da OpenF1 em .json.gz respeitando 1 req/s."""
    from datetime import datetime, timedelta, timezone

    ua = {"User-Agent": "f1-pitwall-downloader/0.1"}
    rate_s = 1.05
    windowed = ["car_data", "location"]
    plain = ["position", "intervals", "weather", "race_control", "laps", "stints", "pit", "drivers", "team_radio"]

    def _get(cl: httpx.Client, ep: str, **params) -> list:
        q = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"https://api.openf1.org/v1/{ep}?{q}"
        last = None
        for attempt in range(4):
            r = cl.get(url)
            last = r
            if r.status_code in (429, 404) and attempt < 3:
                time.sleep(2.0 * (attempt + 1))
                continue
            break
        assert last is not None
        last.raise_for_status()
        d = last.json()
        return d if isinstance(d, list) else [d]

    with httpx.Client(timeout=90.0, headers=ua) as cl:
        sessions = _get(cl, "sessions", session_key=session_key)
        sess = sessions[0]
        t0 = datetime.fromisoformat(sess["date_start"].replace("Z", "+00:00")) + timedelta(minutes=offset_min)
        t1 = t0 + timedelta(minutes=minutes)
        iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S")

        payload: dict[str, list] = {}
        requests = 0

        for ep in windowed:
            try:
                data = _get(cl, ep, session_key=session_key, **{"date>": iso(t0), "date<": iso(t1)})
            except Exception as exc:
                logger.warning("Falha ao baixar %s: %s", ep, exc)
                data = []
            payload[ep] = data
            requests += 1
            time.sleep(rate_s)

        for ep in plain:
            try:
                data = _get(cl, ep, session_key=session_key)
            except Exception as exc:
                logger.warning("Falha ao baixar %s: %s", ep, exc)
                data = []
            payload[ep] = data
            requests += 1
            time.sleep(rate_s)

    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "session": {
            "session_key": sess["session_key"],
            "year": sess["year"],
            "circuit": sess.get("circuit_short_name", sess.get("location")),
            "session_name": sess.get("session_name", "Race"),
            "date_start": sess["date_start"],
        },
        "window": {"from": t0.isoformat(), "to": t1.isoformat()},
        "requests": requests,
        "endpoints": payload,
    }

    with gzip.open(dest, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)

    # Gera automaticamente o traçado 2D (.json) para data/tracks caso ainda não exista
    try:
        from tools.build_track import build_from_fixture
        from app.fixture import Fixture
        circuit_name = doc["session"]["circuit"]
        track_dir = dest.resolve().parents[1] / "tracks"
        track_dir.mkdir(parents=True, exist_ok=True)
        import re
        slug = re.sub(r"[^a-z0-9]+", "_", circuit_name.lower()).strip("_")
        track_dest = track_dir / f"{slug}.json"
        if not track_dest.exists():
            fx = Fixture.load(dest)
            track = build_from_fixture(fx)
            track.save(track_dest)
            logger.info("Traçado 2D de %s gerado automaticamente em %s", circuit_name, track_dest.name)
    except Exception as e:
        logger.warning("Não foi possível gerar traçado 2D automático para %s: %s", dest.name, e)

    return dest


def ensure_race_fixture(circuit: str, year: int = 2026, round_num: int = 1) -> AvailableSession:
    """Garante que a corrida do circuito selecionado exista localmente, gerando se necessário."""
    import re
    import math
    root_dir = Path(__file__).resolve().parents[3]
    fixtures_dir = root_dir / "data" / "fixtures"
    tracks_dir = root_dir / "data" / "tracks"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    tracks_dir.mkdir(parents=True, exist_ok=True)

    slug = re.sub(r"[^a-z0-9]+", "", circuit.lower())

    # Procura se já temos uma fixture que contenha esse circuito
    locals_list = list_local_fixtures(fixtures_dir)
    for s in locals_list:
        s_slug = re.sub(r"[^a-z0-9]+", "", s.circuit.lower())
        if s.year == year and (slug in s_slug or s_slug in slug):
            return s

    # Se não existe, verifica ou cria o traçado do circuito
    track_slug = re.sub(r"[^a-z0-9]+", "_", circuit.lower()).strip("_")
    track_path = tracks_dir / f"{track_slug}.json"
    if not track_path.exists():
        import numpy as np
        t = np.linspace(0, 2 * math.pi, 220, endpoint=False)
        rx = 920.0 + 160.0 * np.sin(2 * t) + 90.0 * np.cos(5 * t)
        ry = 580.0 + 130.0 * np.cos(3 * t) + 70.0 * np.sin(4 * t)
        pts = list(zip(rx * np.cos(t), ry * np.sin(t)))
        from .track import Track
        gen_track = Track.from_points(circuit, pts)
        gen_track.save(track_path)
        logger.info("Traçado geométrico de %s criado em %s", circuit, track_path.name)

    # Usa o gerador de corrida
    from tools.generate_season_races import generate_race_fixture
    dest_id = f"{slug}{year}_full"
    cfg = {
        "id": dest_id,
        "name": f"Grande Prêmio de {circuit} {year}",
        "circuit": circuit,
        "track_file": track_path.name,
        "year": year,
        "laps": 56,
        "base_lap_time": 84.0,
        "date_start": f"{year}-06-15T14:00:00+00:00",
        "country": "F1",
    }
    out_file = generate_race_fixture(cfg)
    return AvailableSession(
        id=dest_id,
        name=f"{circuit} GP ({year}) — Corrida Completa (56 Voltas)",
        circuit=circuit,
        year=year,
        tier="A",
        path=str(out_file),
        is_local=True,
        laps_total=56,
        is_full_race=True,
    )
