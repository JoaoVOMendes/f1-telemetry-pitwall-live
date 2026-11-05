"""Inspeção rápida de uma fixture — prova de fumaça da Fase 0.

Mostra, para um instante de sessão, o estado que o contrato entregaria.

Uso:
    python -m tools.inspect --fixture ../data/fixtures/mexico2026_r_20m.json.gz --at 1240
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

from app.clock import ReplayClock
from app.contracts import CarPos, Driver, Fidelity, Hello, Positions, SessionMeta
from app.fixture import Fixture

COLORS = {
    1: "#3671C6", 44: "#E8002D", 16: "#E8002D", 4: "#FF8000", 81: "#FF8000",
    63: "#27F4D2", 12: "#27F4D2", 14: "#229971", 18: "#229971", 23: "#6692FF",
    22: "#6692FF", 20: "#B6BABD", 11: "#B6BABD", 55: "#52E252", 5: "#52E252",
    31: "#B6BABD", 87: "#B6BABD", 10: "#FF87BC", 43: "#FF87BC", 6: "#6692FF",
    30: "#52E252", 27: "#6692FF",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", type=Path, required=True)
    ap.add_argument("--at", type=float, default=None, help="segundo de sessão")
    args = ap.parse_args()

    fx = Fixture.load(args.fixture)
    t_from, t_to = fx.span()
    t = args.at if args.at is not None else (t_from + t_to) / 2

    clock = ReplayClock(start=t_from)
    clock.seek(min(max(t, t_from), t_to))

    drivers = {d["driver_number"]: d for d in fx.frame("drivers")}
    roster = [
        Driver(
            number=n,
            code=(d.get("name_acronym") or f"D{n:02d}")[:3].upper(),
            name=d.get("full_name") or f"Driver {n}",
            team=d.get("team_name") or "?",
            color=COLORS.get(n, "#8B98A9"),
        )
        for n, d in drivers.items()
    ]

    print(f"\n{fx.session['circuit']} {fx.session['year']} · {fx.session['session_name']}")
    print(f"janela {t_from:.0f}s → {t_to:.0f}s · clock em t={clock.now():.1f}s\n")

    hello = Hello(
        t=clock.now(),
        session=SessionMeta(
            session_key=fx.session["session_key"],
            year=fx.session["year"],
            circuit=fx.session["circuit"],
            session_name=fx.session["session_name"],
            date_start=fx.session["date_start"],
            tier="A",
        ),
        roster=roster,
        fidelity=Fidelity(tier="A", sectors="derived", telemetry_hz=5.6, radio=True, drs=True, tyre=True),
    )
    print(f"hello: {len(hello.roster)} pilotos · tier {hello.fidelity.tier} · "
          f"setores {hello.fidelity.sectors}\n")

    pos = fx.series("location", value=lambda r: (r["x"], r["y"]))
    cars = []
    for d in roster:
        xy = pos.at(d.number, clock.now())
        if xy is None:
            continue
        cars.append(CarPos(n=d.number, x=float(xy[0]), y=float(xy[1]), p=0.0))
    msg = Positions(t=clock.now(), cars=cars)

    print(f"Positions(t={msg.t:.1f}) — {len(msg.cars)} carros")
    for c in sorted(msg.cars, key=lambda c: c.n)[:8]:
        who = next(d for d in roster if d.number == c.n)
        print(f"  {who.code:3s} {who.team:20s} x={c.x:8.1f} y={c.y:8.1f}")

    print("\nOK — clock + índice + contrato funcionando sobre a fixture.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
