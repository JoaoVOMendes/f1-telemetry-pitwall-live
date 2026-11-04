from __future__ import annotations

import pytest

from app.contracts import Driver
from app.domain.roster import build_roster, color_for
from app.domain.tower import Tower, parse_gap
from app.sources.base import RawEvent

ROSTER = {
    1: Driver(number=1, code="VER", name="Max", team="Red Bull Racing", color="#3671C6"),
    16: Driver(number=16, code="LEC", name="Charles", team="Ferrari", color="#E8002D"),
    44: Driver(number=44, code="HAM", name="Lewis", team="Mercedes", color="#27F4D2"),
}


# ------------------------------------------------------------------ gaps


@pytest.mark.parametrize("raw,seconds,lapped", [
    ("+1.234", 1.234, False),
    ("+0.000", 0.0, False),
    ("1.5", 1.5, False),
    ("+1 LAP", None, True),
    ("+2 LAPS", None, True),
    ("1:02.334", 62.334, False),
    ("1:02:03.4", 3723.4, False),
    (None, None, False),
    ("", None, False),
    ("-", None, False),
    ("abc", None, False),
])
def test_parse_gap(raw, seconds, lapped):
    g = parse_gap(raw)
    assert g.lapped is lapped
    if seconds is None:
        assert g.seconds is None
    else:
        assert g.seconds == pytest.approx(seconds)


def test_gap_known_flag():
    assert parse_gap("+2.5").known is True
    assert parse_gap("+1 LAP").known is False


# ------------------------------------------------------------------ torre


def _ev(kind, payload, t=0.0):
    return RawEvent(t=t, kind=kind, payload=payload)


def test_tower_orders_by_position():
    tw = Tower(ROSTER)
    tw.feed(_ev("position", {"driver_number": 1, "position": 1}))
    tw.feed(_ev("position", {"driver_number": 16, "position": 2}))
    tw.feed(_ev("position", {"driver_number": 44, "position": 3}))
    rows = tw.snapshot()
    assert [r.code for r in rows] == ["VER", "LEC", "HAM"]


def test_tower_without_position_goes_last():
    tw = Tower(ROSTER)
    tw.feed(_ev("position", {"driver_number": 16, "position": 1}))
    rows = tw.snapshot()
    assert rows[0].code == "LEC"
    assert rows[-1].pos is None


def test_intervals_fill_gaps():
    tw = Tower(ROSTER)
    tw.feed(_ev("intervals", {"driver_number": 1, "interval": "+0.000", "gap_to_leader": "+0.000"}))
    tw.feed(_ev("intervals", {"driver_number": 16, "interval": "+2.431", "gap_to_leader": "+2.431"}))
    tw.feed(_ev("intervals", {"driver_number": 44, "interval": "+1 LAP", "gap_to_leader": "+1 LAP"}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[16].gap_ahead == pytest.approx(2.431)
    assert rows[44].gap_ahead is None          # lapped: sem número inventado


def test_tyre_age_from_stint():
    tw = Tower(ROSTER)
    tw.feed(_ev("stint", {"driver_number": 1, "lap_start": 10, "compound": "MEDIUM"}))
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 14}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[1].compound == "M"
    assert rows[1].tyre_age == 5               # voltas 10..14


def test_tyre_changes_with_new_stint():
    tw = Tower(ROSTER)
    tw.feed(_ev("stint", {"driver_number": 1, "lap_start": 1, "compound": "SOFT"}))
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 12}))
    tw.feed(_ev("stint", {"driver_number": 1, "lap_start": 13, "compound": "HARD"}))
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 13}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[1].compound == "H"
    assert rows[1].tyre_age == 1


def test_sector_states_best_personal_slower():
    tw = Tower(ROSTER)
    # VER volta 1: melhores da sessão em S1 (28.0) e S3 (25.0)
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 1,
                        "duration_sector_1": 28.0, "duration_sector_2": 30.0,
                        "duration_sector_3": 25.0}))
    # LEC volta 1: S2 é o melhor da sessão; S1 e S3 são os melhores dele
    tw.feed(_ev("lap", {"driver_number": 16, "lap_number": 1,
                        "duration_sector_1": 28.5, "duration_sector_2": 29.5,
                        "duration_sector_3": 25.5}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[16].sector_state == ["personal", "best", "personal"]

    # VER volta 2 pior que ele mesmo em tudo -> slower
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 2,
                        "duration_sector_1": 28.4, "duration_sector_2": 30.2,
                        "duration_sector_3": 25.2}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[1].sector_state == ["slower", "slower", "slower"]


def test_personal_best_is_not_session_best():
    tw = Tower(ROSTER)
    tw.feed(_ev("lap", {"driver_number": 1, "lap_number": 1,
                        "duration_sector_1": 28.0, "duration_sector_2": 30.0,
                        "duration_sector_3": 25.0}))
    tw.feed(_ev("lap", {"driver_number": 16, "lap_number": 1,
                        "duration_sector_1": 29.0, "duration_sector_2": 31.0,
                        "duration_sector_3": 26.0}))
    tw.feed(_ev("lap", {"driver_number": 16, "lap_number": 2,
                        "duration_sector_1": 28.5, "duration_sector_2": 31.5,
                        "duration_sector_3": 26.5}))
    rows = {r.n: r for r in tw.snapshot()}
    # 28.5 é o melhor pessoal da LEC, mas não é o melhor da sessão (28.0 do VER)
    assert rows[16].sector_state[0] == "personal"


def test_lap_duration_and_last_lap():
    tw = Tower(ROSTER)
    tw.feed(_ev("lap", {"driver_number": 44, "lap_number": 5, "lap_duration": 74.213}))
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[44].last_lap == pytest.approx(74.213)
    assert rows[44].lap == 5


def test_feed_all_respects_until():
    tw = Tower(ROSTER)
    events = [
        _ev("position", {"driver_number": 1, "position": 1}, t=10),
        _ev("position", {"driver_number": 16, "position": 2}, t=20),
    ]
    tw.feed_all(events, until=10)
    rows = {r.n: r for r in tw.snapshot()}
    assert rows[1].pos == 1
    assert rows[16].pos is None


def test_unknown_driver_is_ignored():
    tw = Tower(ROSTER)
    tw.feed(_ev("position", {"driver_number": 999, "position": 1}))
    assert len(tw.snapshot()) == 3


# ------------------------------------------------------------------ abandono


def test_driver_becomes_out_when_stale():
    tw = Tower(ROSTER)
    tw.feed(_ev("intervals", {"driver_number": 1, "interval": "+0.000",
                              "gap_to_leader": "+0.000"}, t=0))
    tw.feed(_ev("intervals", {"driver_number": 16, "interval": "+2.000",
                              "gap_to_leader": "+2.000"}, t=0))
    tw.feed(_ev("position", {"driver_number": 1, "position": 1}, t=0))
    tw.feed(_ev("position", {"driver_number": 16, "position": 2}, t=0))

    antes = {r.n: r for r in tw.snapshot(now=60)}
    assert antes[16].status == "RUN"
    assert antes[16].gap_ahead == pytest.approx(2.0)

    depois = {r.n: r for r in tw.snapshot(now=200)}     # 200 s sem notícias
    assert depois[16].status == "OUT"
    assert depois[16].gap_ahead is None                 # não mostra gap congelado
    assert depois[16].gap_leader is None


def test_out_drivers_sort_last():
    tw = Tower(ROSTER)
    for n, pos in ((1, 1), (16, 2), (44, 3)):
        tw.feed(_ev("position", {"driver_number": n, "position": pos}, t=0))
    tw.feed(_ev("intervals", {"driver_number": 44, "interval": "+9.0",
                              "gap_to_leader": "+9.0"}, t=0))
    rows = tw.snapshot(now=500)
    assert rows[-1].n == 44 and rows[-1].status == "OUT"


# ------------------------------------------------------------------ roster


def test_build_roster_and_colors():
    roster = build_roster([
        {"driver_number": 1, "name_acronym": "VER", "full_name": "Max Verstappen",
         "team_name": "Red Bull Racing"},
        {"driver_number": 16, "name_acronym": "LEC", "full_name": "Charles Leclerc",
         "team_name": "Ferrari"},
    ])
    assert roster[1].code == "VER"
    assert roster[1].color == "#3671C6"
    assert roster[16].color == "#E8002D"


def test_unknown_team_gets_fallback_color():
    assert color_for("Equipe Inexistente") == "#8B98A9"
    assert color_for(None) == "#8B98A9"


def test_build_roster_skips_invalid():
    roster = build_roster([{"driver_number": None}, {"name_acronym": "XXX"}])
    assert roster == {}
