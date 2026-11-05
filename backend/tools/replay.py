"""CLI de replay — emite a timeline no ritmo do relógio.

Uso:
    python -m tools.replay --fixture ../data/fixtures/mexico2026_r_20m.json.gz --speed 10 --duration 20
"""

from __future__ import annotations

import argparse
import sys
import time
from bisect import bisect_left
from collections import Counter
from pathlib import Path

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from app.clock import ReplayClock
from app.fixture import Fixture
from app.sources.replay import ReplaySource


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--speed", type=float, default=1.0)
    ap.add_argument("--duration", type=float, default=None, help="segundos de parede")
    ap.add_argument("--hz", type=float, default=5.0, help="taxa de lotes de posição")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--from", dest="frm", type=float, default=None,
                    help="segundo de sessão inicial (padrão: início da janela de posições)")
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    src = ReplaySource(fx, hz=args.hz)
    tl = src.timeline()
    if not tl:
        print("fixture vazia")
        return 1

    window_start, _ = fx.span()
    start = args.frm if args.frm is not None else max(tl[0].t, window_start)
    times = [e.t for e in tl]
    cursor0 = bisect_left(times, start)

    clock = ReplayClock(start=start, rate=args.speed)
    clock.play()

    counts: Counter[str] = Counter()
    cars_seen: set[int] = set()
    wall0 = time.perf_counter()
    last_print = 0.0

    def on_event(e) -> None:
        nonlocal last_print
        counts[e.kind] += 1
        if e.kind == "positions":
            for c in e.payload:
                cars_seen.add(c["n"])
        if args.quiet:
            return
        if e.t - last_print >= 1.0:
            last_print = e.t
            print(f"  t={e.t:8.1f}s  {e.kind:12s} " +
                  (f"{len(e.payload)} carros" if e.kind == "positions" else str(e.payload)[:60]))

    until = start + args.duration * args.speed if args.duration else None
    total = src.run(clock, on_event, until=until, poll=0.005, cursor=cursor0)

    wall = time.perf_counter() - wall0
    advanced = clock.now() - start
    print(f"\neventos: {total}  carros vistos: {len(cars_seen)}")
    print(f"tipos: {dict(counts)}")
    print(f"parede {wall:.2f}s · sessão +{advanced:.2f}s · "
          f"erro de ritmo {abs(advanced - wall * args.speed) / max(wall, 1e-9) * 100:.3f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
