"""Orçamento de erro do replay — mede e projeta os erros do pipeline.

Mede três coisas sobre a fixture real:
  A. erro de posição em função da taxa de amostragem (projeção: qual Hz basta?)
  B. jitter de emissão do replay em tempo real
  C. erro de gap reconstruído a partir da posição vs /intervals

Uso:
    python -m tools.error_budget --fixture ../data/fixtures/mexico2026_r_20m.json.gz
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import numpy as np

from app.clock import ReplayClock
from app.fixture import Fixture
from app.sources.replay import ReplaySource


# --------------------------------------------------------------- A: posição


def _driver_track(fx: Fixture, drv: int, despike: bool = True):
    recs = sorted(
        (r for r in fx.frame("location") if int(r["driver_number"]) == drv),
        key=lambda r: r["date"],
    )
    t = np.array([fx.session_time(r["date"]) for r in recs])
    x = np.array([r["x"] for r in recs], dtype=float)
    y = np.array([r["y"] for r in recs], dtype=float)
    if not despike:
        return t, x, y

    # Correção: descarta amostras que implicam velocidade fisicamente impossível
    # (> 1000 un/s ≈ 360 km/h). São glitches de GPS, não movimento do carro.
    d = np.hypot(np.diff(x), np.diff(y))
    dt = np.maximum(np.diff(t), 1e-9)
    v = d / dt
    keep = np.ones(len(t), dtype=bool)
    for i in np.where(v > 1000.0)[0]:
        keep[i + 1] = False
    return t[keep], x[keep], y[keep]


def _interp(t_src, v_src, t_q):
    return np.interp(t_q, t_src, v_src)


def _measure_position_error(fx, drivers, factors, despike: bool):
    rows = []
    for f in factors:
        errs = []
        hz_sample = f * 5.6
        for drv in drivers:
            t, x, y = _driver_track(fx, drv, despike=despike)
            if len(t) < 200:
                continue
            step = int(round(1.0 / f))
            idx = np.arange(0, len(t), step)
            if len(idx) < 10:
                continue
            mask = np.ones(len(t), dtype=bool)
            mask[idx] = False
            ti, xi, yi = t[idx], x[idx], y[idx]
            pos = np.clip(np.searchsorted(ti, t[mask], side="right") - 1, 0, len(ti) - 2)
            ok = (t[mask] - ti[pos]) < 2.0        # descarta buracos de dados
            px = np.interp(t[mask], ti, xi)
            py = np.interp(t[mask], ti, yi)
            e = np.hypot(px - x[mask], py - y[mask])[ok] / 10.0   # -> metros
            errs.append(e)
        if not errs:
            continue
        e = np.concatenate(errs)
        rows.append(dict(
            factor=f, hz=hz_sample, n=int(e.size),
            p50=float(np.percentile(e, 50)),
            p90=float(np.percentile(e, 90)),
            p95=float(np.percentile(e, 95)),
            outlier_pct=float((e > 5.0).mean() * 100),
        ))
    return rows


def measure_position_error(fx, drivers, factors=(0.5, 0.25, 0.125)):
    return _measure_position_error(fx, drivers, factors, despike=True)


def measure_position_error_raw(fx, drivers, factors=(0.5, 0.25, 0.125)):
    return _measure_position_error(fx, drivers, factors, despike=False)


# --------------------------------------------------------------- B: jitter


def measure_drift(fx: Fixture, seconds: float = 6.0, speed: float = 10.0):
    """Deriva do relógio de replay: tempo de sessão avançado vs parede × velocidade."""
    src = ReplaySource(fx, hz=5.0)
    tl = src.timeline()
    if not tl:
        return dict(n=0)
    start = tl[0].t
    clock = ReplayClock(start=start, rate=speed)
    clock.play()
    t0 = time.perf_counter()

    def on_event(_e):
        return

    src.run(clock, on_event, until=start + seconds * speed, poll=0.002)
    wall = time.perf_counter() - t0
    advanced = clock.now() - start
    expected = wall * speed
    return dict(
        wall_s=wall, advanced_s=advanced, expected_s=expected,
        drift_s=advanced - expected,
        drift_pct=(advanced - expected) / expected * 100,
        events=len(tl),
    )


# --------------------------------------------------------------- C: gaps


def _parse_gap(v):
    if v is None:
        return None
    s = str(v).strip()
    if not s or "LAP" in s.upper():
        return None
    try:
        return float(s.lstrip("+"))
    except ValueError:
        return None


def measure_gap_consistency(fx: Fixture):
    """Consistência entre `interval` e `gap_to_leader` no mesmo instante.

    Se a torre somar os intervalos para achar o gap do líder, o resultado tem
    de bater com o `gap_to_leader` que a própria API informa. O desvio mede
    quanto essa reconstrução é confiável.
    """
    from collections import defaultdict

    from app.domain.tower import parse_gap

    batches: dict[str, list[dict]] = defaultdict(list)
    for rec in fx.frame("intervals"):
        d = rec.get("date")
        if d:
            # cada piloto tem timestamp próprio (microssegundos diferentes):
            # agrupa no segundo para reconstruir o pelotão de um mesmo instante
            batches[str(d)[:19]].append(rec)

    errs, used, skipped = [], 0, 0
    for rows in batches.values():
        pts = []
        for r in rows:
            g = parse_gap(r.get("gap_to_leader"))
            i = parse_gap(r.get("interval"))
            if g.seconds is None or i.seconds is None:
                skipped += 1
                continue
            pts.append((g.seconds, i.seconds))
        if len(pts) < 10:
            continue
        pts.sort()
        # compara pares adjacentes: gap(i) − gap(i−1) deve ser o intervalo(i).
        # Somar a coluna inteira quebraria quando um piloto fica de fora (LAP/None).
        for (lead_prev, _), (lead, inter) in zip(pts, pts[1:]):
            errs.append(abs((lead - lead_prev) - inter))
        used += 1

    if not errs:
        return dict(batches=used, n=0, skipped=skipped,
                    note="sem amostras numéricas suficientes")
    e = np.array(errs)
    return dict(
        batches=used, n=int(e.size), skipped=skipped,
        p50=float(np.percentile(e, 50)),
        p90=float(np.percentile(e, 90)),
        p95=float(np.percentile(e, 95)),
        max=float(e.max()),
    )


# --------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--seconds", type=float, default=6.0)
    ap.add_argument("--speed", type=float, default=10.0)
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    drivers = sorted({int(r["driver_number"]) for r in fx.frame("location")})[:8]

    print(f"fixture: {fx.session['circuit']} {fx.session['year']} · {len(fx.frame('location'))} amostras")
    print(f"pilotos analisados: {len(drivers)}\n")

    print("A) erro de posição vs taxa de amostragem (interpolação linear, pós-despike)")
    print(f"{'Hz':>6} {'n':>7} {'p50 (m)':>9} {'p90 (m)':>9} {'p95 (m)':>9} {'>5m':>6}")
    a_rows = measure_position_error(fx, drivers)
    for r in a_rows:
        print(f"{r['hz']:>6.2f} {r['n']:>7d} {r['p50']:>9.2f} {r['p90']:>9.2f} "
              f"{r['p95']:>9.2f} {r['outlier_pct']:>5.1f}%")

    print("\n   efeito da correção (mesmo Hz, sem e com filtro):")
    raw = measure_position_error_raw(fx, drivers)
    for rr, cc in zip(raw, a_rows):
        print(f"   {rr['hz']:>4.2f} Hz  p95 {rr['p95']:>6.2f} m -> {cc['p95']:>6.2f} m "
              f"({(cc['p95']/rr['p95']-1)*100:+.0f}%)")

    # projeção: ajuste log-log do p50 e extrapolação para a taxa nativa
    if len(a_rows) >= 2:
        lx = np.log([r["hz"] for r in a_rows])
        ly = np.log([max(r["p50"], 1e-3) for r in a_rows])
        slope, intercept = np.polyfit(lx, ly, 1)
        def proj(hz: float) -> float:
            return float(np.exp(intercept + slope * np.log(hz)))
        print(f"\n   ajuste: erro p50 ∝ Hz^({slope:+.2f})")
        for hz in (5.6, 10.0, 20.0):
            print(f"   projeção a {hz:>4.1f} Hz -> p50 ≈ {proj(hz):.2f} m")

    print(f"\nB) deriva do relógio de replay (speed={args.speed}x, {args.seconds}s de parede)")
    b = measure_drift(fx, args.seconds, args.speed)
    if b.get("wall_s"):
        print(f"   parede={b['wall_s']:.2f}s  sessão={b['advanced_s']:.2f}s  "
              f"esperado={b['expected_s']:.2f}s")
        print(f"   deriva={b['drift_s']*1000:+.1f}ms ({b['drift_pct']:+.3f}%)")

    print("\nC) consistência gap_to_leader vs soma dos intervalos")
    c = measure_gap_consistency(fx)
    if c.get("n"):
        print(f"   lotes={c['batches']} n={c['n']} (ignorados {c['skipped']} LAP/None)")
        print(f"   erro p50={c['p50']:.3f}s  p90={c['p90']:.3f}s  p95={c['p95']:.3f}s  max={c['max']:.2f}s")
    else:
        print(f"   {c}")

    # projeção: menor Hz que mantém p95 abaixo de 2 m
    print("Projeção:")
    for r in a_rows:
        flag = "OK " if r["p95"] <= 2.0 else "fora"
        print(f"   {r['hz']:>4.2f} Hz -> p95 {r['p95']:>5.2f} m  [{flag}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
