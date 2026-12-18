
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from quantedge.paper_trading.models import SignalDirection


class ExitReason(str, Enum):
    STOP_LOSS = "STOP_LOSS"
    TARGET = "TARGET"
    END_OF_DATA = "END_OF_DATA"


class BacktestConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str = Field(min_length=1)
    start_time: datetime
    end_time: datetime

    initial_capital: Decimal = Field(gt=0)
    quantity: int = Field(gt=0)

    brokerage_per_order: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )
    slippage_bps: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=Decimal("10000"),
    )

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware")

        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")

        return self


class BacktestTrade(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    trade_id: str = Field(min_length=1)
    signal_id: str = Field(min_length=1)
    instrument_id: str = Field(min_length=1)

    direction: SignalDirection
    quantity: int = Field(gt=0)

    entry_price: Decimal = Field(gt=0)
    exit_price: Decimal = Field(gt=0)

    entry_time: datetime
    exit_time: datetime

    gross_pnl: Decimal
    charges: Decimal = Field(ge=0)
    net_pnl: Decimal

    exit_reason: ExitReason

    @field_validator("entry_time", "exit_time")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Timestamp must be timezone-aware")

        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_trade(self):
        if self.exit_time < self.entry_time:
            raise ValueError("Exit cannot occur before entry")

        if self.net_pnl != self.gross_pnl - self.charges:
            raise ValueError("Net P&L must equal gross P&L minus charges")

        return self


class BacktestResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str
    initial_capital: Decimal
    final_capital: Decimal

    trades: tuple[BacktestTrade, ...]

    total_gross_pnl: Decimal
    total_charges: Decimal
    total_net_pnl: Decimal

    max_drawdown_pct: Decimal

    @property
    def total_trades(self) -> int:
        return len(self.trades)

    @property
    def winning_trades(self) -> int:
        return sum(1 for trade in self.trades if trade.net_pnl > 0)

    @property
    def losing_trades(self) -> int:
        return sum(1 for trade in self.trades if trade.net_pnl < 0)

    @property
    def win_rate_pct(self) -> Decimal:
        if not self.trades:
            return Decimal("0")

        return (
            Decimal(self.winning_trades)
            / Decimal(self.total_trades)
            * Decimal("100")
        )

    @property
    def total_return_pct(self) -> Decimal:
        return (
            self.total_net_pnl
            / self.initial_capital
            * Decimal("100")
        )
