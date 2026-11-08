from pathlib import Path
from app.domain.session_catalog import classify_gp_status, get_season_calendar, list_local_fixtures


def test_list_local_fixtures():
    fixtures_dir = Path("E:/IdeaForge/projects/f1-telemetry-pitwall-live/data/fixtures")
    sessions = list_local_fixtures(fixtures_dir)
    assert len(sessions) >= 2
    circuits = [s.circuit for s in sessions]
    # México City (Tier A) e Interlagos (Tier B)
    assert any("Mexico" in c for c in circuits)
    assert any("Autódromo" in c or "Interlagos" in c or "José Carlos Pace" in c for c in circuits)
    assert any(s.tier == "A" for s in sessions)
    assert any(s.tier == "B" for s in sessions)


def test_classify_gp_status_and_season_calendar():
    assert classify_gp_status("2026-11-08", ref_date_str="2026-11-07") == "current"
    assert classify_gp_status("2026-11-01", ref_date_str="2026-11-07") == "finished"
    assert classify_gp_status("2026-11-21", ref_date_str="2026-11-07") == "upcoming"

    cal = get_season_calendar(year=2026, ref_date="2026-11-07")
    r20 = next(c for c in cal if c["round"] == 20)
    r21 = next(c for c in cal if c["round"] == 21)
    r22 = next(c for c in cal if c["round"] == 22)

    assert r20["status"] == "finished"
    assert r21["status"] == "current"
    assert r22["status"] == "upcoming"
