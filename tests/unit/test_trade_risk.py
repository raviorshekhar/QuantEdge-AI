"""Arithmetic fixtures only, with no production tariff or strategy assumptions."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

import pytest
from pydantic import ValidationError

from quantedge.instruments.specifications import ContractSpecification
from quantedge.paper_trading.models import SignalDirection, TradeSignal
from quantedge.risk.models import PlannedRisk, RiskGeometry, TradeRiskSnapshot

START = datetime(2026, 11, 20, 9, 15, tzinfo=timezone.utc)


def terms(**changes):
    return ContractSpecification(**{
        "instrument_id": "fixture", "valid_from": date(2026, 11, 20),
        "valid_until": date(2026, 11, 21), "expiry_date": date(2026, 11, 24),
        "lot_size": 10, "tick_size": D("0.25"), "point_value_per_unit": D("2"),
        "currency": "INR", "source_reference": "test", "specification_version": "fixture",
        **changes,
    })


def plan(side="LONG", *, policy=None, **changes):
    stop, target = ("95", "110") if side == "LONG" else ("105", "90")
    signal = TradeSignal(
        signal_id="test", instrument_id="fixture", direction=side, strategy_id="test",
        strategy_version="fixture", suggested_entry=D("100"), suggested_stop_loss=D(stop),
        suggested_target=D(target), generated_at=START, expires_at=START + timedelta(days=1),
    )
    return PlannedRisk(**{
        "signal": signal, "quantity": 20, "specification": terms(),
        "geometry": policy or RiskGeometry(stop_basis="PLANNED_PRICE", target_basis="PLANNED_PRICE"),
        **changes,
    })


def fill(original, price, **changes):
    return TradeRiskSnapshot(**{
        "plan": original, "actual_entry": D(price), "filled_at": START + timedelta(minutes=1),
        **changes,
    })


@pytest.mark.parametrize("side,price,amount,delta,pct", [
    ("LONG", "102", 280, 80, 40), ("SHORT", "98", 280, 80, 40),
    ("LONG", "98", 120, -80, -40), ("SHORT", "102", 120, -80, -40),
    ("LONG", "100", 200, 0, 0), ("SHORT", "100", 200, 0, 0),
])
def test_fixed_levels_gap_deviation(side, price, amount, delta, pct):
    original = plan(side)
    before = original.model_dump_json()
    result = fill(original, price)
    assert result.plan.price_risk_points == 5
    assert result.plan.price_risk_amount == 200
    assert result.plan.quantity == 20
    assert result.filled_risk_amount == amount
    assert result.risk_deviation_amount == delta
    assert result.absolute_risk_deviation == abs(delta)
    assert result.risk_deviation_pct == pct
    assert result.effective_stop == original.signal.suggested_stop_loss
    assert result.effective_target == original.signal.suggested_target
    assert original.model_dump_json() == before


@pytest.mark.parametrize("side,price,stop,target", [
    ("LONG", "102", 97, 112), ("SHORT", "98", 103, 88),
])
def test_reanchor_planned_distances(side, price, stop, target):
    policy = RiskGeometry(
        stop_basis="PLANNED_DISTANCE", target_basis="PLANNED_DISTANCE",
        stop_rounding="UP", target_rounding="DOWN",
    )
    result = fill(plan(side, policy=policy), price)
    assert result.effective_stop == stop and result.effective_target == target
    assert result.effective_reward_multiple == 2
    assert result.risk_deviation_amount == 0


@pytest.mark.parametrize("side,price,stop,target,mode", [
    ("LONG", "102", "99.75", "105.25", "DOWN"),
    ("SHORT", "98", "100.25", "94.75", "UP"),
])
def test_target_uses_rounded_stop(side, price, stop, target, mode):
    policy = RiskGeometry(
        stop_basis="EXPLICIT_DISTANCE", stop_distance=D("2.10"), stop_rounding=mode,
        target_basis="FILLED_R", reward_multiple=D("1.5"), target_rounding=mode,
    )
    result = fill(plan(side, policy=policy), price)
    assert result.effective_stop == D(stop)
    assert result.filled_risk_points == D("2.25")
    assert result.effective_target == D(target)
    assert result.effective_reward_multiple == D("1.444444444444444444444444444444444")
    assert result.filled_risk_amount == 90


@pytest.mark.parametrize("side,price,target", [("LONG", "100.25", "110.75"), ("SHORT", "99.75", "89.25")])
def test_slipped_fill_is_used_once(side, price, target):
    policy = RiskGeometry(
        stop_basis="PLANNED_PRICE", target_basis="FILLED_R",
        reward_multiple=D("2"), target_rounding="UP",
    )
    result = fill(plan(side, policy=policy), price)
    assert result.filled_risk_amount == 210
    assert result.effective_target == D(target)
    assert result.estimated_loss_at_stop is None


def test_costs_are_separate_absolute_estimates():
    original = plan(estimated_stop_costs=D("7"))
    assert original.estimated_loss_at_stop == 207
    assert fill(original, "102").estimated_loss_at_stop is None
    result = fill(original, "102", estimated_stop_costs=D("9.25"))
    assert result.estimated_loss_at_stop == D("289.25")
    assert result.risk_deviation_amount == 80
    assert fill(original, "102", estimated_stop_costs=D("0")).estimated_loss_at_stop == 280


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "Infinity", "95", "94", "110", "111", "99.99"])
@pytest.mark.parametrize("side", list(SignalDirection))
def test_bad_fill_or_geometry(price, side):
    with pytest.raises(ValidationError):
        fill(plan(side), price if side == "LONG" or price in ("NaN", "Infinity", "0", "-1")
             else str(200 - D(price)))


@pytest.mark.parametrize("changes", [
    {"quantity": 0}, {"quantity": True}, {"quantity": 11},
    {"specification": terms(instrument_id="other")},
    {"specification": terms(tick_size="3")},
    {"specification": terms(valid_from=date(2026, 11, 19), valid_until=date(2026, 11, 20))},
    {"estimated_stop_costs": D("-1")}, {"estimated_stop_costs": 0.1},
])
def test_invalid_plan(changes):
    with pytest.raises(ValidationError):
        plan(**changes)


@pytest.mark.parametrize("changes", [
    {"stop_basis": "EXPLICIT_DISTANCE", "stop_rounding": "DOWN"},
    {"target_basis": "FILLED_R", "target_rounding": "UP"},
    {"target_basis": "FILLED_R", "target_rounding": "DOWN", "reward_multiple": D("0")},
    {"stop_distance": D("2")}, {"reward_multiple": D("3")},
    {"stop_basis": "PLANNED_DISTANCE"}, {"target_rounding": "UP"},
])
def test_ambiguous_or_incomplete_policy(changes):
    with pytest.raises(ValidationError):
        RiskGeometry(**{"stop_basis": "PLANNED_PRICE", "target_basis": "PLANNED_PRICE", **changes})


@pytest.mark.parametrize("overrides", [
    {"stop_basis": "EXPLICIT_DISTANCE", "stop_distance": D("0.01"), "stop_rounding": "UP"},
    {"target_basis": "FILLED_R", "reward_multiple": D("0.01"), "target_rounding": "DOWN"},
])
def test_reject_tick_collapse(overrides):
    policy = RiskGeometry(**{"stop_basis": "PLANNED_PRICE", "target_basis": "PLANNED_PRICE", **overrides})
    with pytest.raises(ValidationError):
        fill(plan(policy=policy), "100")


@pytest.mark.parametrize("changes", [
    {"filled_at": START.replace(tzinfo=None)}, {"filled_at": START - timedelta(seconds=1)},
    {"filled_at": START + timedelta(days=1)}, {"filled_at": START + timedelta(hours=12)},
    {"actual_entry": 100.25}, {"quantity": 30}, {"estimated_stop_costs": D("-1")},
])
def test_fill_must_retain_precommitted_size_and_valid_inputs(changes):
    with pytest.raises(ValidationError):
        fill(plan(), "100", **changes)


def test_immutable_deterministic_replay():
    result = fill(plan(), "101.25")
    for obj, field, value in [
        (result, "actual_entry", D("102")), (result.plan, "quantity", 40),
        (result.plan.signal, "suggested_entry", D("104")),
        (result.plan.specification, "lot_size", 1), (result.plan.geometry, "stop_basis", "other"),
    ]:
        with pytest.raises(ValidationError):
            setattr(obj, field, value)
    report = result.model_dump_json()
    payload = result.model_dump_json(round_trip=True)
    with localcontext() as ctx:
        ctx.prec = 2
        replay = TradeRiskSnapshot.model_validate_json(payload)
        assert replay.model_dump_json() == report
        assert fill(plan(), "101.25").model_dump_json() == report
        assert ctx.prec == 2


def test_snapshot_consumes_existing_simulator_fill_without_resizing():
    from pathlib import Path

    from quantedge.backtesting import BacktestConfig, BacktestEngine
    from quantedge.market_data.csv_reader import load_candles

    bars = load_candles(Path(__file__).resolve().parents[2] / "data/sample/nifty_futures_sample.csv")
    first = bars[0]
    signal = TradeSignal(
        signal_id="sample", strategy_id="fixture", strategy_version="test",
        instrument_id=first.instrument_id, direction=SignalDirection.LONG,
        suggested_entry=first.open, suggested_stop_loss=first.low,
        suggested_target=first.high, generated_at=first.open_time,
        expires_at=bars[-1].close_time,
    )
    spec = terms(
        instrument_id=first.instrument_id, valid_from=first.open_time.date(),
        tick_size=D("0.001"),
    )
    original = plan(signal=signal, specification=spec)
    config = BacktestConfig(
        instrument_id=signal.instrument_id, start_time=first.open_time,
        end_time=bars[-1].close_time, initial_capital=D("100000"),
        quantity=original.quantity, slippage_bps=D("1"),
    )
    trade, = BacktestEngine().run(config, bars, [signal]).trades
    snapshot = TradeRiskSnapshot(
        plan=original, filled_at=trade.entry_time, actual_entry=trade.entry_price,
    )
    assert trade.entry_price > bars[1].open
    assert snapshot.filled_risk_points == trade.entry_price - first.low
    assert snapshot.plan.quantity == trade.quantity
    assert snapshot.plan.signal.signal_id == trade.signal_id
    assert snapshot.plan.price_risk_points == first.open - first.low
