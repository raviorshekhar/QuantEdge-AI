"""Single-session offline paper workflow. A quote never authorizes a fill."""

from contextlib import contextmanager
from copy import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path
from types import MappingProxyType

from quantedge.backtesting.accounting import (
    InvalidGeometry, entry_within_levels, execution_price, plan_entry, risk_at_fill, side_for,
)
from quantedge.backtesting.engine import BacktestEngine
from quantedge.backtesting.models import BacktestConfig, ExitReason
from quantedge.backtesting.orb_research import validate_orb_config
from quantedge.market_data.live import FeedHealth, FeedSnapshot
from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.journal import Batch, Journal, JournalConflict, encode
from quantedge.paper_trading.lifecycle import SignalExpiredError, SignalLifecycle
from quantedge.paper_trading.models import SignalDecisionType
from quantedge.risk.calculations import _exact_context
from quantedge.risk.pricing import is_tick_aligned
from quantedge.strategies.orb.opening_range import calculate_opening_range
from quantedge.strategies.orb.research import WINDOW, first_breakout


def utc(at: datetime):
    if at.utcoffset() is None:
        raise ValueError("Timezone required")
    return at.astimezone(timezone.utc)


def dump(model):
    return model.model_dump(mode="json", round_trip=True)


class PaperReplay:
    """One explicitly created simulation per file. Rebuild before accepting input."""

    journal_key = "paper-v1"

    @classmethod
    def create(cls, path: Path, config: BacktestConfig):
        validate_orb_config(config)
        if len(config.sessions) != 1:
            raise ValueError("Exactly one paper session required")
        if config.sessions[0].entry_cutoff <= config.sessions[0].start + WINDOW + timedelta(minutes=1):
            raise ValueError("No eligible ORB entry window")
        settings = dump(config)
        BacktestConfig.model_validate_json(encode(settings))
        journal = Journal(path, create=True)
        journal.append(Batch(cls.journal_key, settings, []), expected=0)
        return cls(path)

    def __init__(self, path: Path):
        self._journal = Journal(path)
        batches = self._journal.initial_batches
        if not batches or batches[0].key != self.journal_key:
            raise JournalConflict("Unknown paper session")
        self.config = BacktestConfig.model_validate_json(encode(batches[0].observation))
        validate_orb_config(self.config)
        self.session, = self.config.sessions
        self.bars = ()
        self.signal = self.position = self.trade = self.opening = None
        self.status = self.reason = ""
        self.health = "OFFLINE"
        self.price = self.last_trade = None
        self.at = self.session.start
        self._seen = {}
        self._initialize(batches[0])
        for batch in batches[1:]:
            if batch.key in self._seen or self._reduce(batch.observation) != batch:
                raise JournalConflict("Divergent paper history")
            self._seen[batch.key] = batch.observation

    def recovered_events(self) -> list[dict]:
        """Read the validated recovery prefix only. Reject a subsequently advanced instance."""
        batches = self._journal.initial_batches
        if not self.matches_history(batches):
            raise JournalConflict("Recover the current journal before reporting")
        return [dict(at=b.observation["at"], type=e["type"], reason=e.get("reason"))
                for b in batches[1:] for e in b.events]

    def matches_history(self, batches):
        """An old controller must not reset or display a different active journal."""
        return (len(batches) == 1 + len(self._seen)
                and batches[0] == self._journal.initial_batches[0]
                and all(self._seen.get(b.key) == b.observation for b in batches[1:]))

    def _initialize(self, header):
        pass

    def _record(self, kind, at, key, **fields):
        obs = dict(kind=kind, at=utc(at).isoformat(), key=key, **fields)
        if key in self._seen:
            if self._seen[key] != obs:
                raise JournalConflict("Conflicting observation")
            return
        # Components are immutable or replaced wholesale. Publish only after commit.
        candidate = copy(self)
        batch = candidate._reduce(obs)
        if not self._journal.append(batch, expected=len(self._seen) + 1):
            raise JournalConflict("Concurrent writer, reload")
        self.__dict__.update(candidate.__dict__)
        self._seen[key] = obs

    @contextmanager
    def _receipt(self, instant):
        """Even malformed or duplicate inputs consume observable replay time."""
        at = utc(instant)
        if self.health == "HISTORY_CONFLICT":
            raise JournalConflict("Session quarantined")
        try:
            yield at
        finally:
            if at > self.at:
                self._record("clock", at, f"clock:{at.isoformat()}")

    def _quarantine(self, at, reason):
        self._record("outage", max(at, self.at), "halt", reason="HISTORY_CONFLICT",
                     cause=reason)
        raise JournalConflict("Session quarantined")

    def observe(self, snapshot: FeedSnapshot, received: datetime):
        """Consume explicitly replayed V3 snapshots. Never fill from last price."""
        with self._receipt(received) as at:
            self._observe(snapshot, at)

    def _observe(self, snapshot, at):
        if snapshot.instrument_id != self.config.instrument_id:
            raise ValueError("Wrong instrument")
        if not snapshot.fresh and snapshot.health != FeedHealth.CLOSED:
            if snapshot.health == FeedHealth.HALTED:
                cause = snapshot.reason if snapshot.reason in {
                    "REVISED_BAR", "CONFLICTING_BAR", "WRONG_INSTRUMENT", "INVALID_FRAME",
                    "INVALID_HISTORY", "INVALID_BAR", "CONFLICTING_QUOTE",
                    "VERIFY_EXPIRY_STATUS", "INVALID_HISTORY_BINDING",
                } else "PROVIDER_HALT"
                self._record("outage", max(at, self.at), "halt",
                             reason="HISTORY_CONFLICT", cause=cause)
                return
            self._record("outage", at, f"outage:{at.isoformat()}:{snapshot.health.value}",
                         reason=snapshot.health.value)
            return
        prefix = snapshot.candles
        if prefix[:len(self.bars)] != self.bars:
            self._quarantine(at, "REVISED_BAR")
        quote = snapshot.quote
        minute = timedelta(minutes=1)
        expected = max(0, (min(at, self.session.square_off) - self.session.start) // minute)
        if (not snapshot.reconciled_at or snapshot.reconciled_at > at
                or len(prefix) < expected or at < self.session.start
                or snapshot.reconciled_at < self.session.start + expected * minute
                or (snapshot.health == FeedHealth.CLOSED and at < self.session.square_off)
                or (snapshot.fresh and (not quote or quote.received_at > at))
                or (prefix and prefix[-1].close_time > at)):
            raise ValueError("Unconfirmed feed prefix")
        if quote and snapshot.fresh:
            if not (self.session.start <= quote.traded_at <= quote.provider_at <= quote.received_at <= at
                    and quote.price.is_finite() and quote.price > 0):
                raise ValueError("Invalid quote")
            if self.last_trade and quote.traded_at < datetime.fromisoformat(self.last_trade):
                raise ValueError("Quote reversal")
            stamp = utc(quote.traded_at).isoformat()
            key = f"quote:{stamp}"
            previous = self._seen.get(key)
            if previous and Decimal(previous["price"]) != quote.price:
                self._quarantine(at, "CONFLICTING_QUOTE")
        for bar in prefix[len(self.bars):expected]:
            self.completed(bar, at)
        if quote and snapshot.fresh:
            if previous:
                return
            self._record("quote", at, key, price=str(quote.price), traded=stamp,
                         provider=utc(quote.provider_at).isoformat(),
                         received=utc(quote.received_at).isoformat())

    def completed(self, bar: MarketCandle, received: datetime):
        """Explicitly supplied confirmed offline observations, in receipt order."""
        with self._receipt(received) as at:
            self._completed(bar, at)

    def _completed(self, bar, at):
        key = "bar:" + bar.open_time.isoformat()
        if key in self._seen:
            if MarketCandle.model_validate(self._seen[key]["bar"]) != bar:
                self._quarantine(at, "REVISED_BAR")
            return
        if (self.position and self.position["entry_time"] == bar.open_time
                and self.position["entry_reference"] != bar.open):
            self._quarantine(at, "OPEN_MISMATCH")
        self._record("bar", at, key, bar=dump(bar))

    def invalidate(self, at: datetime):
        """Only prospective cancellation. Never undo an existing fill."""
        with self._receipt(at):
            self._record("invalidate", at, "invalidation")

    def decide(self, decision: SignalDecisionType, at: datetime, *, reason=None):
        with self._receipt(at) as at:
            self._decide(decision, at, reason)

    def _decide(self, decision, at, reason):
        if self.status == "PENDING" and at >= self.signal.expires_at:
            raise SignalExpiredError("Signal expired")
        if reason is not None and reason not in {"manual", "test", "risk", "liquidity", "data"}:
            raise ValueError("Unsupported decision reason code")
        self._record("decision", at, "decision", decision=SignalDecisionType(decision).value,
                     reason=reason)

    def simulated_open(self, price: Decimal, at: datetime):
        """A separately recorded open at the decision instant, never a later LTP."""
        with self._receipt(at):
            if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
                raise ValueError("Positive Decimal open required")
            self._record("open", at, "open", price=str(price))

    def _reduce(self, obs):
        at = datetime.fromisoformat(obs["at"])
        if self.health == "HISTORY_CONFLICT":
            raise JournalConflict("Session quarantined")
        if at < self.at:
            raise ValueError("Receipt time reversal")
        self.at = at
        kind, events = obs["kind"], []
        with localcontext(_exact_context()):
            if kind == "bar":
                self._bar(MarketCandle.model_validate(obs["bar"]), events)
            elif kind == "clock":
                pass  # The terminal timing check below consumes this observation.
            elif kind == "invalidate":
                if self.status not in ("PENDING", "ACCEPTED"):
                    raise ValueError("No actionable signal")
                if at < self.signal.expires_at:
                    self.status, self.reason = "INVALIDATED", "EXPLICIT_INVALIDATION"
                    events.append(dict(type=self.status, signal_id=self.signal.signal_id))
            elif kind == "decision":
                if self.status != "PENDING":
                    raise ValueError("No pending proposal")
                lifecycle = SignalLifecycle()
                lifecycle.register_signal(self.signal)
                choice = lifecycle.decide(self.signal.signal_id, SignalDecisionType(obs["decision"]),
                                          at, obs["reason"])
                self.status = "ACCEPTED" if choice.decision == SignalDecisionType.ACCEPT else "REJECTED"
                self.reason = choice.reason or ""
                events.append(dict(type=self.status, reason=self.reason, signal_id=self.signal.signal_id))
            elif kind == "open":
                if self.status != "ACCEPTED":
                    raise ValueError("No manual acceptance")
                if at == self.signal.generated_at:
                    self._enter(Decimal(obs["price"]), events)
            elif kind == "outage":
                self.health = obs["reason"]
                self.price = None
                events.append(dict(type="SUSPENDED", exposed=self.position is not None))
                if self.status in ("PENDING", "ACCEPTED"):
                    self.status, self.reason = "CANCELLED", "DATA_OUTAGE"
                    events.append(dict(type=self.status, reason=self.reason))
            elif kind == "quote":
                self.price, self.last_trade = Decimal(obs["price"]), obs["traded"]
                self.health = "RECORDED"
            else:
                self._extra(obs, events)
            if self.status in ("PENDING", "ACCEPTED") and self._missed(at):
                self.status = "EXPIRED" if at >= self.signal.expires_at else "CANCELLED"
                self.reason = "EXPIRY" if self.status == "EXPIRED" else "MISSED_OPEN"
                events.append(dict(type=self.status, reason=self.reason))
        return Batch(obs["key"], obs, events)

    def _extra(self, obs, events):
        raise JournalConflict("Unknown input")

    def _missed(self, at):
        return at > self.signal.generated_at

    def _bar(self, bar, events):
        expected = self.bars[-1].close_time if self.bars else self.session.start
        if (bar.instrument_id != self.config.instrument_id or bar.open_time != expected
                or bar.close_time > min(self.at, self.session.square_off) or bar.volume is None):
            raise ValueError("Require contiguous confirmed session minutes")
        spec = self.config.economics.contracts.resolve(expected)
        if not all(is_tick_aligned(v, spec.tick_size) for v in (bar.open, bar.high, bar.low, bar.close)):
            raise ValueError("Off-grid candle")
        self.bars += (bar,)
        self.health = "REPLAY"
        self.price = None
        if not bar.volume:
            events.append(dict(type="ZERO_VOLUME", exposed=self.position is not None))
        if self.position and self._uses_bar(bar):
            pos = self.position
            if pos["entry_time"] == bar.open_time and pos["entry_reference"] != bar.open:
                raise JournalConflict("Fill and recorded open disagree")
            exit_data = BacktestEngine.check_exit(pos, bar)
            if not exit_data and bar.close_time == self.session.square_off:
                exit_data = bar.close, ExitReason.SESSION_END
            if exit_data:
                price, reason = exit_data
                self._close(price, bar.close_time, reason, events)
        if bar.close_time == self.session.start + WINDOW:
            self.opening = calculate_opening_range(
                list(self.bars), instrument_id=bar.instrument_id, start=self.session.start,
                end=bar.close_time, as_of=self.at,
            )
        if not self.signal and self.opening and bar.close_time < self.session.entry_cutoff:
            self.signal = first_breakout(
                list(self.bars), instrument_id=bar.instrument_id, start=self.session.start,
                entry_cutoff=self.session.entry_cutoff, as_of=bar.close_time,
            )
            if self.signal:
                self.status = "PENDING"
                events.append(dict(type="PROPOSED", signal=dump(self.signal)))

    def _uses_bar(self, bar):
        return True

    def _close(self, price, at, reason, events):
        pos = self.position
        self.trade = BacktestEngine.close_trade(pos, price, at, reason, self.config)
        if self.trade.accounting.entry_costs != pos["entry_costs"]:
            raise JournalConflict("Opening charges changed")
        self.position = None
        events.extend([dict(type="EXIT_ORDER", trade_id=self.trade.trade_id, reason=reason.value),
                       dict(type="EXIT_FILL", trade=dump(self.trade))])

    def _enter(self, price, events):
        cfg, signal = self.config, self.signal
        terms, bps = cfg.economics, cfg.slippage_bps
        size, plan = plan_entry(terms, signal, self.at, cfg.initial_capital, bps,
                                terms.daily_planned_risk_cap)
        self._fill(price, events, size, plan)

    def _fill(self, price, events, size, plan):
        cfg, signal = self.config, self.signal
        terms, bps = cfg.economics, cfg.slippage_bps
        events.append(dict(type="SIZING", evidence=dump(size)))
        reason = size.reason
        if plan:
            tick = plan.specification.tick_size
            if not is_tick_aligned(price, tick):
                raise ValueError("Off-grid entry")
            fill = execution_price(price, signal.direction, True, bps, tick)
            if not entry_within_levels(signal, price, fill):
                reason = "INVALID_GAP"
            else:
                try:
                    risk = risk_at_fill(terms, plan, self.at, fill, bps)
                    reason = self._risk_rejection(size, risk)
                except InvalidGeometry:
                    reason = "INVALID_ROUNDED_GEOMETRY"
        if reason:
            self.status, self.reason = "REJECTED", reason
            events.append(dict(type=self.status, reason=reason))
            return
        trade_id = "paper:" + signal.signal_id
        self.status = "FILLED"
        entry_costs = terms.costs.calculate(
            at=self.at, side=side_for(signal.direction, True),
            turnover=fill * size.quantity * plan.specification.point_value_per_unit,
        )
        self.position = MappingProxyType(dict(
            trade_id=trade_id, signal=signal, decision=size, risk=risk, entry_costs=entry_costs,
            entry_time=self.at, entry_price=fill, entry_reference=price,
            stop=risk.effective_stop, target=risk.effective_target,
        ))
        events.extend([dict(type="ENTRY_ORDER", trade_id=trade_id, quantity=size.quantity),
                       dict(type="ENTRY_FILL", trade_id=trade_id, risk=dump(risk),
                            charges=dump(entry_costs))])


    def _risk_rejection(self, size, risk):
        return None
