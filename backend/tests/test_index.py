from __future__ import annotations

import numpy as np
import pytest

from app.index import FrameIndex, TimeSeries


def test_empty_series_returns_none():
    s = TimeSeries(np.asarray([], dtype=float), [])
    assert s.at(10) is None
    assert len(s) == 0


def test_at_returns_last_at_or_before():
    s = TimeSeries(np.asarray([1.0, 5.0, 9.0]), ["a", "b", "c"])
    assert s.at(0.5) is None
    assert s.at(1.0) == "a"
    assert s.at(4.9) == "a"
    assert s.at(5.0) == "b"
    assert s.at(100.0) == "c"


def test_before_and_after():
    s = TimeSeries(np.asarray([1.0, 5.0, 9.0]), ["a", "b", "c"])
    assert s.before(5.0) == (1.0, "a")
    assert s.after(5.0) == (9.0, "c")
    assert s.before(0.0) is None


def test_between_is_half_open():
    s = TimeSeries(np.asarray([1.0, 2.0, 3.0, 4.0]), [1, 2, 3, 4])
    t, v = s.between(2.0, 4.0)
    assert t.tolist() == [2.0, 3.0]
    assert v == [2, 3]


def test_between_empty_window():
    s = TimeSeries(np.asarray([1.0, 2.0]), [1, 2])
    t, v = s.between(10.0, 20.0)
    assert len(t) == 0 and v == []


def test_from_pairs_sorts_and_dedupes():
    s = TimeSeries.from_pairs([(3.0, "c"), (1.0, "a"), (3.0, "c2"), (2.0, "b")])
    assert s.t.tolist() == [1.0, 2.0, 3.0]
    assert s.v == ["a", "b", "c2"]      # último vence no empate


def test_rejects_unsorted_time():
    with pytest.raises(ValueError, match="crescente"):
        TimeSeries(np.asarray([1.0, 1.0, 2.0]), [1, 2, 3])


def test_rejects_length_mismatch():
    with pytest.raises(ValueError, match="divergem"):
        TimeSeries(np.asarray([1.0, 2.0]), [1])


def test_span():
    s = TimeSeries(np.asarray([2.0, 8.0]), [1, 2])
    assert s.span() == (2.0, 8.0)


def test_frame_index_per_driver():
    fi = FrameIndex({
        1: TimeSeries(np.asarray([0.0, 10.0]), ["v0", "v10"]),
        44: TimeSeries(np.asarray([5.0]), ["h5"]),
    })
    assert fi.at(1, 7) == "v0"
    assert fi.at(44, 7) == "h5"
    assert fi.at(99, 7) is None
    _, v = fi.between(1, 0, 10)
    assert v == ["v0"]
