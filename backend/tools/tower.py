"""CLI da Timing Tower — imprime o retrato da classificação num instante.

Uso:
    python -m tools.tower --fixture ../data/fixtures/mexico2026_r_20m.json.gz --at 1240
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

from app.domain.roster import build_roster
from app.domain.tower import Tower
from app.fixture import Fixture
from app.sources.replay import ReplaySource

TYRE = {"S": "S", "M": "M", "H": "H", "I": "I", "W": "W"}
BADGE = {"best": "\033[35m", "personal": "\033[32m", "slower": "\033[90m", "none": "\033[90m"}
RESET = "\033[0m"


def fmt_gap(sec: float | None, lapped: bool = False) -> str:
    if lapped:
        return "LAP"
    if sec is None:
        return "—"
    if sec == 0:
        return "LÍDER"
    return f"+{sec:.3f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--at", type=float, default=None)
    ap.add_argument("--rows", type=int, default=22)
    ap.add_argument("--no-color", action="store_true")
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    roster = build_roster(fx.frame("drivers"))
    if not roster:
        print("fixture sem /drivers")
        return 1

    src = ReplaySource(fx, hz=5.0)
    tl = src.timeline()
    t_from, t_to = fx.span()
    t = args.at if args.at is not None else (t_from + t_to) / 2

    tower = Tower(roster)
    tower.feed_all(tl, until=t)
    rows = tower.snapshot(now=t)[: args.rows]

    print(f"\n{fx.session['circuit']} {fx.session['year']} · {fx.session['session_name']}")
    print(f"t = {t:.1f}s · {len(rows)} pilotos\n")
    print(f"{'P':>2}  {'PILOTO':<6} {'EQUIPE':<18} {'GAP':>8} {'INT':>8} "
          f"{'PNEU':>4} {'V':>3} {'ÚLTIMA':>8}  SETORES")
    print("-" * 92)

    for r in rows:
        st = tower.state[r.n]
        sectors = " ".join(
            f"{BADGE.get(state, '')}{('%.3f' % s) if s is not None else '  —  '}{RESET}"
            for s, state in zip(r.sectors, r.sector_state)
        )
        if args.no_color:
            sectors = " ".join(
                f"{('%.3f' % s) if s is not None else '  —  '}" for s in r.sectors
            )
        print(
            f"{(r.pos if r.pos is not None else ('OUT' if r.status == 'OUT' else '-')):>2}  "
            f"{r.code:<6} {tower.roster[r.n].team[:18]:<18} "
            f"{fmt_gap(r.gap_leader, st.gap_leader.lapped):>8} "
            f"{fmt_gap(r.gap_ahead, st.gap_ahead.lapped):>8} "
            f"{(r.compound or '—'):>4} {r.tyre_age:>3} "
            f"{(f'{r.last_lap:.3f}' if r.last_lap else '—'):>8}  {sectors}"
        )

    print("\n\033[35mroxo\033[0m = melhor da sessão · \033[32mverde\033[0m = melhor pessoal · "
          "\033[90mcinza\033[0m = mais lento")
    return 0


if __name__ == "__main__":
    sys.exit(main())
