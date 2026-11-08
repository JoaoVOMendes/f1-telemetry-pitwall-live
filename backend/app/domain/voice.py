"""Motor de Síntese de Voz (TTS) do Engenheiro IA em PT-BR.

Gera áudio dublado com vozes neurais brasileiras e pós-processamento acústico
estilo rádio de equipe de F1 (bandpass 300Hz-3400Hz, saturação sutil e efeito de walkie-talkie).
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

# Voz masculina com timbre maduro e assertivo (estilo Gianpiero Lambiase / Peter Bonnington)
DEFAULT_VOICE = "pt-BR-AntonioNeural"


class EngineerVoice:
    """Gera e gerencia áudios em MP3 com filtros de rádio de equipe da F1.
    
    Inclui política de limpeza LRU/TTL para evitar crescimento de cache em disco.
    """

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        voice: str = DEFAULT_VOICE,
        max_files: int = 150,
        max_age_seconds: int = 7 * 86400,
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else Path("data/audio_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.voice = voice
        self.has_ffmpeg = shutil.which("ffmpeg") is not None
        self.max_files = max_files
        self.max_age_seconds = max_age_seconds
        self._cleanup_cache()

    def _cleanup_cache(self) -> None:
        """Remove arquivos de áudio antigos ou excedentes por política LRU."""
        try:
            files = list(self.cache_dir.glob("*.mp3"))
            if not files:
                return

            now = Path().stat().st_mtime if False else __import__("time").time()
            cutoff = now - self.max_age_seconds

            valid_files = []
            for f in files:
                try:
                    mtime = f.stat().st_mtime
                    if mtime < cutoff:
                        f.unlink(missing_ok=True)
                    else:
                        valid_files.append((mtime, f))
                except Exception:
                    continue

            # Se ainda exceder max_files, exclui os mais antigos (LRU)
            if len(valid_files) > self.max_files:
                valid_files.sort(key=lambda x: x[0])  # mais antigos primeiro
                to_remove = len(valid_files) - self.max_files
                for _, f in valid_files[:to_remove]:
                    f.unlink(missing_ok=True)
        except Exception as e:
            logger.warning("Erro na limpeza do cache de áudio de voz: %s", e)

    def _hash_text(self, text: str, radio_fx: bool) -> str:
        tag = "fx" if radio_fx else "raw"
        return hashlib.md5(f"{self.voice}:{tag}:{text}".encode("utf-8")).hexdigest()[:14]

    def _apply_f1_radio_filter(self, input_path: Path, output_path: Path) -> bool:
        """Aplica filtro passa-faixa (300Hz-3400Hz), leve distorção e compressão estilo rádio de F1."""
        if not self.has_ffmpeg:
            shutil.copyfile(input_path, output_path)
            return True

        # highpass/lowpass simula largura de banda de rádio VHF/UHF da F1
        # acrusher dá leve saturação de microfone de capacete/rádio
        audio_filter = "highpass=f=350,lowpass=f=3200,volume=1.4,acrusher=bits=12:mode=lin:aa=1"
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-af",
            audio_filter,
            "-b:a",
            "128k",
            str(output_path),
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, timeout=10)
            return res.returncode == 0
        except Exception as e:
            logger.warning("Falha ao aplicar efeito de rádio com ffmpeg: %s", e)
            shutil.copyfile(input_path, output_path)
            return True

    async def synthesize(
        self,
        text: str,
        rate: str = "+10%",
        pitch: str = "-2Hz",
        radio_fx: bool = True,
    ) -> Path | None:
        """Sintetiza o texto em MP3 com cache e efeito de rádio de equipe."""
        clean_text = text.strip()
        if not clean_text:
            return None

        h = self._hash_text(clean_text, radio_fx)
        dest_file = self.cache_dir / f"eng_{h}.mp3"
        if dest_file.exists() and dest_file.stat().st_size > 0:
            return dest_file

        temp_raw = self.cache_dir / f"raw_{h}.mp3"

        try:
            import edge_tts

            import tempfile
            import uuid

            temp_raw = self.cache_dir / f"raw_{h}_{uuid.uuid4().hex[:6]}.mp3"

            communicate = edge_tts.Communicate(clean_text, self.voice, rate=rate, pitch=pitch)
            await communicate.save(str(temp_raw))

            if radio_fx:
                loop = asyncio.get_running_loop()
                ok = await loop.run_in_executor(None, self._apply_f1_radio_filter, temp_raw, dest_file)
                if not ok:
                    dest_file = temp_raw
                elif temp_raw.exists():
                    try:
                        temp_raw.unlink(missing_ok=True)
                    except Exception:
                        pass
            else:
                try:
                    temp_raw.replace(dest_file)
                except Exception:
                    dest_file = temp_raw

            logger.info("Voz de rádio gerada: %s (%d bytes)", dest_file.name, dest_file.stat().st_size)
            return dest_file
        except Exception as e:
            logger.error("Falha ao sintetizar voz: %s", e)
            return None

    def synthesize_sync(self, text: str, radio_fx: bool = True) -> Path | None:
        """Versão síncrona para chamadas pontuais."""
        try:
            return asyncio.run(self.synthesize(text, radio_fx=radio_fx))
        except Exception as e:
            logger.error("Erro na síntese síncrona: %s", e)
            return None
