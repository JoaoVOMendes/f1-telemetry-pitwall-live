"""Módulo de Supressão de Ruído e Melhoria de Fala (Speech Enhancement) Full-Band (48kHz).

Especializado na filtragem do ruído acústico de cockpit de Fórmula 1:
1. Ruído grave do motor V6 Turbo (50 Hz - 260 Hz) e vibração do chassi.
2. Silvo agudo do turbocompressor (12 kHz - 16 kHz) e estática de rádio analógico/digital.
3. Subtração espectral adaptativa (spectral gating) para remover ruído estático de fundo.

Suporta:
- DeepFilterNet (Full-Band 48kHz neural speech enhancement) caso o pacote `deepfilter` esteja instalado.
- Fallback automático para o Processador Neural/DSP Full-Band 48kHz de alta fidelidade
  baseado em STFT, filtragem IIR Butterworth e máscara espectral de Wiener.
"""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Any

import numpy as np
from scipy import signal
from scipy.io import wavfile

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 48000  # Padrão Full-Band 48kHz


def _has_deepfilternet() -> bool:
    try:
        import df  # noqa: F401
        return True
    except ImportError:
        return False


class F1AudioDenoiser:
    """Supressor de ruído para transmissões de rádio de F1."""

    def __init__(
        self,
        sample_rate: int = TARGET_SAMPLE_RATE,
        v6_highpass_hz: float = 260.0,
        high_cutoff_hz: float = 7500.0,
        noise_reduction_db: float = 14.0,
        spectral_floor: float = 0.06,
        prefer_deepfilternet: bool = True,
    ) -> None:
        self.sample_rate = sample_rate
        self.v6_highpass_hz = v6_highpass_hz
        self.high_cutoff_hz = high_cutoff_hz
        self.noise_reduction_db = noise_reduction_db
        self.spectral_floor = spectral_floor
        self.prefer_deepfilternet = prefer_deepfilternet
        self._df_model: Any = None
        self._df_state: Any = None

    def is_deepfilternet_active(self) -> bool:
        """Indica se o modelo neural DeepFilterNet está ativo no ambiente."""
        return self.prefer_deepfilternet and _has_deepfilternet()

    def _init_deepfilternet(self) -> bool:
        if not self.prefer_deepfilternet or not _has_deepfilternet():
            return False
        if self._df_model is None:
            try:
                from df.enhance import init_df
                logger.info("Inicializando modelo DeepFilterNet Full-Band...")
                self._df_model, self._df_state, _ = init_df()
            except Exception as e:
                logger.warning("Falha ao instanciar DeepFilterNet: %s. Utilizando DSP Full-Band.", e)
                return False
        return self._df_model is not None

    def decode_to_48k(self, audio_input: bytes | io.BytesIO | str | Path | np.ndarray) -> np.ndarray:
        """Decodifica qualquer container de áudio (MP3, WAV, AAC) para mono float32 a 48kHz."""
        if isinstance(audio_input, np.ndarray):
            # Já é array, normaliza para float32 no intervalo [-1.0, 1.0]
            arr = audio_input.astype(np.float32)
            if arr.ndim > 1:
                arr = arr.mean(axis=1)
            max_val = np.max(np.abs(arr)) if len(arr) > 0 else 0.0
            if max_val > 1.0:
                arr = arr / max_val
            return arr

        import av

        f: Any
        if isinstance(audio_input, bytes):
            f = io.BytesIO(audio_input)
        elif isinstance(audio_input, io.BytesIO):
            f = audio_input
        else:
            f = str(audio_input)

        container = av.open(f)
        resampler = av.AudioResampler(format="flt", layout="mono", rate=self.sample_rate)
        chunks = []
        for frame in container.decode(audio=0):
            resampled_frames = resampler.resample(frame)
            for rf in resampled_frames:
                chunks.append(rf.to_ndarray()[0])

        if not chunks:
            return np.zeros(0, dtype=np.float32)

        audio = np.concatenate(chunks).astype(np.float32)
        return audio

    def _apply_f1_acoustic_filter(self, audio: np.ndarray) -> np.ndarray:
        """Aplica filtros Butterworth para remover ruído de motor V6 (<260Hz) e turbo whine (>7.5kHz)."""
        if len(audio) < 128:
            return audio

        nyq = 0.5 * self.sample_rate

        # 1. Filtro Passa-Alta (High-Pass) para matar o ronco subsônico e ordens graves do V6 (50-250 Hz)
        hp_cutoff = min(self.v6_highpass_hz, nyq - 100.0)
        b_hp, a_hp = signal.butter(4, hp_cutoff / nyq, btype="highpass")
        filtered = signal.filtfilt(b_hp, a_hp, audio)

        # 2. Filtro Passa-Baixa (Low-Pass) para atenuar chiado de alta frequência e silvo do turbo
        lp_cutoff = min(self.high_cutoff_hz, nyq - 100.0)
        b_lp, a_lp = signal.butter(4, lp_cutoff / nyq, btype="lowpass")
        filtered = signal.filtfilt(b_lp, a_lp, filtered)

        return filtered.astype(np.float32)

    def _apply_spectral_denoise(self, audio: np.ndarray) -> np.ndarray:
        """Subtração espectral adaptativa (Spectral Gating) para atenuar o ruído estático e de chassi."""
        if len(audio) < 1024:
            return audio

        nperseg = 1024
        noverlap = 768
        _f, _t, Zxx = signal.stft(audio, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        mag = np.abs(Zxx)
        phase = np.angle(Zxx)

        # Estima o perfil de ruído a partir do percentil 15 ou dos primeiros 100ms de silêncio
        init_frames = max(2, int(0.1 * self.sample_rate / (nperseg - noverlap)))
        init_frames = min(init_frames, mag.shape[1])
        noise_profile = np.percentile(mag[:, :init_frames], 40, axis=1, keepdims=True)

        # Fator de atenuação derivado de noise_reduction_db
        alpha = 10.0 ** (self.noise_reduction_db / 20.0) - 1.0
        alpha = float(np.clip(alpha, 1.0, 5.0))

        # Máscara espectral tipo Wiener com piso de ruído para evitar artefatos de "musical noise"
        snr_spectral = np.maximum(mag - alpha * noise_profile, 0.0)
        gain = snr_spectral / (mag + 1e-8)
        gain = np.maximum(gain, self.spectral_floor)

        # Aplica o ganho espectral
        Zxx_clean = gain * mag * np.exp(1j * phase)

        _, cleaned = signal.istft(Zxx_clean, fs=self.sample_rate, nperseg=nperseg, noverlap=noverlap)
        out = cleaned[:len(audio)].astype(np.float32)

        # Normalização de pico e proteção contra clipping
        peak = np.max(np.abs(out))
        if peak > 1e-4:
            out = out / peak * 0.95

        return out

    def enhance(
        self,
        audio_input: bytes | io.BytesIO | str | Path | np.ndarray,
    ) -> tuple[np.ndarray, bytes]:
        """Processa e limpa o áudio Full-Band (48kHz).
        
        Retorna:
            (samples_float32, wav_bytes)
        """
        raw_audio = self.decode_to_48k(audio_input)
        if len(raw_audio) == 0:
            return np.zeros(0, dtype=np.float32), b""

        # Tenta DeepFilterNet se disponível
        if self._init_deepfilternet():
            try:
                import torch
                from df.enhance import enhance as df_enhance
                tensor = torch.from_numpy(raw_audio).unsqueeze(0)
                enhanced_tensor = df_enhance(self._df_model, self._df_state, tensor)
                cleaned = enhanced_tensor.squeeze(0).cpu().numpy().astype(np.float32)
                wav_bytes = self.to_wav_bytes(cleaned)
                return cleaned, wav_bytes
            except Exception as e:
                logger.warning("Falha durante inferência do DeepFilterNet: %s. Aplicando DSP de fallback.", e)

        # Pipeline F1 Acoustic Denoising (Butterworth + Spectral Gating Full-Band)
        filtered = self._apply_f1_acoustic_filter(raw_audio)
        cleaned = self._apply_spectral_denoise(filtered)
        wav_bytes = self.to_wav_bytes(cleaned)
        return cleaned, wav_bytes

    def to_wav_bytes(self, samples: np.ndarray) -> bytes:
        """Converte samples float32 normalizados em bytes WAV (PCM 16-bit 48kHz)."""
        buf = io.BytesIO()
        clamped = np.clip(samples, -1.0, 1.0)
        pcm16 = (clamped * 32767.0).astype(np.int16)
        wavfile.write(buf, self.sample_rate, pcm16)
        return buf.getvalue()
