
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from quantedge.backtesting.accounting import Economics, TradeAccounting, reconcile_account
from quantedge.risk.calculations import difference, ratio
from quantedge.backtesting.ledger import MissedEntryPolicy, SignalEvent, reconcile
from quantedge.paper_trading.models import SignalDirection, TradeSignal


class ExitReason(str, Enum):
    STOP_LOSS = "STOP_LOSS"
    TARGET = "TARGET"
    SESSION_END = "SESSION_END"
    END_OF_DATA = "END_OF_DATA"


IST = ZoneInfo("Asia/Kolkata")
BAR_DURATION = timedelta(minutes=1)


class BacktestSession(BaseModel):
    """Explicit trading window for start-labelled one-minute candles.

    At most one session is allowed per IST date. max_entries counts fills.
    entry_cutoff is exclusive. Liquidate at the close of the bar ending
    at square_off. The final bar is reserved for exits.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    start: datetime
    entry_cutoff: datetime
    square_off: datetime
    max_entries: int | None = Field(default=None, ge=0, strict=True)

    @field_validator("start", "entry_cutoff", "square_off")
    @classmethod
    def validate_boundary(cls, value: datetime) -> datetime:
        if value.utcoffset() is None or value.second or value.microsecond:
            raise ValueError("Expected a timezone-aware minute boundary")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def validate_session(self):
        if self.start.astimezone(IST).date() != self.square_off.astimezone(IST).date():
            raise ValueError("Session must fit within one IST date")
        if not self.start < self.entry_cutoff <= self.square_off - BAR_DURATION:
            raise ValueError("Entry cutoff must reserve the final bar for exits")
        return self


class SignalTiming(str, Enum):
    """How to interpret TradeSignal.generated_at for opening-price fills.

    NEXT_OPEN preserves the original strict comparison. A bar-labelled
    decision cannot fill at the open of its own bar.
    AVAILABLE_AT means the caller supplies the actual availability instant,
    including any delay. A close-based signal must use at least the source
    candle's close_time. Equality permits a fill at that next bar open.
    """

    NEXT_OPEN = "NEXT_OPEN"
    AVAILABLE_AT = "AVAILABLE_AT"


class BacktestConfig(BaseModel):
    """Only unexpired signals from the same IST date may enter.

    Without sessions, start_time and end_time bound candle labels inclusively,
    positions may span dates, and intrabar exits retain the bar's label.
    Scheduled runs require complete bars through square_off and report exits
    at the bar close, when the full OHLC is observable.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str = Field(min_length=1)
    start_time: datetime
    end_time: datetime
    signal_timing: SignalTiming = SignalTiming.NEXT_OPEN
    missed_entry_policy: MissedEntryPolicy = MissedEntryPolicy.CANCEL
    guard_previous_zero_volume: bool = False
    sessions: tuple[BacktestSession, ...] | None = Field(default=None, min_length=1)

    initial_capital: Decimal = Field(gt=0)
    quantity: int | None = Field(default=None, gt=0)
    economics: Economics | None = None

    brokerage_per_order: Decimal = Field(
        default=Decimal("0"),
        ge=0,
    )
    slippage_bps: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        lt=Decimal("10000"),
        allow_inf_nan=False,
    )

    @field_validator("slippage_bps")
    @classmethod
    def validate_sell_multiplier(cls, value: Decimal) -> Decimal:
        if value / Decimal("10000") >= 1:
            raise ValueError("Slippage would round the sell price to zero")
        return value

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

        if self.economics is None:
            if self.quantity is None:
                raise ValueError("Legacy simulation requires quantity")
        else:
            if not self.sessions:
                raise ValueError("Economic simulation requires complete scheduled sessions")
            if self.quantity is not None or self.brokerage_per_order:
                raise ValueError("Use only the supplied sizing policy and cost schedule")
            if "slippage_bps" not in self.model_fields_set:
                raise ValueError("Supply explicit slippage for economic simulation")
            if self.instrument_id != self.economics.contracts.instrument.instrument_id:
                raise ValueError("Economic contract differs from backtest instrument")
            for session in self.sessions:
                self.economics.contracts.resolve(session.start)
                self.economics.costs.resolve(session.start)

        dates = set()
        for session in self.sessions or ():
            day = session.start.astimezone(IST).date()
            if day in dates:
                raise ValueError("Duplicate IST session date")
            dates.add(day)
            if session.start < self.start_time or session.square_off > self.end_time:
                raise ValueError("Session outside backtest window")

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
    accounting: TradeAccounting | None = None

    @property
    def realized_gross_r(self) -> Decimal | None:
        return self.accounting.realized_r(self.gross_pnl) if self.accounting else None

    @property
    def realized_net_r(self) -> Decimal | None:
        return self.accounting.realized_r(self.net_pnl) if self.accounting else None

    @property
    def realized_planned_basis_r(self) -> Decimal | None:
        if self.accounting is None:
            return None
        return ratio(self.net_pnl, self.accounting.risk.plan.price_risk_amount)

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

        if self.accounting is not None:
            self.accounting.validate_trade(self)
            expected_net = difference(self.gross_pnl, self.charges)
        else:
            expected_net = self.gross_pnl - self.charges

        if self.net_pnl != expected_net:
            raise ValueError("Net P&L must equal gross P&L minus charges")

        return self


class BacktestResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str
    initial_capital: Decimal
    final_capital: Decimal

    trades: tuple[BacktestTrade, ...]
    economics: Economics | None = None
    zero_volume_closes: tuple[datetime, ...] = ()
    zero_volume_exposure_closes: tuple[datetime, ...] = ()
    missed_entry_policy: MissedEntryPolicy | None = None
    guard_previous_zero_volume: bool | None = None
    # None distinguishes historical results without execution evidence.
    submitted_signals: tuple[TradeSignal, ...] | None = None
    signal_events: tuple[SignalEvent, ...] = ()
    signal_timing: SignalTiming | None = None

    total_gross_pnl: Decimal
    total_charges: Decimal
    total_net_pnl: Decimal

    max_drawdown_pct: Decimal

    @model_validator(mode="after")
    def reconcile_execution(self):
        if self.economics is not None:
            reconcile_account(self)
        elif any(trade.accounting is not None for trade in self.trades):
            raise ValueError("Missing economic configuration")
        if self.submitted_signals is not None:
            if self.signal_timing is None:
                raise ValueError("Signal ledger requires timing semantics")
            if any(s.instrument_id != self.instrument_id for s in self.submitted_signals):
                raise ValueError("Ledger instrument does not match result")
            reconcile(
                self.submitted_signals, self.signal_events, self.trades,
                self.signal_timing == SignalTiming.AVAILABLE_AT,
            )
        elif self.signal_events:
            raise ValueError("Signal ledger requires submitted signals")
        return self

    @property
    def terminal_events(self) -> tuple[SignalEvent, ...]:
        return tuple(event for event in self.signal_events if event.terminal)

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
