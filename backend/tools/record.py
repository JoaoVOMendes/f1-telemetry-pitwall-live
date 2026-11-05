"""Gravador de fixtures — o que permite testar sem rede e sem GP.

Baixa uma janela de tempo de uma sessão da OpenF1 e grava em .json.gz.
Respeita o limite medido de 3 req/s na origem (usa 1 req/s).

Uso:
    python -m tools.record --session-key 11404 --minutes 3 --out ../data/fixtures/mexico2026.json.gz
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import httpx

BASE = "https://api.openf1.org/v1"
UA = {"User-Agent": "f1-pitwall-recorder/0.1"}
RATE_S = 1.05  # medido: 1 req/s sustentado; 3 req/s estoura em 25% dos casos

# Endpoints volumosos: recortados pela janela de tempo.
WINDOWED = ["car_data", "location"]
# Endpoints leves: baixados inteiros (histórico completo da sessão).
PLAIN = ["position", "intervals", "weather", "race_control",
         "laps", "stints", "pit", "drivers", "team_radio"]


def _get(client: httpx.Client, ep: str, **params) -> list:
    """GET com retry — a OpenF1 devolve 404 e 429 de forma transitória sob carga."""
    q = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"{BASE}/{ep}?{q}"
    last: httpx.Response | None = None
    for attempt in range(4):
        r = client.get(url)
        last = r
        if r.status_code in (429, 404) and attempt < 3:
            time.sleep(2.0 * (attempt + 1))
            continue
        break
    assert last is not None
    last.raise_for_status()
    data = last.json()
    return data if isinstance(data, list) else [data]


def _parse(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session-key", type=int, required=True)
    ap.add_argument("--minutes", type=float, default=3.0, help="janela a partir da largada")
    ap.add_argument("--offset-min", type=float, default=10.0, help="começa N min após o início")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    with httpx.Client(timeout=90.0, headers=UA) as cl:
        sessions = _get(cl, "sessions", session_key=args.session_key)
        sess = sessions[0]
        t0 = _parse(sess["date_start"]) + timedelta(minutes=args.offset_min)
        t1 = t0 + timedelta(minutes=args.minutes)
        print(f"sessao {sess['location']} {sess['year']} {sess['session_name']}")
        print(f"janela: {t0.isoformat()} -> {t1.isoformat()}")

        iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S")
        payload: dict[str, list] = {}
        requests = 0

        for ep in WINDOWED:
            try:
                data = _get(cl, ep, session_key=args.session_key,
                            **{"date>": iso(t0), "date<": iso(t1)})
            except httpx.HTTPStatusError as exc:
                print(f"  !! {ep}: HTTP {exc.response.status_code} — pulando")
                data = []
            payload[ep] = data
            requests += 1
            print(f"  {ep:14s} {len(data):>6} registros")
            time.sleep(RATE_S)

        for ep in PLAIN:
            try:
                data = _get(cl, ep, session_key=args.session_key)
            except httpx.HTTPStatusError as exc:
                print(f"  !! {ep}: HTTP {exc.response.status_code} — pulando")
                data = []
            payload[ep] = data
            requests += 1
            print(f"  {ep:14s} {len(data):>6} registros")
            time.sleep(RATE_S)

    doc = {
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "session": {
            "session_key": sess["session_key"], "year": sess["year"],
            "circuit": sess["location"], "session_name": sess["session_name"],
            "date_start": sess["date_start"],
        },
        "window": {"from": t0.isoformat(), "to": t1.isoformat()},
        "requests": requests,
        "endpoints": payload,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(args.out, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh)
    size = args.out.stat().st_size
    print(f"\ngravado: {args.out} ({size/1024:.1f} KB, {requests} requests)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
