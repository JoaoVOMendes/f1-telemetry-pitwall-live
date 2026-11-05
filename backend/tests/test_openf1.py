import httpx
import pytest
from app.sources.openf1 import CircuitBreaker, OpenF1LiveSource, TokenBucket


def test_token_bucket():
    tb = TokenBucket(capacity=2.0, rate=1.0, tokens=2.0)
    assert tb.consume(1.0) is True
    assert tb.consume(1.0) is True
    assert tb.consume(1.0) is False  # esgotado


def test_circuit_breaker():
    cb = CircuitBreaker(failure_threshold=3, recovery_time_s=1.0)
    assert cb.can_request() is True
    cb.record_failure()
    cb.record_failure()
    assert cb.can_request() is True
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_request() is False


def test_openf1_live_mock_success():
    def handler(request: httpx.Request) -> httpx.Response:
        endpoint = request.url.path.split("/")[-1]
        if endpoint == "position":
            return httpx.Response(200, json=[{"date": "2024-03-02T15:00:01Z", "position": 1, "driver_number": 1}])
        return httpx.Response(200, json=[])

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    source = OpenF1LiveSource(session_key=9472, date_start_iso="2024-03-02T15:00:00Z", client=client)

    events = source.poll()
    assert len(events) >= 1
    assert events[0].t >= 1.0
    assert events[0].kind == "position"
    assert source.capabilities.tier == "A"
    assert source.capabilities.telemetry is False


def test_openf1_live_mock_rate_limit():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"detail": "Rate limit exceeded"})

    transport = httpx.MockTransport(handler)
    client = httpx.Client(transport=transport)
    source = OpenF1LiveSource(session_key=9472, client=client)

    events = source.poll()
    assert len(events) == 0
    # O circuit breaker deve ter registrado falhas
    assert source.breakers["intervals"].failures > 0
