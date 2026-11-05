"""Valida um traçado contra a fixture — mede o erro que importa.

  A. resíduo lateral: distância de cada amostra de GPS ao centroline
  B. monotonicidade do progresso: o `p` deve crescer, exceto na virada de volta
  C. consistência dos splits: progresso no instante do split vs split calibrado

Uso:
    python -m tools.track_check --fixture ../data/fixtures/mexico2026_r_20m.json.gz \
        --track ../data/tracks/mexico_city.json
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

UNITS_TO_M = 0.1


def _speed_series(fx: Fixture, drv: int):
    recs = sorted(
        (r for r in fx.frame("car_data") if int(r["driver_number"]) == drv),
        key=lambda r: r["date"],
    )
    if not recs:
        return None, None
    t = np.array([fx.session_time(r["date"]) for r in recs])
    v = np.array([float(r.get("speed") or 0.0) for r in recs])
    return t, v


def residuals(fx: Fixture, track: Track, drivers: list[int],
              min_speed_kmh: float = 30.0) -> dict[str, np.ndarray]:
    """Resíduo lateral, separando o piloto de referência dos demais.

    Amostras com velocidade baixa (pit lane, carro parado) ficam de fora: a
    distância ao centroline ali não mede erro de posicionamento, mede o traçado
    do pit lane, que é outro caminho.
    """
    pts = track.xy
    per: dict[int, np.ndarray] = {}
    for drv in drivers:
        recs = sorted(
            (r for r in fx.frame("location") if int(r["driver_number"]) == drv),
            key=lambda r: r["date"],
        )
        if not recs:
            continue
        t = np.array([fx.session_time(r["date"]) for r in recs])
        xy = np.array([[r["x"] * UNITS_TO_M, r["y"] * UNITS_TO_M] for r in recs])

        st, sv = _speed_series(fx, drv)
        keep = np.ones(len(t), dtype=bool)
        if st is not None and len(st) > 2:
            keep = np.interp(t, st, sv) >= min_speed_kmh

        d_all = []
        for k in np.where(keep)[0]:
            px, py = xy[k]
            s = track.project(px, py)
            cx, cy = track.at(s / track.length_m)
            d_all.append(((px - cx) ** 2 + (py - cy) ** 2) ** 0.5)
        if d_all:
            per[drv] = np.asarray(d_all)

    if not per:
        return {"ref": np.array([]), "others": np.array([])}
    # o piloto que gerou o centroline tende a ter resíduo próximo de zero
    ref_drv = min(per, key=lambda d: np.median(per[d]))
    others = np.concatenate([v for k, v in per.items() if k != ref_drv])
    return {"ref": per[ref_drv], "others": others, "ref_driver": ref_drv}


def monotonicity(fx: Fixture, track: Track, drivers: list[int]) -> dict:
    viol, samples, worst = 0, 0, 0.0
    for drv in drivers:
        recs = sorted(
            (r for r in fx.frame("location") if int(r["driver_number"]) == drv),
            key=lambda r: r["date"],
        )
        if len(recs) < 10:
            continue
        p = np.array([
            track.progress(r["x"] * UNITS_TO_M, r["y"] * UNITS_TO_M) for r in recs
        ])
        dp = np.diff(p)
        # descarta a virada de volta (p cai ~1)
        normal = dp[(dp > -0.5) & (dp < 0.5)]
        bad = normal[normal < -0.02]
        viol += int(bad.size)
        worst = max(worst, float(-bad.min()) if bad.size else 0.0)
        samples += int(normal.size)
    return dict(violations=viol, samples=samples,
                pct=viol / samples * 100 if samples else 0.0, worst=worst)


def splits_check(fx: Fixture, track: Track, drivers: list[int]) -> dict:
    laps = [
        l for l in fx.frame("laps")
        if l.get("duration_sector_1") is not None and l.get("duration_sector_2") is not None
    ]
    errs1, errs2 = [], []
    for drv in drivers:
        recs = sorted(
            (r for r in fx.frame("location") if int(r["driver_number"]) == drv),
            key=lambda r: r["date"],
        )
        if len(recs) < 50:
            continue
        t = np.array([fx.session_time(r["date"]) for r in recs])
        x = np.array([r["x"] * UNITS_TO_M for r in recs])
        y = np.array([r["y"] * UNITS_TO_M for r in recs])
        for lap in (l for l in laps if int(l["driver_number"]) == drv):
            base = fx.session_time(lap["date_start"])
            for store, off, target in (
                (errs1, lap["duration_sector_1"], track.splits_m[0] if len(track.splits_m) > 0 else None),
                (errs2, lap["duration_sector_1"] + lap["duration_sector_2"],
                 track.splits_m[1] if len(track.splits_m) > 1 else None),
            ):
                if target is None:
                    continue
                tq = base + float(off)
                k = int(np.searchsorted(t, tq))
                if k <= 0 or k >= len(t):
                    continue
                f = (tq - t[k - 1]) / max(t[k] - t[k - 1], 1e-9)
                px = x[k - 1] + f * (x[k] - x[k - 1])
                py = y[k - 1] + f * (y[k] - y[k - 1])
                store.append(abs(track.project(px, py) - target))
    def stats(v):
        if not v:
            return None
        a = np.array(v)
        return dict(p50=float(np.percentile(a, 50)), p95=float(np.percentile(a, 95)), n=int(a.size))
    return dict(s1=stats(errs1), s2=stats(errs2))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--track", type=Path, required=True)
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    track = Track.load(args.track)
    drivers = sorted({int(r["driver_number"]) for r in fx.frame("location")})[:10]

    print(f"traçado: {track.circuit} · {track.length_m:.1f} m · {len(track.xy)} pontos")
    print(f"pilotos analisados: {len(drivers)}\n")

    r = residuals(fx, track, drivers)
    print("A) resíduo lateral (GPS → centroline, só em pista)")
    for label, arr, limit in (
        (f"referência (piloto {r.get('ref_driver')})", r["ref"], 2.0),
        ("demais pilotos", r["others"], 12.0),
    ):
        if arr.size == 0:
            continue
        p50, p95 = np.percentile(arr, 50), np.percentile(arr, 95)
        ok = "OK" if p95 <= limit else "FORA"
        print(f"   {label:32s} n={arr.size:5d}  p50={p50:5.2f} m  "
              f"p90={np.percentile(arr,90):5.2f}  p95={p95:5.2f} m  "
              f"(≤{limit:.0f} m: {ok})")

    m = monotonicity(fx, track, drivers)
    print("\nB) monotonicidade do progresso")
    print(f"   amostras={m['samples']}  violações={m['violations']} "
          f"({m['pct']:.2f}%)  pior queda={m['worst']:.3f}")
    ok = m["pct"] <= 1.0
    print(f"   critério ≤ 1% de violações: {'OK' if ok else 'FORA'}")

    s = splits_check(fx, track, drivers)
    print("\nC) splits vs progresso projetado")
    for key in ("s1", "s2"):
        v = s[key]
        if v:
            print(f"   {key}: n={v['n']}  p50={v['p50']:.1f} m  p95={v['p95']:.1f} m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
