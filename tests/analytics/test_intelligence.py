"""Only synthetic minute prefixes."""
from datetime import timedelta

import pytest

from quantedge.analytics.intelligence import describe, walk_forward
from quantedge.api.demo import START, MINUTE, _bar


def test_context_invariant_to_future_suffix():
    bars = [_bar(i) for i in range(40)]
    for i in range(1, len(bars)):
        at = bars[i].open_time
        result = describe(bars[:i], at)
        assert result == describe(bars, at)
        assert result["coverage"] == i and result["score"] is None
        assert result["label"] in ("UPWARD", "DOWNWARD", "MIXED")
        assert result["evidence"]["last_close"] == str(bars[i-1].close)
    assert describe(bars, START)["reason"] == "NO_CLOSED_BARS"


@pytest.mark.parametrize("bars,code", [
    ([_bar(0), _bar(2)], "INVALID_GRID"),
    ([_bar(0), _bar(0)], "INVALID_GRID"),
    ([_bar(0), _bar(1).model_copy(update={"instrument_id": "other"})], "MIXED_INSTRUMENTS"),
    ([_bar(0).model_copy(update={"volume": 0}), _bar(1)], "NO_FIRST_VOLUME"),
    ([_bar(0), _bar(1).model_copy(update={"volume": None})], "MISSING_VOLUME"),
    ([_bar(0), _bar(1).model_copy(update={"volume": 0})], "NO_LAST_VOLUME"),
    ([_bar(0)], "STALE")])
def test_context_abstains(bars, code):
    result = describe(bars, max(START + 2 * MINUTE, bars[-1].close_time))
    assert result["reason"] == code
    assert result["label"] == "UNAVAILABLE" and not result["evidence"]


def test_folds_exclude_embargo_tail_and_reordered_dates():
    days = [START.date()+timedelta(days=i) for i in range(10)]
    folds = walk_forward(days, initial_train=2, embargo=1, test_size=2)
    assert len(folds) == 3
    assert [d for f in folds for d in f.test] == days[3:9]
    for f in folds:
        assert f.train[-1] < f.embargo[0] < f.test[0]
    for invalid in (days[::-1], days + days, days[:4]):
        with pytest.raises(ValueError):
            walk_forward(invalid, initial_train=2, embargo=1, test_size=2)


@pytest.mark.parametrize("side", ["LONG", "SHORT"])
def test_directional_factors_cut_off_future_and_preserve_decimal_context(side):
    from decimal import Decimal, localcontext
    from quantedge.analytics.intelligence import confirmation_factors
    bars = [_bar(i) for i in range(20)]
    at = bars[15].close_time
    review = confirmation_factors(bars[:16], at, at, side)
    assert review["coverage"] == 16 and review["score"] is None
    assert review["abstention"] is None and review["score_status"] == "UNCALIBRATED"
    assert review["factors"][0]["relation"] == ("ALIGNED" if side == "LONG" else "OPPOSED")
    assert Decimal(review["factors"][0]["points"]) == (20 if side == "LONG" else -20)
    with localcontext() as ctx:
        ctx.prec = 5
        assert confirmation_factors(bars, at, at, side) == review


def test_confirmation_abstains_on_missing_or_delayed_inputs():
    from quantedge.analytics.intelligence import confirmation_factors
    bars = [_bar(i) for i in range(3)]
    at = bars[-1].close_time
    for data, generated, available, code in (
        (bars[:1] + bars[2:], at, at, "INVALID_GRID"),
        (bars, at, at+timedelta(microseconds=1), "DELAYED_RECEIPT"),
        (bars, at+timedelta(seconds=1), at+timedelta(seconds=1), "OFF_GRID_CONFIRMATION"),
    ):
        result = confirmation_factors(data, generated, available, "LONG")
        assert result["score"] is None and result["score_status"] == "INSUFFICIENT_EVIDENCE"
        assert not result["factors"] and result["abstention"] == code
    with pytest.raises(ValueError):
        confirmation_factors(bars, at, at, "INVALID")
    with pytest.raises(ValueError):
        confirmation_factors(bars, at, at-timedelta(seconds=1), "LONG")


def test_equal_reference_is_neutral():
    from quantedge.analytics.intelligence import confirmation_factors
    bar = _bar(0)
    result = confirmation_factors([bar], bar.close_time, bar.close_time, "SHORT")
    assert all(f["relation"] == "NEUTRAL" for f in result["factors"])
