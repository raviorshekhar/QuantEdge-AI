"""Offline manual decisions. Never infer an executable book from last trades."""

from datetime import datetime, timedelta
from decimal import localcontext
from pathlib import Path

from quantedge.backtesting.accounting import plan_entry
from quantedge.backtesting.models import BacktestConfig, ExitReason
from quantedge.backtesting.orb_research import validate_orb_config
from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.instruments.specifications import IST
from quantedge.market_data.depth import Depth, decode_depth
from quantedge.paper_trading.journal import Batch, Journal, JournalConflict, encode
from quantedge.paper_trading.replay import PaperReplay, dump, utc
from quantedge.risk.calculations import _exact_context
from quantedge.risk.pricing import is_tick_aligned


class ManualReplay(PaperReplay):
    """One approved opportunity. All times supplied by the offline event driver."""

    journal_key = "manual-v1"

    @classmethod
    def create(cls, path: Path, config: BacktestConfig, *, max_age: timedelta,
               mapping: InstrumentProviderMapping | None = None):
        if not isinstance(max_age, timedelta) or max_age <= timedelta(0):
            raise ValueError("Explicit positive depth freshness window required")
        settings = dump(config)
        validated = BacktestConfig.model_validate_json(encode(settings))
        validate_orb_config(validated)
        if len(validated.sessions) != 1:
            raise ValueError("Manual replay requires one session")
        if mapping:
            cls._validate_mapping(mapping, validated)
        header = {"max_age_us": max_age // timedelta(microseconds=1),
                  "mapping": dump(mapping) if mapping else None}
        Journal(path, create=True).append(Batch(cls.journal_key, settings, [header]), expected=0)
        return cls(path)

    @staticmethod
    def _validate_mapping(mapping, config):
        day = config.sessions[0].start.astimezone(IST).date()
        if (mapping.instrument_id != config.instrument_id or mapping.provider != "UPSTOX"
                or mapping.exchange != "NSE" or mapping.segment != "NSE_FO"
                or not mapping.provider_instrument_id.startswith("NSE_FO|")
                or mapping.valid_from > day or (mapping.valid_to and day > mapping.valid_to)):
            raise ValueError("Missing applicable Upstox futures mapping")

    def _initialize(self, header):
        raw = header.events[0].get("mapping")
        self.mapping = InstrumentProviderMapping.model_validate(raw) if raw else None
        if self.mapping:
            self._validate_mapping(self.mapping, self.config)
        self.max_age = timedelta(microseconds=header.events[0]["max_age_us"])
        if self.max_age <= timedelta(0):
            raise JournalConflict("Invalid freshness configuration")
        self.acceptance_sizing = self.plan = self.book = None
        self.unresolved = False
        self.available_at = None

    def simulated_open(self, price, at):
        with self._receipt(at):
            raise ValueError("Manual replay requires executable depth")

    def advance(self, at):
        with self._receipt(at):
            pass

    def depth_frame(self, raw, response_factory, *, instrument_key: str, received_at: datetime):
        """Consume a bound, continuous-session full D5 update after external status checks."""
        at = utc(received_at)
        if not self.mapping or instrument_key != self.mapping.provider_instrument_id:
            self._quarantine(at, "DEPTH_MAPPING_MISMATCH")
        try:
            book = decode_depth(raw, response_factory, instrument_key=instrument_key,
                                instrument_id=self.config.instrument_id, received_at=at)
        except ValueError:
            self._quarantine(at, "INVALID_DEPTH")
        self.depth(book)

    def depth(self, book: Depth):
        if not isinstance(book, Depth):
            raise ValueError("Expected verified depth")
        with self._receipt(book.received_at) as at:
            if book.instrument_id != self.config.instrument_id:
                self._quarantine(at, "WRONG_INSTRUMENT")
            if self.book and self.book.exchange_at and book.exchange_at:
                if book.exchange_at < self.book.exchange_at:
                    return
                if book.exchange_at == self.book.exchange_at:
                    if self.book != book.model_copy(update={"received_at": self.book.received_at,
                                                            "provider_at": self.book.provider_at}):
                        self._quarantine(at, "CONFLICTING_DEPTH")
                    return
            if self.book and book.provider_at <= self.book.provider_at:
                if book.provider_at == self.book.provider_at and self.book != book.model_copy(
                        update={"received_at": self.book.received_at}):
                    self._quarantine(at, "CONFLICTING_DEPTH")
                return
            self._record("depth", at, "depth:" + book.provider_at.isoformat(), book=dump(book))

    def _missed(self, at):
        return at >= min(self.signal.expires_at, self.session.entry_cutoff)

    def _reduce(self, obs):
        batch = super()._reduce(obs)
        events = batch.events
        if obs["kind"] == "clock" and self.position and not self._covered():
            self._unresolved(events)
        if obs["kind"] == "outage":
            self.book = None
            if self.position:
                self.unresolved = True
        if self.signal and not self.available_at:
            self.available_at = self.at
        if self.unresolved and self.health != "HISTORY_CONFLICT":
            self.health = "UNRESOLVED"
        if obs["kind"] == "decision" and self.status == "ACCEPTED":
            try:
                self.acceptance_sizing, self.plan = self._size()
            except (ValueError, ArithmeticError):
                self._reject("ECONOMICS_UNAVAILABLE", events)
                return batch
            events.append(dict(type="ACCEPTANCE_SIZING", evidence=dump(self.acceptance_sizing),
                               plan=dump(self.plan) if self.plan else None))
            if not self.plan:
                self._reject(self.acceptance_sizing.reason, events)
        return batch

    def _size(self, quantity=None):
        cfg = self.config
        terms = cfg.economics
        if quantity is not None:
            policy = terms.sizing.model_copy(update={"fixed_quantity": quantity})
            terms = terms.model_copy(update={"sizing": policy})
        return plan_entry(terms, self.signal, self.at, cfg.initial_capital, cfg.slippage_bps,
                          terms.daily_planned_risk_cap)

    def _reject(self, reason, events):
        self.status, self.reason = "REJECTED", reason
        events.append(dict(type=self.status, reason=reason))

    def _covered(self):
        boundary = min(self.at, self.session.square_off).replace(second=0, microsecond=0)
        return bool(self.bars and self.bars[-1].close_time >= boundary)

    def _unresolved(self, events):
        if not self.unresolved:
            events.append(dict(type="UNRESOLVED_EXIT", reason="INCOMPLETE_HISTORY"))
        self.unresolved = True
        self.health = "UNRESOLVED"

    def _extra(self, obs, events):
        if obs["kind"] != "depth":
            return super()._extra(obs, events)
        book = Depth.model_validate_json(encode(obs["book"]))
        self.book = book
        if self.position and not self._covered():
            self._unresolved(events)
            return
        if not self.session.start <= book.provider_at <= self.at < self.session.square_off:
            return
        if self.position:
            self._check_depth_exit(book, events)
            return
        if self.status != "ACCEPTED" or self._missed(self.at):
            return
        if book.exchange_at is None:
            return self._reject("UNKNOWN_QUOTE_AGE", events)
        if book.exchange_at <= self.acceptance_sizing.at:
            return
        if not self._covered() or not self._valid(book, self.at):
            return self._reject("INVALID_OR_STALE_DEPTH", events)
        price, units = book.side(self.signal.direction.value == "LONG")
        if units < self.plan.quantity:
            return self._reject("INSUFFICIENT_DEPTH", events)
        try:
            size, plan = self._size(self.plan.quantity)
            if not plan or plan != self.plan:
                return self._reject(size.reason or "CHANGED_TERMS", events)
            self._fill(price, events, size, self.plan)
        except (ValueError, ArithmeticError):
            self._reject("ECONOMICS_UNAVAILABLE", events)

    def _risk_rejection(self, size, risk):
        loss = risk.estimated_loss_at_stop
        if max(loss, size.margin + risk.estimated_stop_costs) > size.equity - size.reserve:
            return "INSUFFICIENT_CAPITAL"
        if any(limit is not None and loss > limit
               for limit in (size.risk_budget, size.remaining_daily_budget)):
            return "FILLED_RISK_LIMIT"

    def _valid(self, book, at):
        tick = self.config.economics.contracts.resolve(at).tick_size
        return (book.exchange_at is not None
                and self.session.start <= book.exchange_at <= book.provider_at <= book.received_at <= at
                and at - book.exchange_at < self.max_age and at < self.session.square_off
                and is_tick_aligned(book.bid, tick) and is_tick_aligned(book.ask, tick))

    def _uses_bar(self, bar):
        # Discard the entire fill minute's OHLC. Its extremes can predate the fill.
        return not self.unresolved and bar.open_time > self.position["entry_time"]

    def _check_depth_exit(self, book, events):
        pos = self.position
        if self.unresolved:
            return
        if book.exchange_at is None:
            self.unresolved = True
            events.append(dict(type="UNRESOLVED_EXIT", reason="UNKNOWN_QUOTE_AGE"))
            return
        if book.exchange_at <= pos["entry_time"]:
            return
        long = self.signal.direction.value == "LONG"
        price, quantity = book.side(not long)
        if not self._valid(book, self.at) or quantity < pos["decision"].quantity:
            self.unresolved = True
            events.append(dict(type="UNRESOLVED_EXIT"))
            return
        if (price <= pos["stop"] if long else price >= pos["stop"]):
            self._close(price, self.at, ExitReason.STOP_LOSS, events)
        elif (price >= pos["target"] if long else price <= pos["target"]):
            self._close(pos["target"], self.at, ExitReason.TARGET, events)

    def valuation(self, at):
        at = utc(at)
        result = dict(price=None, unrealized=None, source="Unavailable", fresh=False,
                      as_of=self.book.exchange_at if self.book else None)
        if (not self.position or self.unresolved or not self.book or at < self.at
                or not self.book.exchange_at or self.book.exchange_at < self.position["entry_time"]
                or self.health == "HISTORY_CONFLICT" or not self._valid(self.book, at)):
            return result
        long = self.signal.direction.value == "LONG"
        price, units = self.book.side(not long)
        if units < self.plan.quantity:
            return result
        with localcontext(_exact_context()):
            pnl = ((price - self.position["entry_price"]) * (1 if long else -1)
                   * self.plan.quantity * self.plan.specification.point_value_per_unit)
        return dict(price=price, unrealized=pnl, source="Bid" if long else "Ask",
                    fresh=True, as_of=self.book.exchange_at)
