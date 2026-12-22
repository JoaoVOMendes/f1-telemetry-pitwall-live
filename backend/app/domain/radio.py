"""Processador de Rádio de Equipe (F1 Team Radio Pipeline).

Responsabilidades:
1. Filtragem e validação dos eventos de rádio (/team_radio).
2. Download e cache local de áudios (.mp3).
3. Transcrição com Faster-Whisper (CPU, int8, VAD filter) com biasing de vocabulário de F1.
4. Portões de qualidade para evitar alucinações (avg_logprob, no_speech_prob, duração mínima).
5. Tradução técnica e contextual para PT-BR.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .denoiser import F1AudioDenoiser

logger = logging.getLogger(__name__)

# Vocabulário inicial com termos técnicos para guiar o decodificador do Whisper
F1_PROMPT = "Formula 1 team radio communication between driver and race engineer. Box this lap, pit confirm, push, gap, delta, tyres, yellow flag, safety car."


@dataclass
class RadioTranscriptResult:
    text: str
    language: str
    avg_logprob: float
    no_speech_prob: float
    duration: float
    passed_quality: bool


class RadioTranscriber:
    """Encapsula o Faster-Whisper com parâmetros otimizados para rádio de corrida."""

    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        denoiser: F1AudioDenoiser | None = None,
        enable_denoiser: bool = True,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model: Any = None
        self._lock = threading.Lock()
        self.denoiser = denoiser if denoiser is not None else (F1AudioDenoiser() if enable_denoiser else None)
        self.enable_denoiser = enable_denoiser

    def _ensure_model(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from faster_whisper import WhisperModel
                        logger.info("Carregando modelo Whisper: %s (%s, %s)", self.model_size, self.device, self.compute_type)
                        self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
                    except Exception as e:
                        logger.error("Erro ao instanciar WhisperModel: %s", e)
                        raise
        return self._model

    def transcribe(
        self,
        audio_path_or_bytes: str | Path | bytes,
        initial_prompt: str = F1_PROMPT,
        min_duration: float = 0.8,
        min_avg_logprob: float = -1.0,
        max_no_speech_prob: float = 0.6,
        apply_denoise: bool = True,
    ) -> RadioTranscriptResult:
        """Transcreve o áudio aplicando portões rígidos de qualidade e supressão acústica de ruído."""
        target_audio = audio_path_or_bytes
        if apply_denoise and self.denoiser:
            try:
                import io
                _, clean_wav = self.denoiser.enhance(audio_path_or_bytes)
                if clean_wav:
                    target_audio = io.BytesIO(clean_wav)
            except Exception as e:
                logger.warning("Falha ao filtrar áudio no denoiser: %s. Utilizando áudio original.", e)

        model = self._ensure_model()
        segments, info = model.transcribe(
            target_audio,
            beam_size=1,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400),
            initial_prompt=initial_prompt,
        )

        texts = []
        logprobs = []
        no_speeches = []

        for seg in segments:
            txt = seg.text.strip()
            if txt:
                texts.append(txt)
            logprobs.append(seg.avg_logprob)
            no_speeches.append(seg.no_speech_prob)

        full_text = " ".join(texts).strip()
        avg_logprob = sum(logprobs) / len(logprobs) if logprobs else -99.0
        avg_no_speech = sum(no_speeches) / len(no_speeches) if no_speeches else 1.0
        duration = float(info.duration) if hasattr(info, "duration") else 0.0

        # Portões de qualidade (validado no experimento E-03)
        passed = True
        if not full_text:
            passed = False
        elif duration < min_duration:
            passed = False
        elif avg_logprob < min_avg_logprob:
            passed = False
        elif avg_no_speech > max_no_speech_prob:
            passed = False

        return RadioTranscriptResult(
            text=full_text,
            language=info.language if hasattr(info, "language") else "en",
            avg_logprob=avg_logprob,
            no_speech_prob=avg_no_speech,
            duration=duration,
            passed_quality=passed,
        )


class RadioTranslator:
    """Traduz mensagens técnicas de F1 para Português (PT-BR)."""

    DEFAULT_OLLAMA_MODEL = "llama3.2"
    DEFAULT_OLLAMA_TIMEOUT = 2.5

    # Termos técnicos que não devem ser traduzidos literalmente ou que têm jargão específico
    PATTERNS: list[tuple[str, str]] = [
        (r"\bbox\s+box\b", "box, box"),
        (r"\bcaixa\s+caixa\b", "box, box"),
        (r"\bcaixa\b", "box"),
        (r"\bpit\s+confirm\b", "confirmação de box"),
        (r"\bpush\s+now\b", "pise fundo agora"),
        (r"\bdelta\s+positive\b", "mantenha delta positivo"),
        (r"\brecharge\s+on\b", "recarga ativada"),
        (r"\byellow\s+flag\b", "bandeira amarela"),
        (r"\bsafety\s+car\b", "safety car"),
        (r"\bflat\s+out\b", "acelerador pleno"),
        (r"\bcopy\s+that\b", "entendido"),
        (r"\bcopy\b", "entendido"),
        (r"\bcópia\b", "entendido"),
        (r"\bcopia\b", "entendido"),
        (r"\bcheck\b", "conferido"),
        (r"\bi\s+have\s+contact\b", "tive contato"),
        (r"\bi've\s+had\s+contact\b", "tive contato"),
        (r"\bthat\s+magic\s+doesn't\s+work\b", "o brake magic não funcionou"),
        (r"\bhow's\s+the\s+balance\b", "como está o equilíbrio?"),
        (r"\bmy\s+steering\s+is\s+not\s+straight\b", "minha direção não está reta"),
        (r"\bno\s+concerns\s+on\s+battery\b", "sem preocupações com a bateria"),
        (r"\bwe\s+will\s+be\s+fully\s+charged\b", "estaremos com carga máxima"),
        (r"\bplan\s+([a-e])\b", r"plano \1"),
        (r"\btyres\b", "pneus"),
        (r"\btires\b", "pneus"),
    ]

    def __init__(
        self,
        llm_func: Callable[[str], str] | None = None,
        ollama_url: str | None = None,
        llm_model: str | None = None,
        ollama_timeout: float = DEFAULT_OLLAMA_TIMEOUT,
    ) -> None:
        self.llm_func = llm_func
        self.ollama_url = ollama_url
        self.llm_model = llm_model
        self.ollama_timeout = max(0.1, float(ollama_timeout))

    def _build_prompt(self, english_text: str) -> str:
        return (
            "Você é o engenheiro de corrida de F1. Traduza o seguinte rádio de equipe "
            "do inglês para o português brasileiro de forma técnica, direta e natural, "
            f"mantendo termos como box, delta, pneus, DRS:\n\n\"{english_text}\""
        )

    def _apply_patterns(self, text: str) -> str:
        import re
        out = text
        for pat, rep in self.PATTERNS:
            out = re.sub(pat, rep, out, flags=re.IGNORECASE)
        return out

    def _fallback_rules(self, english_text: str) -> str | None:
        t = self._apply_patterns(english_text)
        # Se o texto permaneceu idêntico ao inglês e não temos tradução válida, retorna None para não exibir tag falsa
        if t.strip().lower() == english_text.strip().lower():
            return None
        return t

    def _resolve_ollama_config(self) -> tuple[str | None, str]:
        raw_url = self.ollama_url if self.ollama_url is not None else os.getenv("F1_RADIO_OLLAMA_URL", "")
        url = raw_url.strip() or None
        raw_model = self.llm_model if self.llm_model is not None else os.getenv("F1_RADIO_LLM_MODEL", "")
        model = raw_model.strip() or self.DEFAULT_OLLAMA_MODEL
        return url, model

    def _translate_ollama(self, english_text: str, url: str, model: str) -> str | None:
        import httpx

        base = url.rstrip("/")
        is_chat = base.endswith("/api/chat")
        endpoint = base if (is_chat or base.endswith("/api/generate")) else f"{base}/api/generate"
        prompt = self._build_prompt(english_text)
        payload: dict[str, Any] = (
            {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False}
            if is_chat
            else {"model": model, "prompt": prompt, "stream": False}
        )
        with httpx.Client(timeout=self.ollama_timeout) as client:
            r = client.post(endpoint, json=payload)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict):
                    raw = (data.get("message") or {}).get("content") if is_chat else data.get("response")
                    if raw is None and not is_chat:
                        raw = (data.get("message") or {}).get("content")
                    if isinstance(raw, str):
                        cleaned = raw.strip().strip('"')
                        if cleaned:
                            return cleaned
        return None

    def translate(self, english_text: str) -> str | None:
        """Traduz mensagem técnica usando LLM/Ollama se disponível, serviço rápido online ou regras heurísticas."""
        if not english_text or not english_text.strip():
            return ""

        if self.llm_func:
            try:
                return self.llm_func(self._build_prompt(english_text)).strip().strip('"')
            except Exception as e:
                logger.warning("Falha na tradução LLM, fallback para tradutor: %s", e)

        ollama_url, llm_model = self._resolve_ollama_config()
        if ollama_url:
            try:
                translated = self._translate_ollama(english_text, ollama_url, llm_model)
                if translated:
                    return translated
            except Exception as e:
                logger.warning("Falha na tradução Ollama (%s), fallback offline: %s", llm_model, e)
            return self._fallback_rules(english_text)

        # 1. Tradução online direta via Google Translate API
        try:
            import httpx
            url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=pt&dt=t&q={httpx.URL('', params={'q': english_text}).params['q']}"
            with httpx.Client(timeout=4.0) as client:
                r = client.get(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                if r.status_code == 200:
                    res = r.json()
                    if isinstance(res, list) and len(res) > 0 and isinstance(res[0], list):
                        translated = "".join(part[0] for part in res[0] if isinstance(part, list) and len(part) > 0 and part[0])
                        if translated:
                            return self._apply_patterns(translated).strip()
        except Exception as e:
            logger.debug("Falha na tradução gtx: %s", e)

        # 2. Fallback baseado em regras e jargões caso esteja offline
        return self._fallback_rules(english_text)


class RadioManager:
    """Gerencia fila, cache persistente em disco (SQLite) e processamento assíncrono dos rádios de equipe.
    
    Possui política de retenção automática (LRU/TTL) para garantir que o cache em disco
    nunca cresça indefinidamente e pese na máquina do usuário.
    """

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        transcriber: RadioTranscriber | None = None,
        translator: RadioTranslator | None = None,
        downloader: Callable[[str], bytes | None] | None = None,
        max_entries: int = 500,
        ttl_seconds: int = 7 * 86400,  # 7 dias por padrão
    ) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir else Path("data/radio_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.cache_dir / "transcripts.sqlite"
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._init_db()

        self.transcriber = transcriber or RadioTranscriber()
        self.translator = translator or RadioTranslator()
        self.downloader = downloader
        # Cache em memória rápido: url -> RadioItem
        self._items: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []

    def _init_db(self) -> None:
        """Inicializa a tabela SQLite e índice para busca e expiração ultrarrápidas."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS radio_transcripts (
                        url TEXT PRIMARY KEY,
                        driver_number INTEGER,
                        text TEXT,
                        translation TEXT,
                        state TEXT,
                        created_at REAL,
                        last_accessed REAL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_last_accessed ON radio_transcripts(last_accessed)")
                conn.commit()
            self._cleanup_db()
        except Exception as e:
            logger.warning("Falha ao inicializar banco de cache de rádio SQLite: %s", e)

    def _cleanup_db(self) -> None:
        """Limpa registros expirados por TTL ou que excedam o limite máximo de entradas (LRU)."""
        try:
            now = time.time()
            cutoff = now - self.ttl_seconds
            with sqlite3.connect(self.db_path) as conn:
                # 1. Remove registros mais velhos que o TTL
                conn.execute("DELETE FROM radio_transcripts WHERE last_accessed < ?", (cutoff,))
                # 2. Se ainda exceder max_entries, remove os menos recentemente acessados (LRU)
                conn.execute(
                    """
                    DELETE FROM radio_transcripts
                    WHERE url NOT IN (
                        SELECT url FROM radio_transcripts
                        ORDER BY last_accessed DESC
                        LIMIT ?
                    )
                    """,
                    (self.max_entries,),
                )
                conn.commit()
        except Exception as e:
            logger.warning("Erro na limpeza de cache de rádio: %s", e)

    def _get_from_disk(self, url: str) -> dict[str, Any] | None:
        """Busca transcrição no SQLite persistente."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT driver_number, text, translation, state FROM radio_transcripts WHERE url = ?",
                    (url,),
                )
                row = cur.fetchone()
                if row:
                    # Atualiza o timestamp de acesso (LRU)
                    conn.execute("UPDATE radio_transcripts SET last_accessed = ? WHERE url = ?", (time.time(), url))
                    conn.commit()
                    return {
                        "n": row[0],
                        "url": url,
                        "text": row[1],
                        "translation": row[2],
                        "state": row[3],
                    }
        except Exception as e:
            logger.warning("Erro ao ler cache SQLite de rádio: %s", e)
        return None

    def _save_to_disk(self, item: dict[str, Any]) -> None:
        """Salva ou atualiza item no cache SQLite."""
        try:
            now = time.time()
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO radio_transcripts (url, driver_number, text, translation, state, created_at, last_accessed)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(url) DO UPDATE SET
                        text = excluded.text,
                        translation = excluded.translation,
                        state = excluded.state,
                        last_accessed = excluded.last_accessed
                    """,
                    (
                        item["url"],
                        item["n"],
                        item.get("text"),
                        item.get("translation"),
                        item.get("state", "ready"),
                        now,
                        now,
                    ),
                )
                conn.commit()
            self._cleanup_db()
        except Exception as e:
            logger.warning("Erro ao salvar cache de rádio em disco: %s", e)

    def _default_download(self, url: str) -> bytes | None:
        try:
            import httpx
            with httpx.Client(timeout=8.0) as client:
                r = client.get(url)
                if r.status_code == 200:
                    return r.content
        except Exception as e:
            logger.warning("Falha ao baixar áudio de %s: %s", url, e)
        return None

    def get_or_create(self, driver_number: int, url: str) -> dict[str, Any]:
        if url in self._items:
            return self._items[url]

        # Verifica se já temos em disco no SQLite
        cached = self._get_from_disk(url)
        if cached:
            self._items[url] = cached
            self.history.insert(0, cached)
            if len(self.history) > 30:
                self.history.pop()
            return cached

        item = {
            "n": driver_number,
            "url": url,
            "text": None,
            "translation": None,
            "state": "transcribing",
        }
        self._items[url] = item
        self.history.insert(0, item)
        if len(self.history) > 30:
            self.history.pop()
        return item

    def process_radio(self, driver_number: int, url: str) -> dict[str, Any]:
        """Processa a transcrição e tradução de um clipe de áudio (usando cache persistente)."""
        item = self.get_or_create(driver_number, url)
        if item["state"] in ("ready", "rejected") and item.get("text"):
            return item

        dl = self.downloader or self._default_download
        audio_bytes = dl(url)

        if not audio_bytes:
            item["state"] = "rejected"
            self._save_to_disk(item)
            return item

        try:
            import io
            res = self.transcriber.transcribe(io.BytesIO(audio_bytes), min_avg_logprob=-1.3)
            if not res.passed_quality:
                item["state"] = "rejected"
                self._save_to_disk(item)
                return item

            item["text"] = res.text
            item["state"] = "translating"

            if self.translator:
                item["translation"] = self.translator.translate(res.text)

            item["state"] = "ready"
            self._save_to_disk(item)
        except Exception as e:
            logger.error("Falha ao processar rádio %s: %s", url, e)
            item["state"] = "rejected"
            self._save_to_disk(item)

        return item

    def list_history(self, limit: int = 50, driver_number: int | None = None) -> list[dict[str, Any]]:
        """Retorna histórico recente de rádios (memória + SQLite), mais recentes primeiro."""
        if limit <= 0:
            return []
        results: list[dict[str, Any]] = []
        seen_urls: set[str] = set()
        for item in self.history:
            if driver_number is not None and item.get("n") != driver_number:
                continue
            if url := item.get("url"):
                seen_urls.add(url)
            results.append(dict(item))
            if len(results) >= limit:
                return results
        try:
            with sqlite3.connect(self.db_path) as conn:
                where = "WHERE driver_number = ? " if driver_number is not None else ""
                params: tuple[Any, ...] = (driver_number, limit + len(seen_urls)) if driver_number is not None else (limit + len(seen_urls),)
                rows = conn.execute(
                    f"SELECT url, driver_number, text, translation, state FROM radio_transcripts {where}ORDER BY last_accessed DESC LIMIT ?",
                    params,
                ).fetchall()
                for url, drv, text, translation, state in rows:
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)
                    results.append({"n": drv, "url": url, "text": text, "translation": translation, "state": state})
                    if len(results) >= limit:
                        break
        except Exception as e:
            logger.warning("Erro ao listar histórico SQLite de rádio: %s", e)
        return results
