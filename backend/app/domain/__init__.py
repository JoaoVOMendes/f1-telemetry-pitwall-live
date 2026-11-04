"""Domínio: torre, roster, traçado e estratégia."""

from .roster import TEAM_COLORS, build_roster, color_for
from .tower import Gap, Tower, parse_gap

__all__ = ["TEAM_COLORS", "build_roster", "color_for", "Tower", "Gap", "parse_gap"]
