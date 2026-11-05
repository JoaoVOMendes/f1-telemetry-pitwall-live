"""Constrói o traçado de um circuito a partir de uma fixture.

Gera `data/tracks/<circuito>.json` com centroline em metros, splits de setor
calibrados e zonas de DRS. Roda uma vez por circuito; o resultado é versionado.

Uso:
    python -m tools.build_track --fixture ../data/fixtures/mexico2026_r_20m.json.gz \
        --out ../data/tracks/mexico_city.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import numpy as np

from app.domain.track import Track
from app.fixture import Fixture

UNITS_TO_M = 0.1        # validado no E-01: 42.121 unidades ≈ 4.304 m


def _despike(t: np.ndarray, x: np.ndarray, y: np.ndarray, max_speed: float = 1000.0):
    d = np.hypot(np.diff(x), np.diff(y))
    dt = np.maximum(np.diff(t), 1e-9)
    keep = np.ones(len(t), dtype=bool)
    for i in np.where(d / dt > max_speed)[0]:
        keep[i + 1] = False
    return t[keep], x[keep], y[keep]


def _driver_track(fx: Fixture, drv: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    recs = sorted(
        (r for r in fx.frame("location") if int(r["driver_number"]) == drv),
        key=lambda r: r["date"],
    )
    t = np.array([fx.session_time(r["date"]) for r in recs])
    x = np.array([r["x"] for r in recs], dtype=float)
    y = np.array([r["y"] for r in recs], dtype=float)
    ok = t >= 0
    return _despike(t[ok], x[ok], y[ok])


def _resample(xy: np.ndarray, n: int = 600) -> np.ndarray:
    """Reamostra o centroline em arco uniforme e fecha o laço."""
    closed = np.vstack([xy, xy[:1]])
    seg = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = np.linspace(0, cum[-1], n, endpoint=False)
    return np.column_stack([np.interp(s, cum, closed[:, 0]),
                            np.interp(s, cum, closed[:, 1])])


def build_from_fixture(fx: Fixture, n_points: int = 600) -> Track:
    laps = [
        l for l in fx.frame("laps")
        if l.get("duration_sector_1") is not None
        and l.get("duration_sector_2") is not None
        and l.get("lap_duration")
    ]
    if not laps:
        raise SystemExit("fixture sem voltas com setores")

    # A fixture só tem posição dentro da janela gravada — a volta de referência
    # precisa estar contida nela, não basta ser a mais rápida da sessão.
    loc = [fx.session_time(r["date"]) for r in fx.frame("location")]
    if not loc:
        raise SystemExit("fixture sem /location")
    lo, hi = min(loc), max(loc)

    def inside(lap: dict) -> bool:
        t0 = fx.session_time(lap["date_start"])
        return t0 >= lo and t0 + float(lap.get("lap_duration") or 0) <= hi

    candidates = [l for l in laps if inside(l)]
    if not candidates:
        raise SystemExit("nenhuma volta completa dentro da janela de posições")

    best = min(candidates, key=lambda l: l.get("lap_duration") or 1e9)
    ref = int(best["driver_number"])

    t, x, y = _driver_track(fx, ref)
    t0 = fx.session_time(best["date_start"])
    t1 = t0 + float(best["lap_duration"])
    m = (t >= t0) & (t <= t1)
    if m.sum() < 50:
        raise SystemExit("volta de referência sem dados de posição suficientes")

    centerline = _resample(np.column_stack([x[m], y[m]]), n_points)
    track = Track.from_points(fx.session["circuit"], centerline.tolist(),
                              source=f"openf1 lap {best.get('lap_number')} ref {ref}")
    print(f"centroline: {len(centerline)} pontos, "
          f"{track.length_m:.0f} un ({track.length_m * UNITS_TO_M:.0f} m)")

    # ---- splits de setor (mediana entre pilotos/voltas) ----
    drivers = sorted({int(l["driver_number"]) for l in laps})[:8]
    s1s, s2s = [], []
    for drv in drivers:
        try:
            td, xd, yd = _driver_track(fx, drv)
        except Exception:
            continue
        for lap in (l for l in laps if int(l["driver_number"]) == drv):
            base = fx.session_time(lap["date_start"])
            for store, off in ((s1s, lap["duration_sector_1"]),
                               (s2s, lap["duration_sector_1"] + lap["duration_sector_2"])):
                tq = base + float(off)
                k = int(np.searchsorted(td, tq))
                if k <= 0 or k >= len(td):
                    continue
                f = (tq - td[k - 1]) / max(td[k] - td[k - 1], 1e-9)
                px = xd[k - 1] + f * (xd[k] - xd[k - 1])
                py = yd[k - 1] + f * (yd[k] - yd[k - 1])
                store.append(track.project(px, py))

    if s1s and s2s:
        track.splits_m = [float(np.median(s1s)), float(np.median(s2s))]
        print(f"splits: S1 {track.splits_m[0]:.0f} · S2 {track.splits_m[1]:.0f} "
              f"(n={len(s1s)}/{len(s2s)})")

    # ---- zonas de DRS ----
    zones = _drs_zones(fx, track)
    track.drs_zones = zones
    print(f"zonas de DRS: {len(zones)}")

    # ---- para metros ----
    track.xy = track.xy * UNITS_TO_M
    track.cum = track.cum * UNITS_TO_M
    track.length_m = track.length_m * UNITS_TO_M
    track.splits_m = [s * UNITS_TO_M for s in track.splits_m]
    track.drs_zones = [(a * UNITS_TO_M, b * UNITS_TO_M) for a, b in zones]

    print(f"final: {track.length_m:.1f} m · {len(track.xy)} pontos")
    return track


def _drs_zones(fx: Fixture, track: Track) -> list[tuple[float, float]]:
    """Zonas de DRS derivadas de `car_data.drs >= 10`.

    Atenção: a OpenF1 nem sempre popula o campo `drs` (na sessão de teste todos
    os valores vieram nulos). Nesse caso não há zona a derivar — melhor zero
    zonas do que zonas inventadas.
    """
    samples = fx.frame("car_data")
    if not samples:
        return []
    with_drs = [r for r in samples if r.get("drs") is not None]
    if len(with_drs) < 20:
        print("  DRS: campo nulo na fonte — nenhuma zona derivada")
        return []
    opened = [r for r in with_drs if int(r["drs"]) >= 10]
    if len(opened) < 20:
        return []

    # car_data não traz x/y: casa com a posição do mesmo piloto no mesmo instante
    loc = fx.series("location", value=lambda r: (float(r["x"]), float(r["y"])))
    pts = []
    for rec in opened:
        xy = loc.at(int(rec["driver_number"]), fx.session_time(rec["date"]))
        if xy is not None:
            pts.append(track.project(xy[0], xy[1]))
    if len(pts) < 20:
        return []

    s = np.sort(np.array(pts))
    gaps = np.diff(s)
    thr = track.length_m * 0.01
    zones: list[tuple[float, float]] = []
    start = s[0]
    prev = s[0]
    for cur in s[1:]:
        if cur - prev > thr:
            if prev - start > track.length_m * 0.02:
                zones.append((float(start), float(prev)))
            start = cur
        prev = cur
    if prev - start > track.length_m * 0.02:
        zones.append((float(start), float(prev)))
    return zones


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--points", type=int, default=600)
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    track = build_from_fixture(fx, args.points)
    track.to_json(args.out)
    print(f"\ngravado: {args.out} ({args.out.stat().st_size / 1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
