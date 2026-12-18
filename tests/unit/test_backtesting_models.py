
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from quantedge.backtesting.models import BacktestConfig


@pytest.fixture
def valid_config():
    return {
        "instrument_id": "NIFTY-FUT-001",
        "start_time": datetime(2026, 11, 20, 9, 15, tzinfo=timezone.utc),
        "end_time": datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc),
        "initial_capital": Decimal("100000"),
        "quantity": 65,
    }


def test_create_valid_backtest_config(valid_config):
    config = BacktestConfig(**valid_config)

    assert config.instrument_id == "NIFTY-FUT-001"
    assert config.initial_capital == Decimal("100000")
    assert config.quantity == 65


def test_config_rejects_naive_timestamp(valid_config):
    valid_config["start_time"] = datetime(2026, 11, 20, 9, 15)

    with pytest.raises(ValidationError):
        BacktestConfig(**valid_config)


def test_config_rejects_invalid_date_range(valid_config):
    valid_config["end_time"] = valid_config["start_time"]

    with pytest.raises(ValidationError):
        BacktestConfig(**valid_config)


def test_config_rejects_zero_quantity(valid_config):
    valid_config["quantity"] = 0

    with pytest.raises(ValidationError):
        BacktestConfig(**valid_config)


def test_config_rejects_negative_capital(valid_config):
    valid_config["initial_capital"] = Decimal("-100")

    with pytest.raises(ValidationError):
        BacktestConfig(**valid_config)


def test_config_normalizes_timestamps_to_utc(valid_config):
    valid_config["start_time"] = datetime.fromisoformat(
        "2026-11-20T14:45:00+05:30"
    )

    config = BacktestConfig(**valid_config)

    assert config.start_time.hour == 9
    assert config.start_time.minute == 15


def test_config_defaults_costs_to_zero(valid_config):
    config = BacktestConfig(**valid_config)

    assert config.brokerage_per_order == Decimal("0")
    assert config.slippage_bps == Decimal("0")


def test_config_is_immutable(valid_config):
    config = BacktestConfig(**valid_config)

    with pytest.raises(ValidationError):
        config.quantity = 100


@pytest.mark.parametrize("bps", [
    "-0.01", "10000", "10001", "NaN", "Infinity", "9999." + "9" * 40,
])
def test_slippage_must_preserve_positive_prices(valid_config, bps):
    with pytest.raises(ValidationError):
        BacktestConfig(**valid_config, slippage_bps=Decimal(bps))


def test_slippage_below_limit(valid_config):
    bps = Decimal("9999.99")
    assert BacktestConfig(**valid_config, slippage_bps=bps).slippage_bps == bps
