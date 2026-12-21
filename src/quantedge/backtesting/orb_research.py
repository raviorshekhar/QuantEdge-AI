"""Historical adapter for the approved ORB experiment only."""

from collections import defaultdict
from datetime import date, datetime

from quantedge.backtesting.engine import BacktestEngine
from quantedge.backtesting.ledger import MissedEntryPolicy
from quantedge.backtesting.models import IST, BacktestConfig, BacktestResult, SignalTiming
from quantedge.market_data.models import MarketCandle
from quantedge.risk.models import StopBasis, TargetBasis
from quantedge.strategies.orb.research import REWARD, first_breakout


def validate_orb_config(config: BacktestConfig) -> None:
    """Require explicit financial evidence and the approved timing and risk policy."""
    if not config.sessions or config.economics is None:
        raise ValueError("ORB research requires scheduled economics")
    if (config.signal_timing != SignalTiming.AVAILABLE_AT
            or config.missed_entry_policy != MissedEntryPolicy.CANCEL
            or config.guard_previous_zero_volume
            or any(session.max_entries != 1 for session in config.sessions)):
        raise ValueError("Incompatible research execution policy")
    geometry = config.economics.geometry
    # A tick-aligned fill plus twice an integer tick distance is already exact.
    if (geometry.stop_basis != StopBasis.PLANNED_PRICE
            or geometry.target_basis != TargetBasis.FILLED_R
            or geometry.reward_multiple != REWARD):
        raise ValueError("Require opposite-boundary stop and filled 2R target")


def replay_orb(
    config: BacktestConfig, candles: list[MarketCandle], *,
    invalidations: dict[str, datetime] | None = None,
) -> BacktestResult:
    validate_orb_config(config)
    by_date: dict[date, list[MarketCandle]] = defaultdict(list)
    for bar in candles:
        by_date[bar.open_time.astimezone(IST).date()].append(bar)

    signals = []
    for session in config.sessions:
        signal = first_breakout(
            by_date[session.start.astimezone(IST).date()],
            instrument_id=config.instrument_id, start=session.start,
            entry_cutoff=session.entry_cutoff, as_of=session.entry_cutoff,
        )
        if signal is not None:
            signals.append(signal)
    return BacktestEngine().run(config, candles, signals, invalidations=invalidations)
