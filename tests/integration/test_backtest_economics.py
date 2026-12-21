"""Replay the checked-in CSV with isolated arithmetic terms, never market tariffs."""

from datetime import timedelta
from decimal import Decimal as D, localcontext
from pathlib import Path

import pytest
from pydantic import ValidationError

from quantedge.backtesting import (
    BacktestConfig, BacktestEngine, BacktestResult, BacktestSession, Economics,
)
from quantedge.backtesting.costs import CostPeriod, CostRule, CostSchedule
from quantedge.instruments.models import Instrument
from quantedge.instruments.specifications import ContractSchedule, ContractSpecification, IST
from quantedge.market_data.csv_reader import load_candles
from quantedge.paper_trading.models import TradeSignal
from quantedge.risk.models import RiskGeometry
from quantedge.risk.sizing import MarginRequirement, SizingPolicy

BARS = load_candles(Path(__file__).resolve().parents[2] / "data/sample/nifty_futures_sample.csv")
START, END = BARS[0].open_time, BARS[-1].close_time
DAY = START.astimezone(IST).date()
ID = BARS[0].instrument_id
SESSION = BacktestSession(start=START, entry_cutoff=BARS[-1].open_time, square_off=END)


def economics(*, fixed=10, budget=None, daily=None, geometry=None, tick="0.25", margin="50"):
    spec = ContractSpecification(
        instrument_id=ID, valid_from=DAY, valid_until=DAY + timedelta(days=1),
        expiry_date=DAY, tick_size=D(tick), lot_size=5, point_value_per_unit=D("2"),
        currency="INR", source_reference="fixture", specification_version="test",
    )
    contract = Instrument(
        instrument_id=ID, underlying_id="fixture", instrument_type="FUTURE", exchange="NSE",
        currency=spec.currency, name="test", symbol="test", expiry_date=spec.expiry_date,
    )
    requirement = MarginRequirement(
        instrument_id=ID, currency=spec.currency, valid_from=START, valid_until=END,
        known_at=START, margin_per_lot=D(margin), source_reference="fixture", version="test",
    )
    period = CostPeriod(
        schedule_id="fixture", version="test", source_reference="fixture", currency="INR",
        valid_from=DAY, valid_until=spec.valid_until,
        rules=tuple(CostRule(name="fixture", side=side, basis="FLAT", value=D(value),
                             rounding="DOWN", quantum=D("0.01"))
                    for side, value in [("BUY", "2"), ("SELL", "3")]),
    )
    return Economics(
        contracts=ContractSchedule(instrument=contract, specifications=[spec]),
        sizing=SizingPolicy(margins=[requirement], fixed_quantity=fixed, reserve=D("0"),
                            risk_budget=budget),
        geometry=geometry or RiskGeometry(stop_basis="PLANNED_PRICE", target_basis="PLANNED_PRICE"),
        daily_planned_risk_cap=daily, execution_rounding="ADVERSE",
        costs=CostSchedule(periods=[period]),
    )


def config(terms, **changes):
    return BacktestConfig(**dict({
        "instrument_id": ID, "start_time": START, "end_time": END,
        "initial_capital": D("10000"), "sessions": [SESSION], "economics": terms,
        "slippage_bps": D(0), "signal_timing": "AVAILABLE_AT",
    }, **changes))


def signal(short=False, index=1):
    return TradeSignal(
        instrument_id=ID, signal_id=str(index), direction="SHORT" if short else "LONG",
        strategy_id="fixture", strategy_version="test",
        generated_at=BARS[index].open_time, expires_at=END,
        suggested_entry=D("25110"), suggested_stop_loss=D("25130" if short else "25090"),
        suggested_target=D("25090" if short else "25130"),
    )


def run(terms, *signals, **changes):
    return BacktestEngine().run(config(terms, **changes), BARS, list(signals))


@pytest.mark.parametrize("short", [True, False])
def test_replay_legs_and_realized_r(short):
    result = run(economics(), signal(short))
    trade, = result.trades
    record = trade.accounting
    assert record.entry_costs.total == (3 if short else 2)
    assert record.exit_costs.total == (2 if short else 3)
    assert trade.charges == 5
    assert record.sizing.margin == 100
    assert record.risk.filled_risk_amount == 400
    assert trade.gross_pnl == (-400 if short else 400)
    assert trade.realized_gross_r == (-1 if short else 1)
    assert trade.realized_net_r == trade.net_pnl / 400
    assert result.final_capital == result.initial_capital + trade.net_pnl
    assert BacktestResult.model_validate_json(result.model_dump_json()) == result


def test_effective_exits_and_multiple_entries_release_margin():
    geometry = RiskGeometry(stop_basis="EXPLICIT_DISTANCE", stop_distance=D("5"),
                            stop_rounding="DOWN", target_basis="FILLED_R",
                            reward_multiple=D("1"), target_rounding="DOWN")
    result = run(economics(geometry=geometry), signal(), signal(index=2))
    first, second = result.trades
    assert first.exit_price == D("25105")
    assert first.exit_reason == "STOP_LOSS"
    assert first.accounting.risk.plan.price_risk_amount == 400
    assert first.accounting.risk.filled_risk_amount == 100
    assert second.accounting.sizing.equity == result.initial_capital + first.net_pnl
    assert second.accounting.sizing.margin == first.accounting.sizing.margin


def test_adverse_tick_slippage_not_deducted_twice():
    result = run(economics(), signal(), slippage_bps=D("1"))
    trade, = result.trades
    assert trade.entry_price == D("25112.75")
    assert trade.exit_price == D("25127.25")
    assert trade.net_pnl == D("285")
    assert trade.accounting.risk.estimated_stop_costs == D("60")
    assert trade.accounting.sizing.estimated_costs == D("115")


def test_sizing_uses_proposal_not_gap_and_reports_excess():
    result = run(economics(fixed=None, budget=D("405")), signal(index=2))
    trade, = result.trades
    assert trade.quantity == 10
    assert trade.accounting.planned_budget_used == 405
    assert trade.accounting.risk_overrun == 100


@pytest.mark.parametrize("changes,reason", [
    ({"fixed": 1}, "INVALID_QUANTITY"),
    ({"margin": "9000"}, "INSUFFICIENT_MARGIN"),
    ({"budget": D("404")}, "RISK_BUDGET_EXCEEDED"),
    ({"daily": D("404")}, "DAILY_RISK_LIMIT"),
])
def test_pre_entry_rejection_has_no_attempt_or_trade(changes, reason):
    result = run(economics(**changes), signal())
    event, = result.terminal_events
    assert event.reason == reason and event.attempted_price is None
    assert not result.trades and result.final_capital == result.initial_capital


def test_daily_allowance_counts_earlier_trades_without_recycling():
    result = run(economics(daily=D("405")), signal(), signal(index=6))
    assert result.total_trades == 1
    assert result.terminal_events[-1].reason == "DAILY_RISK_LIMIT"


@pytest.mark.parametrize("changes", [
    {"quantity": 10}, {"brokerage_per_order": D("1")}, {"sessions": None},
])
def test_ambiguous_or_unscheduled_runs_fail(changes):
    with pytest.raises(ValidationError):
        config(economics(), **changes)


def test_source_prices_are_never_silently_rounded():
    with pytest.raises(ValueError, match="Off-grid"):
        run(economics(tick="3"), signal())


def test_replay_and_tamper_detection():
    result = run(economics(), signal())
    with localcontext() as ctx:
        ctx.prec = 3
        assert run(economics(), signal()).model_dump_json() == result.model_dump_json()
    for key in ("total_gross_pnl", "total_net_pnl", "total_charges", "final_capital"):
        payload = result.model_dump()
        payload[key] += 1
        with pytest.raises(ValidationError):
            BacktestResult.model_validate(payload)
    payload = result.model_dump()
    payload["trades"][0]["accounting"]["entry_costs"]["total"] += 1
    with pytest.raises(ValidationError):
        BacktestResult.model_validate(payload)


def test_low_precision_reloads_and_reports_slippage():
    result = run(economics(), signal(), slippage_bps=D("1"))
    with localcontext() as ctx:
        ctx.prec = 2
        replay = BacktestResult.model_validate_json(result.model_dump_json())
        trade, = replay.trades
        assert trade.accounting.execution_friction == 110
        assert trade.accounting.planned_budget_used == 515
        assert trade.realized_planned_basis_r == D("0.7125")
        assert replay == result


def test_sizing_decline_is_auditable():
    result = run(economics(budget=D("0")), signal())
    event, = result.terminal_events
    assert event.sizing_rejection.equity == result.initial_capital
    assert event.sizing_rejection.risk_budget == 0
    assert BacktestResult.model_validate_json(result.model_dump_json()) == result


def test_explicit_slippage_required_even_for_diagnostic():
    payload = config(economics()).model_dump()
    del payload["slippage_bps"]
    with pytest.raises(ValidationError, match="explicit slippage"):
        BacktestConfig(**payload)


def test_reject_tick_collapsed_target_and_preserve_budget():
    geometry = RiskGeometry(
        stop_basis="PLANNED_PRICE", target_basis="FILLED_R",
        reward_multiple=D("0.001"), target_rounding="DOWN",
    )
    result = run(economics(geometry=geometry), signal())
    assert result.terminal_events[0].reason == "INVALID_ROUNDED_GEOMETRY"
    assert result.final_capital == result.initial_capital


def test_scheduled_square_off_uses_dated_sell_charge():
    s = signal().model_copy(update={"suggested_target": D("25200")})
    trade, = run(economics(), s).trades
    assert trade.exit_reason == "SESSION_END"
    assert trade.accounting.exit_costs.at == END
    assert trade.accounting.exit_costs.side == "SELL"
    assert trade.exit_price == BARS[-1].close
    assert trade.net_pnl == D("495")


def test_no_future_fill_information_in_estimate_or_rejection():
    terms = economics(fixed=None, budget=D("405"))
    early = run(terms, signal()).trades[0]
    late = run(terms, signal(index=2)).trades[0]
    assert early.entry_price != late.entry_price
    assert early.quantity == late.quantity
    assert early.accounting.planned_budget_used == late.accounting.planned_budget_used
    assert early.accounting.risk.filled_risk_amount != late.accounting.risk.filled_risk_amount


def test_gaps_do_not_reanchor_invalid_entries():
    s = signal(index=6).model_copy(update={"suggested_target": BARS[6].open})
    geometry = RiskGeometry(
        stop_basis="PLANNED_PRICE", target_basis="FILLED_R",
        reward_multiple=D("2"), target_rounding="DOWN",
    )
    result = run(economics(geometry=geometry), s)
    assert result.terminal_events[0].reason == "INVALID_GAP"
    assert not result.trades


def test_tampered_margin_evidence_and_fill_reference_fail():
    result = run(economics(), signal())
    payload = result.model_dump()
    payload["trades"][0]["accounting"]["sizing"]["margin"] += 1
    with pytest.raises(ValidationError):
        BacktestResult.model_validate(payload)
    payload = result.model_dump()
    payload["trades"][0]["accounting"]["exit_reference"] += 1
    with pytest.raises(ValidationError):
        BacktestResult.model_validate(payload)


@pytest.mark.parametrize("base,confirmation,fill", [(0, 2, 1), (9, 3, 0), (5, 3, 7)])
def test_orb_replay_with_fixture_terms(base, confirmation, fill):
    from quantedge.backtesting.orb_research import replay_orb

    # Permutations of CSV rows exercise timing only. No historical inference.
    rows = [base] * 15 + [confirmation, fill, confirmation, base]
    bars = [BARS[n].model_copy(update={"timestamp": START + timedelta(minutes=i)})
            for i, n in enumerate(rows)]
    session = BacktestSession(start=START, entry_cutoff=bars[-1].open_time,
                              square_off=bars[-1].close_time, max_entries=1)
    terms = economics(geometry=RiskGeometry(
        stop_basis="PLANNED_PRICE", target_basis="FILLED_R", reward_multiple=D(2),
        target_rounding="DOWN" if base == 0 else "UP",
    ))
    margin = terms.sizing.margins[0].model_copy(update={"valid_until": session.square_off})
    sizing = terms.sizing.model_copy(update={"margins": (margin,)})
    settings = config(terms.model_copy(update={"sizing": sizing}),
                      sessions=[session], end_time=session.square_off)
    result = replay_orb(settings, bars)
    assert result == replay_orb(settings, bars[::-1])
    proposal, = result.submitted_signals
    assert proposal.generated_at == bars[16].open_time
    if fill == 7:
        assert not result.trades
        assert result.signal_events[-1].reason.value == "INVALID_GAP"
    else:
        trade, = result.trades
        assert trade.entry_time == proposal.generated_at
        assert trade.entry_price == bars[16].open != proposal.suggested_entry
        risk = trade.accounting.risk
        assert risk.effective_stop == proposal.suggested_stop_loss
        assert risk.effective_reward_multiple == 2
        assert risk.effective_target != proposal.suggested_target


def test_orb_rejects_incompatible_policies():
    from quantedge.backtesting.orb_research import replay_orb

    with pytest.raises(ValueError, match="scheduled economics"):
        replay_orb(config(None, quantity=1), BARS)
    with pytest.raises(ValueError, match="execution policy"):
        replay_orb(config(economics()), BARS)
    with pytest.raises(ValueError, match="filled 2R"):
        replay_orb(config(economics(), sessions=[SESSION.model_copy(update={"max_entries": 1})]),
                   BARS)


@pytest.mark.parametrize("policy", [
    {"signal_timing": "NEXT_OPEN"},
    {"missed_entry_policy": "RETRY"},
    {"guard_previous_zero_volume": True},
])
def test_research_replay_refuses_timing_or_liquidity_overrides(policy):
    from quantedge.backtesting.orb_research import replay_orb

    session = SESSION.model_copy(update={"max_entries": 1})
    with pytest.raises(ValueError, match="execution policy"):
        replay_orb(config(economics(), sessions=[session], **policy), BARS)


@pytest.mark.parametrize("short", [False, True])
@pytest.mark.parametrize("distance", [D("0"), D("0.25")])
def test_slippage_cannot_restore_setup_invalid_at_raw_open(short, distance):
    # Place the stop at the recorded open or one tick through it.
    raw = BARS[1].open
    stop = raw - distance if short else raw + distance
    intended = stop - 5 if short else stop + 5
    proposed = signal(short).model_copy(update={
        "suggested_entry": intended, "suggested_stop_loss": stop,
    })
    result = run(economics(), proposed, slippage_bps=D("1"))
    event, = result.terminal_events
    assert event.reason == "INVALID_GAP"
    assert not result.trades and result.total_charges == 0
    assert result.initial_capital == result.final_capital


@pytest.mark.parametrize("key", ["entry_reference", "exit_reference"])
def test_replay_rejects_off_grid_reference_even_when_rounding_masks_it(key):
    result = run(economics(), signal(), slippage_bps=D("1"))
    payload = result.model_dump()
    payload["trades"][0]["accounting"][key] += D("0.01")
    with pytest.raises(ValidationError, match="Execution and charge details"):
        BacktestResult.model_validate(payload)


def test_realized_drawdown_reconciled_independently_of_decimal_context():
    result = run(economics(), signal(short=True), initial_capital=D("9997"))
    assert result.max_drawdown_pct > 0
    with localcontext() as ctx:
        ctx.prec = 3
        assert BacktestResult.model_validate_json(result.model_dump_json()) == result
    for invalid in (D("-5"), D("0"), D("100")):
        payload = result.model_dump()
        payload["max_drawdown_pct"] = invalid
        with pytest.raises(ValidationError, match="drawdown"):
            BacktestResult.model_validate(payload)
