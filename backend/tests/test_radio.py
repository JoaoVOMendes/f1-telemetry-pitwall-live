from unittest.mock import MagicMock
import pytest
from app.domain.radio import RadioTranscriber, RadioTranscriptResult, RadioTranslator


def test_radio_transcript_result_structure():
    res = RadioTranscriptResult(
        text="Box box, pit confirm",
        language="en",
        avg_logprob=-0.3,
        no_speech_prob=0.05,
        duration=2.5,
        passed_quality=True,
    )
    assert res.passed_quality is True
    assert res.text == "Box box, pit confirm"


def test_transcriber_quality_gate_rejection():
    transcriber = RadioTranscriber()
    # Mock do modelo faster-whisper
    mock_model = MagicMock()
    transcriber._model = mock_model

    # Caso 1: Áudio com probabilidade de ruído alta ou silêncio
    mock_seg = MagicMock()
    mock_seg.text = "Some murmur"
    mock_seg.avg_logprob = -1.5  # abaixo do threshold de -1.0
    mock_seg.no_speech_prob = 0.8
    mock_info = MagicMock()
    mock_info.duration = 2.0
    mock_info.language = "en"

    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    res = transcriber.transcribe("fake_path.mp3")
    assert res.passed_quality is False
    assert res.avg_logprob == -1.5


def test_transcriber_quality_gate_approval():
    transcriber = RadioTranscriber()
    mock_model = MagicMock()
    transcriber._model = mock_model

    mock_seg = MagicMock()
    mock_seg.text = "Box box box Charles, pit confirm"
    mock_seg.avg_logprob = -0.32
    mock_seg.no_speech_prob = 0.02
    mock_info = MagicMock()
    mock_info.duration = 3.1
    mock_info.language = "en"

    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    res = transcriber.transcribe("fake_path.mp3")
    assert res.passed_quality is True
    assert "Box box box" in res.text


def test_radio_translator_fallback():
    translator = RadioTranslator()
    assert translator.translate("") == ""
    # Sem LLM func, retorna o texto ou mapeamento técnico/jargão
    res = translator.translate("Box box now")
    assert "box, box" in res.lower() or "[TRAD]" in res or res == "Box box now"


def test_radio_translator_with_llm():
    mock_llm = MagicMock(return_value="Box nesta volta, confirme.")
    translator = RadioTranslator(llm_func=mock_llm)
    res = translator.translate("Box this lap, confirm.")
    assert res == "Box nesta volta, confirme."
    assert mock_llm.called


def test_radio_manager():
    from app.domain.radio import RadioManager, RadioTranscriptResult

    mock_transcriber = MagicMock()
    mock_transcriber.transcribe.return_value = RadioTranscriptResult(
        text="Box box, pit confirm",
        language="en",
        avg_logprob=-0.2,
        no_speech_prob=0.01,
        duration=2.0,
        passed_quality=True,
    )
    mock_downloader = MagicMock(return_value=b"fake_mp3_data")
    mock_translator = MagicMock()
    mock_translator.translate.return_value = "Box box, confirme pit stop."

    manager = RadioManager(
        transcriber=mock_transcriber,
        translator=mock_translator,
        downloader=mock_downloader,
    )

    item = manager.process_radio(16, "https://example.com/audio.mp3")
    assert item["state"] == "ready"
    assert item["text"] == "Box box, pit confirm"
    assert item["translation"] == "Box box, confirme pit stop."
    assert item["n"] == 16


def test_radio_manager_persistent_sqlite_cache(tmp_path):
    from app.domain.radio import RadioManager, RadioTranscriptResult

    mock_transcriber = MagicMock()
    mock_transcriber.transcribe.return_value = RadioTranscriptResult(
        text="Plan B, push now",
        language="en",
        avg_logprob=-0.1,
        no_speech_prob=0.01,
        duration=1.8,
        passed_quality=True,
    )
    mock_downloader = MagicMock(return_value=b"fake_mp3_data")
    mock_translator = MagicMock()
    mock_translator.translate.return_value = "Plano B, pise fundo agora."

    # Instância 1: processa e salva no sqlite
    manager1 = RadioManager(
        cache_dir=tmp_path,
        transcriber=mock_transcriber,
        translator=mock_translator,
        downloader=mock_downloader,
        max_entries=2,
    )

    item1 = manager1.process_radio(44, "https://example.com/ham44.mp3")
    assert item1["state"] == "ready"
    assert item1["text"] == "Plan B, push now"
    assert mock_transcriber.transcribe.call_count == 1
    assert mock_downloader.call_count == 1

    # Instância 2 no mesmo cache_dir: deve recuperar do SQLite direto sem baixar nem transcrever
    mock_transcriber2 = MagicMock()
    mock_downloader2 = MagicMock()
    manager2 = RadioManager(
        cache_dir=tmp_path,
        transcriber=mock_transcriber2,
        downloader=mock_downloader2,
        max_entries=2,
    )

    cached_item = manager2.process_radio(44, "https://example.com/ham44.mp3")
    assert cached_item["state"] == "ready"
    assert cached_item["text"] == "Plan B, push now"
    assert cached_item["translation"] == "Plano B, pise fundo agora."
    assert mock_transcriber2.transcribe.call_count == 0
    assert mock_downloader2.call_count == 0

    # Testa LRU eviction
    manager2.process_radio(1, "https://example.com/ver1.mp3")
    manager2.process_radio(16, "https://example.com/lec16.mp3")

    # max_entries é 2, ham44 deve ter sido evictado (LRU)
    import sqlite3
    with sqlite3.connect(tmp_path / "transcripts.sqlite") as conn:
        rows = conn.execute("SELECT url FROM radio_transcripts").fetchall()
        urls = [r[0] for r in rows]
        assert len(urls) <= 2
        assert "https://example.com/ham44.mp3" not in urls
