import pytest
from app.contracts import Driver
from app.domain.roster import build_roster
from app.domain.strategy import PitStopDelta, StrategyEngine
from app.domain.tower import Tower
from app.sources.base import RawEvent


@pytest.fixture
def mock_tower():
    drivers = [
        {"driver_number": 1, "name_acronym": "VER", "broadcast_name": "M Verstappen", "team_name": "Red Bull", "team_colour": "3671C6"},
        {"driver_number": 4, "name_acronym": "NOR", "broadcast_name": "L Norris", "team_name": "McLaren", "team_colour": "FF8000"},
        {"driver_number": 16, "name_acronym": "LEC", "broadcast_name": "C Leclerc", "team_name": "Ferrari", "team_colour": "E80020"},
        {"driver_number": 44, "name_acronym": "HAM", "broadcast_name": "L Hamilton", "team_name": "Mercedes", "team_colour": "27F4D2"},
    ]
    roster = build_roster(drivers)
    tower = Tower(roster)

    # Classificação inicial
    tower.feed(RawEvent(t=10.0, kind="position", payload={"driver_number": 1, "position": 1}))
    tower.feed(RawEvent(t=10.0, kind="position", payload={"driver_number": 4, "position": 2}))
    tower.feed(RawEvent(t=10.0, kind="position", payload={"driver_number": 16, "position": 3}))
    tower.feed(RawEvent(t=10.0, kind="position", payload={"driver_number": 44, "position": 4}))

    # Gaps: VER líder, NOR +1.8s, LEC +15.0s, HAM +35.0s
    tower.feed(RawEvent(t=10.0, kind="intervals", payload={"driver_number": 1, "gap_to_leader": 0.0, "interval": 0.0}))
    tower.feed(RawEvent(t=10.0, kind="intervals", payload={"driver_number": 4, "gap_to_leader": 1.8, "interval": 1.8}))
    tower.feed(RawEvent(t=10.0, kind="intervals", payload={"driver_number": 16, "gap_to_leader": 15.0, "interval": 13.2}))
    tower.feed(RawEvent(t=10.0, kind="intervals", payload={"driver_number": 44, "gap_to_leader": 35.0, "interval": 20.0}))

    # Stints
    tower.feed(RawEvent(t=10.0, kind="stint", payload={"driver_number": 1, "lap_start": 1, "compound": "M"}))
    tower.feed(RawEvent(t=10.0, kind="stint", payload={"driver_number": 4, "lap_start": 1, "compound": "M"}))
    tower.feed(RawEvent(t=10.0, kind="stint", payload={"driver_number": 16, "lap_start": 1, "compound": "S"}))
    tower.feed(RawEvent(t=10.0, kind="stint", payload={"driver_number": 44, "lap_start": 1, "compound": "H"}))

    return tower


def test_pit_stop_delta_calculation():
    delta = PitStopDelta("mexico_city", pit_lane_loss_s=19.5, stationary_loss_s=2.5)
    assert delta.total_loss_s == 22.0
    # Sob SC, a perda é reduzida
    sc_loss = delta.total_under_condition("SC")
    assert sc_loss < 22.0
    assert round(sc_loss, 1) == 13.2


def test_undercut_detection(mock_tower):
    engine = StrategyEngine(circuit="mexico_city", pit_loss_override=22.0)
    # Norris (P2) está a 1.8s de Verstappen (P1) -> janela de undercut viável
    pred = engine.analyze_driver(4, mock_tower)
    assert pred is not None
    assert pred.undercut_viable is True
    assert pred.undercut_target == "VER"
    assert "undercut ativa" in pred.insight.lower()


def test_predicted_rejoin_position(mock_tower):
    engine = StrategyEngine(circuit="mexico_city", pit_loss_override=22.0)
    # Verstappen tem 0.0s de gap. Parando com 22.0s de perda:
    # gaps: VER (0.0 + 22.0 = 22.0s).
    # outros: NOR (1.8s), LEC (15.0s), HAM (35.0s).
    # VER voltará atrás de NOR e LEC, mas à frente de HAM -> P3.
    pred = engine.analyze_driver(1, mock_tower)
    assert pred is not None
    assert pred.current_pos == 1
    assert pred.predicted_return_pos == 3
    assert pred.rejoin_behind_code == "LEC"
    assert pred.rejoin_ahead_code == "HAM"


def test_grid_predictions(mock_tower):
    engine = StrategyEngine(circuit="mexico_city")
    preds = engine.grid_predictions(mock_tower)
    assert len(preds) == 4
    codes = [p.code for p in preds]
    assert "VER" in codes
    assert "NOR" in codes
