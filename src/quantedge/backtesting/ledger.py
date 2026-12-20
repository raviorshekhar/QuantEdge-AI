"""Simulation events are independent of paper-trade acceptance decisions."""

from collections import deque
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from quantedge.paper_trading.models import TradeSignal
from quantedge.risk.sizing import SizingDecision

IST = ZoneInfo("Asia/Kolkata")

if TYPE_CHECKING:
    from quantedge.backtesting.models import BacktestTrade


class MissedEntryPolicy(StrEnum):
    CANCEL = "CANCEL"
    RETRY = "RETRY"


class SignalDisposition(StrEnum):
    SUBMITTED = "SUBMITTED"
    BLOCKED = "BLOCKED"
    INVALIDATED = "INVALIDATED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    IGNORED = "IGNORED"
    UNRESOLVED = "UNRESOLVED"


class SignalReason(StrEnum):
    RECEIVED = "RECEIVED"
    CALLER_INVALIDATION = "CALLER_INVALIDATION"
    PREVIOUS_ZERO_VOLUME = "PREVIOUS_ZERO_VOLUME"
    OUTSIDE_WINDOW = "OUTSIDE_WINDOW"
    OUTSIDE_SESSION = "OUTSIDE_SESSION"
    EXPIRED = "EXPIRED"
    ENTRY_CUTOFF = "ENTRY_CUTOFF"
    SESSION_LIMIT = "SESSION_LIMIT"
    POSITION_OPEN = "POSITION_OPEN"
    FINAL_BAR = "FINAL_BAR"
    CONFLICT = "CONFLICT"
    INVALID_QUANTITY = "INVALID_QUANTITY"
    INSUFFICIENT_MARGIN = "INSUFFICIENT_MARGIN"
    INSUFFICIENT_CAPITAL = "INSUFFICIENT_CAPITAL"
    RISK_BUDGET_EXCEEDED = "RISK_BUDGET_EXCEEDED"
    DAILY_RISK_LIMIT = "DAILY_RISK_LIMIT"
    INVALID_ROUNDED_GEOMETRY = "INVALID_ROUNDED_GEOMETRY"
    INVALID_GAP = "INVALID_GAP"
    ENTRY_FILLED = "ENTRY_FILLED"
    END_OF_DATA = "END_OF_DATA"


ENTRY_BLOCKERS = {
    SignalReason.POSITION_OPEN, SignalReason.CONFLICT, SignalReason.PREVIOUS_ZERO_VOLUME,
}


REASONS = {
    SignalDisposition.INVALIDATED: {SignalReason.CALLER_INVALIDATION},
    SignalDisposition.SUBMITTED: {SignalReason.RECEIVED},
    SignalDisposition.BLOCKED: {
        *ENTRY_BLOCKERS, SignalReason.FINAL_BAR,
    },
    SignalDisposition.IGNORED: {
        SignalReason.OUTSIDE_SESSION, SignalReason.OUTSIDE_WINDOW,
        *ENTRY_BLOCKERS, SignalReason.ENTRY_CUTOFF, SignalReason.SESSION_LIMIT,
    },
    SignalDisposition.FILLED: {SignalReason.ENTRY_FILLED},
    SignalDisposition.REJECTED: {
        SignalReason.INVALID_GAP, SignalReason.INVALID_QUANTITY,
        SignalReason.INSUFFICIENT_MARGIN, SignalReason.INSUFFICIENT_CAPITAL,
        SignalReason.RISK_BUDGET_EXCEEDED, SignalReason.DAILY_RISK_LIMIT,
        SignalReason.INVALID_ROUNDED_GEOMETRY,
    },
    SignalDisposition.EXPIRED: {SignalReason.EXPIRED},
    SignalDisposition.UNRESOLVED: {SignalReason.END_OF_DATA},
}


class SignalEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    signal_id: str
    at: AwareDatetime
    disposition: SignalDisposition
    reason: SignalReason
    trade_id: str | None = None
    sizing_rejection: SizingDecision | None = None
    attempted_price: Decimal | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_detail(self):
        executed = self.disposition == SignalDisposition.FILLED
        attempted = executed or self.reason in (
            SignalReason.INVALID_GAP, SignalReason.INVALID_ROUNDED_GEOMETRY,
        )
        if executed != (self.trade_id is not None):
            raise ValueError("Only fills must have a trade ID")
        if attempted != (self.attempted_price is not None):
            raise ValueError("Only attempted entries must have a price")
        if self.disposition == SignalDisposition.REJECTED and not attempted:
            if (
                self.sizing_rejection is None or self.sizing_rejection.reason != self.reason
                or self.sizing_rejection.at != self.at
            ):
                raise ValueError("Missing or mismatched sizing rejection")
        elif self.sizing_rejection is not None:
            raise ValueError("Unexpected sizing rejection")
        if self.reason not in REASONS[self.disposition]:
            raise ValueError("Inconsistent disposition and reason")
        return self

    @property
    def terminal(self) -> bool:
        return self.disposition not in (SignalDisposition.SUBMITTED, SignalDisposition.BLOCKED)


def reconcile(
    signals: tuple[TradeSignal, ...],
    events: tuple[SignalEvent, ...],
    trades: tuple["BacktestTrade", ...],
    allow_equal: bool,
) -> None:
    """Check conservation in both directions, including signals with no trade."""
    expected = {s.signal_id: s for s in signals}
    by_id = {t.trade_id: t for t in trades}
    if len(expected) != len(signals) or len(by_id) != len(trades):
        raise ValueError("Duplicate signal or trade identity")
    submitted = set()
    finished = set()
    last = None
    for event in events:
        key = event.signal_id
        if last is not None and event.at < last:
            raise ValueError("Nonchronological signal ledger")
        last = event.at
        if key not in expected or key in finished:
            raise ValueError("Unknown or already terminal signal")
        signal = expected[key]
        if event.disposition == SignalDisposition.SUBMITTED:
            if key in submitted or event.at != signal.generated_at:
                raise ValueError("Incorrect signal submission")
            submitted.add(key)
        elif key not in submitted:
            raise ValueError("Event before signal submission")
        if event.disposition == SignalDisposition.EXPIRED and event.at != signal.expires_at:
            raise ValueError("Incorrect expiration time")
        if event.disposition in (
            SignalDisposition.FILLED, SignalDisposition.REJECTED, SignalDisposition.BLOCKED,
        ):
            if (not allow_equal and event.at == signal.generated_at) or event.at >= signal.expires_at:
                raise ValueError("Entry decision outside signal validity")
        if event.terminal:
            finished.add(key)
        if event.disposition == SignalDisposition.FILLED:
            trade = by_id.pop(event.trade_id, None)
            if (
                trade is None or trade.signal_id != key
                or trade.instrument_id != signal.instrument_id
                or trade.direction != signal.direction
                or trade.entry_time != event.at
                or trade.entry_price != event.attempted_price
            ):
                raise ValueError("Signal fill does not match trade")
    if finished != expected.keys() or by_id:
        raise ValueError("Missing terminal event or unmatched trade")


class ExecutionLedger:
    """Mutable only during one replay. Report deadlines at their actual instant."""

    def __init__(self, signals, config, sessions, invalidations):
        self.missed_entry_policy = config.missed_entry_policy
        if invalidations.keys() - {s.signal_id for s in signals}:
            raise ValueError("Invalidation references an unknown signal")
        self.signals = tuple(signals)
        self.events: list[SignalEvent] = []
        self.pending: dict[str, TradeSignal] = {}
        self.deadlines = {}
        self.waiting = deque()
        for signal in signals:
            start = signal.generated_at
            invalid_at = None
            if signal.signal_id in invalidations:
                value = invalidations[signal.signal_id]
                if not isinstance(value, datetime) or value.utcoffset() is None:
                    raise ValueError("Invalidation requires a timezone-aware datetime")
                invalid_at = value.astimezone(timezone.utc)
                if invalid_at < start:
                    raise ValueError("Invalidation cannot precede signal generation")
            self.record(signal, start, SignalDisposition.SUBMITTED, SignalReason.RECEIVED)
            day = start.astimezone(IST).date()
            session = sessions.get(day)
            if not config.start_time <= start <= config.end_time:
                self.record(signal, start, SignalDisposition.IGNORED, SignalReason.OUTSIDE_WINDOW)
                continue
            if sessions and (not session or not session.start <= start < session.square_off):
                self.record(signal, start, SignalDisposition.IGNORED, SignalReason.OUTSIDE_SESSION)
                continue
            if session and start >= session.entry_cutoff:
                self.record(signal, start, SignalDisposition.IGNORED, SignalReason.ENTRY_CUTOFF)
                continue

            deadlines = [(signal.expires_at, SignalDisposition.EXPIRED, SignalReason.EXPIRED)]
            if invalid_at is not None:
                deadlines.append((invalid_at, SignalDisposition.INVALIDATED,
                                  SignalReason.CALLER_INVALIDATION))
            if session:
                deadlines.append((session.entry_cutoff, SignalDisposition.IGNORED,
                                  SignalReason.ENTRY_CUTOFF))
            else:
                midnight = datetime.combine(day + timedelta(days=1), time.min, IST)
                deadlines.append((midnight.astimezone(timezone.utc), SignalDisposition.IGNORED,
                                  SignalReason.OUTSIDE_SESSION))
            self.waiting.append(signal)
            self.deadlines[signal.signal_id] = min(deadlines, key=lambda d: d[0])

    def record(self, signal, at, disposition, reason, **details):
        event = SignalEvent(signal_id=signal.signal_id, at=at, disposition=disposition,
                            reason=reason, **details)
        self.events.append(event)
        if event.terminal:
            self.pending.pop(signal.signal_id, None)

    def advance(self, now):
        while self.waiting and self.waiting[0].generated_at <= now:
            signal = self.waiting.popleft()
            self.pending[signal.signal_id] = signal
        for signal in tuple(self.pending.values()):
            deadline = self.deadlines[signal.signal_id]
            if deadline[0] <= now:
                self.record(signal, *deadline)

    def select(self, now, allow_equal, blocker):
        self.advance(now)
        candidate = None
        for signal in tuple(self.pending.values()):
            if signal.generated_at > now or (signal.generated_at == now and not allow_equal):
                break
            if blocker is None and candidate is None:
                candidate = signal
                continue
            reason = blocker or SignalReason.CONFLICT
            cancel = (
                reason == SignalReason.SESSION_LIMIT
                or (reason in ENTRY_BLOCKERS and self.missed_entry_policy == MissedEntryPolicy.CANCEL)
            )
            disposition = SignalDisposition.IGNORED if cancel else SignalDisposition.BLOCKED
            self.record(signal, now, disposition, reason)
        return candidate

    def finish(self, horizon):
        self.advance(horizon)
        for signal in (*self.pending.values(), *self.waiting):
            self.record(signal, max(horizon, signal.generated_at),
                        SignalDisposition.UNRESOLVED, SignalReason.END_OF_DATA)
        return tuple(sorted(self.events, key=lambda event: event.at))
