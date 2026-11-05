from pathlib import Path
from app.domain.session_catalog import list_local_fixtures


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
