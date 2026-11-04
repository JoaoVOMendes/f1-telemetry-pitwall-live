from __future__ import annotations

import time

import pytest

from app.health import HealthMonitor


def test_empty_monitor():
    h = HealthMonitor()
    assert h.snapshot() == []
    assert h.worst_lag_ms(now=0.0) == 0
    assert h.is_degraded() is False


def test_records_lag_per_endpoint():
    h = HealthMonitor()
    h.record("position", data_time=100.0, now=100.5)
    h.record("laps", data_time=90.0, now=100.5)
    snap = {s.endpoint: s for s in h.snapshot(now=100.5)}
    assert snap["position"].lag_ms == 500
    assert snap["laps"].lag_ms == 10_500
    assert snap["position"].ok is True
    assert snap["laps"].ok is False        # acima do limite de falha


def test_lag_grows_with_time():
    h = HealthMonitor()
    h.record("position", data_time=100.0, now=100.0)
    assert h.snapshot(now=101.0)[0].lag_ms == 1000
    assert h.snapshot(now=105.0)[0].lag_ms == 5000


def test_error_marks_endpoint_down():
    h = HealthMonitor()
    h.record("position", data_time=100.0, now=100.0)
    h.error("position")
    snap = h.snapshot(now=100.0)[0]
    assert snap.ok is False
    assert h.is_degraded() is True


def test_worst_lag():
    h = HealthMonitor()
    h.record("a", data_time=100.0, now=100.0)
    h.record("b", data_time=97.0, now=100.0)
    assert h.worst_lag_ms(now=100.0) == 3000


def test_uses_injected_clock():
    h = HealthMonitor(clock=lambda: 200.0)
    h.record("position", data_time=199.0)
    assert h.snapshot()[0].lag_ms == 1000     # 200.0 - 199.0
    assert h.snapshot()[0].ok is True


def test_thresholds_are_configurable():
    h = HealthMonitor(warn_ms=100, fail_ms=200)
    h.record("x", data_time=100.0, now=100.15)
    assert h.snapshot(now=100.15)[0].ok is True
    h.record("x", data_time=100.0, now=100.25)
    assert h.snapshot(now=100.25)[0].ok is False
