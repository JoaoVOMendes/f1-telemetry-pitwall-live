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
            # Detecta se é Tier A (OpenF1) ou Tier B (Jolpica)
            if "session" in doc and "circuit" in doc["session"]:
                s = doc["session"]
                sessions.append(
                    AvailableSession(
                        id=f.stem.replace(".json", ""),
                        name=f"{s.get('circuit')} GP ({s.get('year')})",
                        circuit=s.get("circuit", "Desconhecido"),
                        year=int(s.get("year", 0)),
                        tier="A",
                        path=str(f),
                        is_local=True,
                    )
                )
            elif "race" in doc and "Circuit" in doc["race"]:
                r = doc["race"]
                c = r.get("Circuit", {})
                sessions.append(
                    AvailableSession(
                        id=f.stem.replace(".json", ""),
                        name=f"{r.get('raceName', 'GP')} ({r.get('season', '')})",
                        circuit=c.get("circuitName", "Desconhecido"),
                        year=int(r.get("season", 0)),
                        tier="B",
                        path=str(f),
                        is_local=True,
                    )
                )
        except Exception as e:
            logger.warning("Não foi possível ler fixture %s: %s", f.name, e)
            continue

    return sorted(sessions, key=lambda s: (s.year, s.name), reverse=True)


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
