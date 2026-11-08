"""Testes para o módulo F1AudioDenoiser (Supressão acústica Full-Band 48kHz)."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from app.domain.denoiser import F1AudioDenoiser, TARGET_SAMPLE_RATE
from app.domain.radio import RadioTranscriber


def _create_synthetic_f1_radio(duration_s: float = 1.0, sr: int = TARGET_SAMPLE_RATE) -> tuple[np.ndarray, bytes]:
    """Gera áudio sintético simulando piloto falando com ruído de motor V6 ao fundo."""
    t = np.linspace(0, duration_s, int(sr * duration_s), endpoint=False, dtype=np.float32)
    # 1. Fala simulada (formantes a 800 Hz e 1500 Hz)
    speech = 0.4 * np.sin(2 * np.pi * 800 * t) + 0.3 * np.sin(2 * np.pi * 1500 * t)
    # 2. Ronco do motor V6 a 12.000 RPM (ordens fundamentais em 100 Hz e 200 Hz com alta energia)
    v6_rumble = 0.8 * np.sin(2 * np.pi * 100 * t) + 0.6 * np.sin(2 * np.pi * 200 * t)
    # 3. Silvo do turbo e estática de rádio (>9 kHz)
    turbo_hiss = 0.3 * np.sin(2 * np.pi * 9500 * t) + 0.05 * np.random.randn(len(t))
    # Sinal misturado
    noisy = (speech + v6_rumble + turbo_hiss).astype(np.float32)
    # Normaliza
    noisy = noisy / np.max(np.abs(noisy))

    denoiser = F1AudioDenoiser(sample_rate=sr)
    wav_bytes = denoiser.to_wav_bytes(noisy)
    return noisy, wav_bytes


def test_denoiser_initialization():
    denoiser = F1AudioDenoiser()
    assert denoiser.sample_rate == 48000
    assert denoiser.v6_highpass_hz == 260.0
    assert denoiser.high_cutoff_hz == 7500.0


def test_denoiser_enhances_synthetic_audio():
    noisy, wav_bytes = _create_synthetic_f1_radio(duration_s=1.0)
    denoiser = F1AudioDenoiser()

    cleaned_arr, cleaned_wav = denoiser.enhance(wav_bytes)

    assert len(cleaned_arr) == len(noisy)
    assert len(cleaned_wav) > 1000
    assert cleaned_wav.startswith(b"RIFF")  # Header WAV válido

    # Verifica atenuação de frequências graves (100 Hz do motor V6)
    # Na transformada de Fourier, a energia abaixo de 200 Hz deve cair drasticamente
    fft_noisy = np.abs(np.fft.rfft(noisy))
    fft_cleaned = np.abs(np.fft.rfft(cleaned_arr))
    freqs = np.fft.rfftfreq(len(noisy), d=1.0 / TARGET_SAMPLE_RATE)

    low_band = (freqs >= 50) & (freqs <= 180)
    speech_band = (freqs >= 700) & (freqs <= 900)

    ratio_noisy = float(np.mean(fft_noisy[low_band]) / np.mean(fft_noisy[speech_band]))
    ratio_clean = float(np.mean(fft_cleaned[low_band]) / np.mean(fft_cleaned[speech_band]))

    # O ratio de ruído de motor V6 em relação à fala cai substancialmente
    assert ratio_clean < ratio_noisy * 0.40

    # A banda de fala (800 Hz) deve ser mantida com energia significativa
    assert np.max(fft_cleaned[speech_band]) > 0.05


def test_denoiser_handles_empty_and_short_audio():
    denoiser = F1AudioDenoiser()
    arr, b = denoiser.enhance(np.zeros(0, dtype=np.float32))
    assert len(arr) == 0
    assert b == b""

    # Áudio muito curto (< 100 samples)
    short = np.array([0.1, -0.2, 0.3], dtype=np.float32)
    cleaned, wav = denoiser.enhance(short)
    assert len(cleaned) == 3
    assert len(wav) > 0


def test_radio_transcriber_with_denoiser():
    mock_model = MagicMock()
    mock_info = MagicMock()
    mock_info.duration = 2.5
    mock_info.language = "en"
    mock_seg = MagicMock()
    mock_seg.text = "box box this lap"
    mock_seg.avg_logprob = -0.3
    mock_seg.no_speech_prob = 0.02

    mock_model.transcribe.return_value = ([mock_seg], mock_info)

    denoiser = F1AudioDenoiser()
    transcriber = RadioTranscriber(denoiser=denoiser, enable_denoiser=True)
    transcriber._model = mock_model

    _, wav_bytes = _create_synthetic_f1_radio(duration_s=1.0)
    result = transcriber.transcribe(wav_bytes, apply_denoise=True)

    assert result.passed_quality is True
    assert result.text == "box box this lap"
    # Garante que o mock recebeu um stream tratado
    assert mock_model.transcribe.called
    call_arg = mock_model.transcribe.call_args[0][0]
    assert isinstance(call_arg, io.BytesIO)
