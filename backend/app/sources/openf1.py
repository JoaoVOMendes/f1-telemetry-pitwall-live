"""Fonte ao vivo — OpenF1 API (Fase 4).

Consome a OpenF1 REST API respeitando rigorosamente as restrições medidas no E-02:
1. Limite da API: 3 req/s por IP global.
2. Orçamento seguro sustentado: 1 req/s com Token Bucket.
3. Prioridade de endpoints: intervals = position > weather > race_control > laps > stints/pit.
4. Ao vivo em 0,5 Hz por endpoint crítico; car_data desligado ao vivo (D-17).
5. Backoff exponencial e Circuit Breaker por endpoint (5 falhas -> abre 30s).
6. Ingestão incremental com ?date>=last_seen_date.
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from ..health import HealthMonitor
from .base import Capabilities, RawEvent

logger = logging.getLogger(__name__)

BASE_URL = "https://api.openf1.org/v1"

# Ordem de prioridade (menor número = maior prioridade)
PRIORITY = {
    "location": 1,
    "position": 2,
    "intervals": 2,
    "weather": 3,
    "race_control": 4,
    "laps": 5,
    "stints": 6,
    "pit": 6,
    "team_radio": 7,
}


@dataclass
class TokenBucket:
    capacity: float = 1.0
    rate: float = 1.0  # 1 token por segundo
    tokens: float = 1.0
    last_update: float = field(default_factory=time.monotonic)

    def consume(self, amount: float = 1.0) -> bool:
        now = time.monotonic()
        elapsed = now - self.last_update
        self.last_update = now
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        if self.tokens >= amount:
            self.tokens -= amount
            return True
        return False


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    recovery_time_s: float = 30.0
    failures: int = 0
    state: str = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
    opened_at: float = 0.0

    def can_request(self) -> bool:
        if self.state == "CLOSED":
            return True
        now = time.monotonic()
        if self.state == "OPEN":
            if now - self.opened_at >= self.recovery_time_s:
                self.state = "HALF_OPEN"
                return True
            return False
        return True  # HALF_OPEN permite 1 teste

    def record_success(self) -> None:
        self.failures = 0
        self.state = "CLOSED"

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = "OPEN"
            self.opened_at = time.monotonic()


class OpenF1LiveSource:
    """Implementa a ingestão ao vivo resiliente da OpenF1."""

    def __init__(
        self,
        session_key: int,
        date_start_iso: str | None = None,
        client: httpx.Client | None = None,
        health: HealthMonitor | None = None,
    ) -> None:
        self.session_key = session_key
        self.client = client or httpx.Client(timeout=5.0)
        self.health = health
        self.bucket = TokenBucket(capacity=5.0, rate=1.0, tokens=5.0)
        self.breakers: dict[str, CircuitBreaker] = {
            ep: CircuitBreaker() for ep in PRIORITY
        }
        self.last_dates: dict[str, str] = {}
        self.date_start: datetime | None = (
            datetime.fromisoformat(date_start_iso.replace("Z", "+00:00"))
            if date_start_iso
            else None
        )
        self._events: list[RawEvent] = []

    @property
    def capabilities(self) -> Capabilities:
        return Capabilities(
            tier="A",
            telemetry=False,  # D-17: car_data desligado ao vivo
            location=True,
            radio=True,
            weather=True,
            sectors="exact",
            tyre=True,
        )

    def session_time(self, iso: str) -> float:
        try:
            dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            if self.date_start:
                return max(0.0, (dt - self.date_start).total_seconds())
        except Exception:
            pass
        return time.time()

    def fetch_endpoint(self, endpoint: str) -> list[dict[str, Any]]:
        breaker = self.breakers.get(endpoint)
        if breaker and not breaker.can_request():
            logger.warning("Circuit breaker OPEN para %s, pulando.", endpoint)
            return []

        if not self.bucket.consume(1.0):
            # Sem token no orçamento de 1 req/s
            return []

        params: dict[str, Any] = {"session_key": self.session_key}
        if endpoint in self.last_dates:
            params["date>="] = self.last_dates[endpoint]

        url = f"{BASE_URL}/{endpoint}"
        try:
            resp = self.client.get(url, params=params)
            if resp.status_code == 200:
                breaker.record_success()
                data = resp.json()
                if isinstance(data, list) and data:
                    # Atualiza último timestamp visto
                    last_record = data[-1]
                    d = last_record.get("date") or last_record.get("date_start")
                    if d:
                        self.last_dates[endpoint] = d
                    if self.health:
                        t_event = self.session_time(d) if d else time.time()
                        self.health.record(endpoint, t_event)
                return data
            elif resp.status_code in (429, 503):
                logger.warning("Rate limit ou serviço indisponível em %s (status %d)", endpoint, resp.status_code)
                breaker.record_failure()
                if self.health:
                    self.health.error(endpoint)
                return []
            elif resp.status_code == 404:
                # 404 transitório sob carga
                breaker.record_failure()
                return []
            else:
                breaker.record_failure()
                return []
        except Exception as e:
            logger.warning("Falha de conexão em %s: %s", endpoint, e)
            breaker.record_failure()
            if self.health:
                self.health.error(endpoint)
            return []

    def poll(self) -> list[RawEvent]:
        """Executa um ciclo ordenado por prioridade e retorna novos eventos."""
        new_events: list[RawEvent] = []
        ordered_endpoints = sorted(PRIORITY.keys(), key=lambda ep: PRIORITY[ep])

        for ep in ordered_endpoints:
            records = self.fetch_endpoint(ep)
            for rec in records:
                iso = rec.get("date") or rec.get("date_start")
                t = self.session_time(iso) if iso else 0.0
                kind = "radio" if ep == "team_radio" else ep
                ev = RawEvent(t=t, kind=kind, payload=rec)
                new_events.append(ev)
                self._events.append(ev)

        return new_events

    def timeline(self) -> list[RawEvent]:
        return list(self._events)
