from __future__ import annotations

import pytest

from app.clock import Clock, LiveClock, ReplayClock


class FakeMono:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def tick(self, dt: float) -> None:
        self.t += dt


def test_replay_starts_paused_at_zero():
    c = ReplayClock()
    assert c.now() == 0.0
    assert c.playing is False


def test_replay_advances_while_playing():
    mono = FakeMono()
    c = ReplayClock(mono=mono)
    c.play()
    mono.tick(2.5)
    assert c.now() == pytest.approx(2.5)


def test_replay_pause_freezes_time():
    mono = FakeMono()
    c = ReplayClock(mono=mono)
    c.play()
    mono.tick(3.0)
    c.pause()
    mono.tick(10.0)
    assert c.now() == pytest.approx(3.0)
    assert c.playing is False


def test_replay_seek_while_playing_keeps_running():
    mono = FakeMono()
    c = ReplayClock(mono=mono)
    c.play()
    mono.tick(1.0)
    c.seek(600.0)
    mono.tick(2.0)
    assert c.now() == pytest.approx(602.0)


def test_replay_rate_scales_slope():
    mono = FakeMono()
    c = ReplayClock(mono=mono)
    c.play()
    mono.tick(1.0)
    c.set_rate(5.0)          # reancora em t=1
    mono.tick(2.0)           # 2 s reais * 5
    assert c.now() == pytest.approx(11.0)


def test_replay_rate_must_be_positive():
    with pytest.raises(ValueError):
        ReplayClock().set_rate(0)


def test_replay_seek_cannot_go_negative():
    c = ReplayClock()
    c.seek(-42)
    assert c.now() == 0.0


def test_advance_is_deterministic():
    c = ReplayClock()
    c.advance(30)
    c.advance(12.5)
    assert c.now() == pytest.approx(42.5)


def test_live_clock_offset_and_resync():
    wall = FakeMono()
    c = LiveClock(session_start=wall(), wall=wall)
    wall.tick(10)
    assert c.now() == pytest.approx(10.0)

    c.resync(100.0)           # feed informa que estamos no segundo 100
    wall.tick(5)
    assert c.now() == pytest.approx(105.0)


def test_live_clock_is_always_playing():
    c = LiveClock(wall=FakeMono())
    assert c.playing is True
    assert c.rate == 1.0


def test_both_clocks_satisfy_protocol():
    assert isinstance(ReplayClock(), Clock)
    assert isinstance(LiveClock(wall=FakeMono()), Clock)


def test_live_clock_noop_controls():
    c = LiveClock(wall=FakeMono())
    c.play()
    assert c.playing is True
    c.pause()
    assert c.playing is True
    c.seek(123.4)
    c.set_rate(5.0)
    assert c.rate == 1.0
