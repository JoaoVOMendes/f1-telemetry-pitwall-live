"""Roster — identidade canônica dos pilotos.

Único ponto de tradução entre `driver_number`, código de 3 letras e cor da equipe.
"""

from __future__ import annotations

from ..contracts import Driver

# Cores oficiais por equipe (hex). Mantidas aqui para não depender da API.
TEAM_COLORS: dict[str, str] = {
    "Red Bull Racing": "#3671C6",
    "McLaren": "#FF8000",
    "Ferrari": "#E8002D",
    "Mercedes": "#27F4D2",
    "Aston Martin": "#229971",
    "Alpine": "#FF87BC",
    "Williams": "#64C4FF",
    "Racing Bulls": "#6692FF",
    "RB": "#6692FF",
    "Sauber": "#52E252",
    "Kick Sauber": "#52E252",
    "Audi": "#F50537",
    "Haas": "#B6BABD",
    "Cadillac": "#D4AF37",
}

FALLBACK_COLOR = "#8B98A9"


def color_for(team: str | None) -> str:
    if not team:
        return FALLBACK_COLOR
    return TEAM_COLORS.get(team.strip(), FALLBACK_COLOR)


def build_roster(drivers: list[dict]) -> dict[int, Driver]:
    """Converte o payload de `/drivers` em roster indexado por número."""
    out: dict[int, Driver] = {}
    for d in drivers:
        try:
            number = int(d["driver_number"])
        except (KeyError, TypeError, ValueError):
            continue
        code = (d.get("name_acronym") or f"D{number:02d}")[:3].upper()
        team = d.get("team_name") or ""
        out[number] = Driver(
            number=number,
            code=code,
            name=d.get("full_name") or f"Driver {number}",
            team=team,
            color=color_for(team),
        )
    return out
