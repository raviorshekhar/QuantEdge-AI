"""Controlled sequences of existing CSV observations, never historical results."""

from datetime import timedelta
from decimal import localcontext
from pathlib import Path

import pytest

from quantedge.market_data.csv_reader import load_candles
from quantedge.strategies.orb.research import first_breakout

DATA = load_candles(Path(__file__).resolve().parents[2] / "data/sample/nifty_futures_sample.csv")
START = DATA[0].open_time
MIN = timedelta(minutes=1)


def sequence(*indices):
    return [DATA[n].model_copy(update={"timestamp": START + i * MIN})
            for i, n in enumerate(indices)]


def decide(bars, minute=16, cutoff=20):
    return first_breakout(
        bars, instrument_id=DATA[0].instrument_id, start=START,
        entry_cutoff=START + cutoff * MIN, as_of=START + minute * MIN,
    )


@pytest.mark.parametrize("base,breakout,side", [(0, 2, "LONG"), (9, 3, "SHORT")])
def test_causal_and_repeatable(base, breakout, side):
    bars = sequence(*([base] * 15), breakout, base, breakout)
    assert decide(bars, 14) is None
    assert decide(bars, 15) is None
    signal = decide(bars)
    assert signal.direction.value == side
    assert signal.generated_at == bars[15].close_time
    assert signal.expires_at == bars[16].close_time
    assert signal.suggested_entry == bars[15].close
    stop = bars[0].low if side == "LONG" else bars[0].high
    assert signal.suggested_stop_loss == stop
    assert signal.suggested_target == signal.suggested_entry * 3 - stop * 2
    with localcontext() as context:
        context.prec = 3
        assert decide(bars[:16]) == decide(bars[::-1], 18) == signal


def test_touch_with_wick_and_cutoff_equality():
    bars = sequence(*([0] * 15), 1, 2)
    assert bars[15].high > bars[0].high == bars[15].close
    assert decide(bars) is None
    assert decide(bars, 17, 17) is None
    assert decide(bars, 17, 18).generated_at == bars[16].close_time


@pytest.mark.parametrize("index", [0, 14, 15, 16])
def test_duplicate_or_missing_observation(index):
    bars = sequence(*([0] * 16), 2)
    with pytest.raises(ValueError, match="Duplicate"):
        decide(bars + [bars[index]], 17)
    with pytest.raises(ValueError, match="Missing"):
        decide(bars[:index] + bars[index+1:], 17)


def test_invalid_window_or_wrong_instrument():
    bars = sequence(*([0] * 15), 2)
    with pytest.raises(ValueError, match="eligible"):
        decide(bars, cutoff=16)
    with pytest.raises(ValueError, match="mismatched"):
        decide(bars[:-1] + [bars[-1].model_copy(update={"instrument_id": "other"})])


def test_timezone_equivalence_and_naive_clock_rejection():
    from zoneinfo import ZoneInfo

    bars = sequence(*([0] * 15), 2)
    start = START.astimezone(ZoneInfo("Asia/Kolkata"))
    args = dict(instrument_id=DATA[0].instrument_id, start=start,
                entry_cutoff=start + 20 * MIN)
    assert first_breakout(bars, as_of=start + 16 * MIN, **args) == decide(bars)
    with pytest.raises(ValueError, match="timezone"):
        first_breakout(bars, as_of=start.replace(tzinfo=None), **args)
