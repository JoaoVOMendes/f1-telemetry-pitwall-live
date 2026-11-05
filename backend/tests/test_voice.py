from pathlib import Path
import pytest
from app.domain.voice import EngineerVoice


def test_engineer_voice_hash():
    voice = EngineerVoice()
    h1 = voice._hash_text("Box box nesta volta", radio_fx=True)
    h2 = voice._hash_text("Box box nesta volta", radio_fx=True)
    h3 = voice._hash_text("Box box nesta volta", radio_fx=False)
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 14


@pytest.mark.anyio
async def test_engineer_voice_synthesis_empty():
    voice = EngineerVoice()
    res = await voice.synthesize("")
    assert res is None
