from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from quantedge.market_data.csv_reader import load_candles
from quantedge.paper_trading.models import SignalDirection
from quantedge.strategies.orb import calculate_opening_range, orb_signal_id


@pytest.fixture
def bars():
    return load_candles(Path(__file__).resolve().parents[2] / "data/sample/nifty_futures_sample.csv")


@pytest.fixture
def window(bars):
    return dict(
        instrument_id=bars[0].instrument_id,
        start=bars[0].open_time,
        end=bars[2].close_time,
        as_of=bars[2].close_time,
    )


def test_complete_half_open_range_is_prefix_invariant(bars, window):
    assert bars[0].timestamp == bars[0].open_time
    assert bars[0].close_time == bars[1].open_time
    result = calculate_opening_range(bars[:3], **window)
    assert result.candle_count == 3
    assert result.high == max(c.high for c in bars[:3])
    assert result.low == min(c.low for c in bars[:3])
    assert result.high < bars[-1].high
    assert result == calculate_opening_range(bars[::-1], **window)
    local = {k: v.astimezone(ZoneInfo("Asia/Kolkata")) if k != "instrument_id" else v
             for k, v in window.items()}
    assert result == calculate_opening_range(bars, **local)


@pytest.mark.parametrize("missing", [0, 1, 2])
def test_missing_boundary_or_internal_candle(bars, window, missing):
    bars.pop(missing)
    with pytest.raises(ValueError, match="Missing"):
        calculate_opening_range(bars, **window)


def test_duplicate_cannot_mask_gap(bars, window):
    bars[1] = bars[0]
    with pytest.raises(ValueError, match="Duplicate"):
        calculate_opening_range(bars, **window)


def test_incomplete_final_bar_even_if_data_already_loaded(bars, window):
    window["as_of"] -= timedelta(microseconds=1)
    with pytest.raises(ValueError, match="incomplete"):
        calculate_opening_range(bars, **window)


@pytest.mark.parametrize("field", ["start", "end", "as_of"])
def test_reject_naive_timestamps(bars, window, field):
    window[field] = window[field].replace(tzinfo=None)
    with pytest.raises(ValueError, match="timezone"):
        calculate_opening_range(bars, **window)


def test_range_must_match_instrument_and_minute_grid(bars, window):
    with pytest.raises(ValueError, match="instrument"):
        calculate_opening_range(bars, **dict(window, instrument_id="other"))
    bars[1] = bars[1].model_copy(update={"timestamp": bars[1].timestamp + timedelta(seconds=1)})
    with pytest.raises(ValueError, match="minute-aligned"):
        calculate_opening_range(bars, **window)


def test_identity_is_reproducible_and_configuration_specific(bars, window):
    opening = calculate_opening_range(bars, **window)
    inputs = dict(strategy_id="test", strategy_version="test", parameters_id="A",
                  direction=SignalDirection.LONG, confirmation=bars[3], as_of=bars[3].close_time)
    identity = orb_signal_id(opening, **inputs)
    assert identity == orb_signal_id(opening, **inputs)
    for key, value in [("parameters_id", "B"), ("direction", SignalDirection.SHORT),
                       ("strategy_version", "other")]:
        assert identity != orb_signal_id(opening, **dict(inputs, **{key: value}))
    with pytest.raises(ValueError, match="completed"):
        orb_signal_id(opening, **dict(inputs, as_of=bars[3].open_time))
    with pytest.raises(ValueError, match="overlap"):
        orb_signal_id(opening, **dict(inputs, confirmation=bars[2]))


@pytest.mark.parametrize("changes", [
    {"instrument_id": " "},
    {"candle_count": 2},
    {"candle_count": 3.0},
    {"low": Decimal("0")},
    {"high": Decimal("Infinity")},
    {"low": Decimal("NaN")},
])
def test_direct_construction_validates_evidence(bars, window, changes):
    opening = calculate_opening_range(bars, **window)
    with pytest.raises(ValueError):
        replace(opening, **changes)


def test_inverted_prices_rejected_and_evidence_frozen(bars, window):
    opening = calculate_opening_range(bars, **window)
    with pytest.raises(ValueError, match="low"):
        replace(opening, high=opening.low, low=opening.high)
    with pytest.raises(FrozenInstanceError):
        opening.high = opening.low


@pytest.mark.parametrize("offset", [
    timedelta(0), timedelta(minutes=-1), timedelta(seconds=1), timedelta(days=1),
])
def test_invalid_window_rejected_by_both_paths(bars, window, offset):
    opening = calculate_opening_range(bars, **window)
    end = opening.start + offset
    with pytest.raises(ValueError, match="opening range|Opening range"):
        calculate_opening_range(bars, **dict(window, end=end, as_of=end))
    with pytest.raises(ValueError, match="opening range|Opening range"):
        replace(opening, end=end)


def test_identity_uses_same_instant_across_timezones(bars, window):
    opening = calculate_opening_range(bars, **window)
    ist = ZoneInfo("Asia/Kolkata")
    local = replace(
        opening, start=opening.start.astimezone(ist), end=opening.end.astimezone(ist),
    )
    inputs = dict(
        strategy_id="test", strategy_version="test", parameters_id="test",
        direction=SignalDirection.LONG, confirmation=bars[3], as_of=bars[3].close_time,
    )
    assert orb_signal_id(opening, **inputs) == orb_signal_id(local, **inputs)


def test_range_is_unchanged_at_every_later_prefix(bars, window):
    opening = calculate_opening_range(bars, **window)
    for i in range(opening.candle_count, len(bars) + 1):
        instant = bars[i - 1].close_time
        assert calculate_opening_range(bars[:i], **dict(window, as_of=instant)) == opening


def test_pre_window_observations_do_not_change_evidence(bars, window):
    window["start"] = bars[1].open_time
    assert calculate_opening_range(bars, **window) == calculate_opening_range(bars[1:], **window)
