"""Private, in-memory observation projection. No trading or journal callbacks."""

from datetime import datetime, timedelta
from threading import Lock
from time import monotonic

from quantedge.api.reconciliation import HistoryCheck, Outcome
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.providers.upstox import map_upstox_candles
from quantedge.strategies.orb.opening_range import calculate_opening_range
from quantedge.strategies.orb.research import first_breakout, MINUTE, WINDOW


class _InvalidMinute(ValueError):
    def __init__(self, outcome, at):
        super().__init__(outcome.value)
        self.outcome, self.at = outcome, at


class ObservationDesk:
    def __init__(self, *, mapping, start, end, cutoff, timeout, clock, history, synthetic=False,
                 record=None, pending_timeout: timedelta | None = None):
        if pending_timeout is not None and (not history or not isinstance(pending_timeout, timedelta)
                                            or pending_timeout <= timedelta(0)):
            raise ValueError("Pending coverage requires history and a positive deadline")
        self.pending_timeout = pending_timeout
        self.stream_minutes = set()
        self.pending = None
        self.terminal = False
        self.watch_deadline = None
        self.mapping, self.start, self.end = mapping, start, end
        self.clock, self.timeout, self.cutoff = clock, timeout, cutoff
        self.history, self.synthetic = history, synthetic
        self.lock = Lock()
        self.status, self.reason = "SYNCING", "WAITING_FOR_STATUS"
        self.latest = self.received = self.trade = None
        self.last_update = None
        self.bars = {}
        self.verified = 0
        self.issue = None
        self.last_check = None
        self.record = record

    def _merge(self, bars, as_of):
        batch = {}
        for bar in bars:
            at = bar.open_time
            if bar.instrument_id != self.mapping.instrument_id or at.second or at.microsecond:
                raise _InvalidMinute(Outcome.OFF_GRID, at)
            if at < self.start or bar.close_time > min(as_of, self.end):
                continue
            prior = self.bars.get(at)
            if at in batch:
                raise _InvalidMinute(Outcome.DUPLICATE, at)
            if bar.volume is None:
                raise _InvalidMinute(Outcome.NO_VOLUME, at)
            if prior and prior.model_dump(exclude={"open_interest"}) != bar.model_dump(exclude={"open_interest"}):
                raise _InvalidMinute(Outcome.REVISION, at)
            batch[at] = bar
        self.bars.update(batch)
        return batch

    def _expired(self, now):
        # Called under the desk lock, including by the supervisor during silence.
        if self.terminal:
            return True
        if self.pending and now >= self.pending.pending_deadline:
            self._finish(HistoryCheck(
                Outcome.OVERDUE, None, now, merged=len(self.bars),
                pending_open=self.pending.pending_open, pending_deadline=self.pending.pending_deadline,
                verified_through=self.pending.verified_through))
            return True
        return False

    def must_stop(self, now):
        # The independent transport guard cannot wait for disk I/O under the lock.
        limit = self.watch_deadline
        return self.terminal or (limit is not None and now >= limit)

    def expired(self, now):
        with self.lock:
            return self._expired(now)

    def _halt(self, reason):
        self.terminal = True
        self.latest = None
        self.status, self.reason = "HALTED", reason

    def _finish(self, result):
        # Persist before publishing. A failed batch must never inherit a prior verification.
        self.verified = 0
        self.issue = Outcome.WRITE_FAILED.value
        self.last_check = None
        if result.outcome == Outcome.PENDING and self.watch_deadline is None:
            self.watch_deadline = result.pending_deadline
        if self.record:
            try:
                self.record(result)
            except (OSError, ValueError):
                self.last_check = HistoryCheck(Outcome.WRITE_FAILED, result.requested_at,
                                               result.checked_at, merged=len(self.bars))
                self._halt(self.issue)
                raise RuntimeError("Evidence write failed") from None
        successful = result.outcome in (Outcome.VERIFIED, Outcome.PENDING)
        # A slow durable write must not clear a deadline that elapsed during fsync.
        if successful and self.pending and self._expired(self.clock()):
            return self.last_check
        self.last_check = result
        self.pending = result if result.outcome == Outcome.PENDING else None
        if self.pending and self._expired(self.clock()):
            return self.last_check
        self.watch_deadline = self.pending.pending_deadline if self.pending else None
        if self.pending_timeout and not successful:
            self._halt(result.outcome.value)
        if result.outcome == Outcome.VERIFIED:
            self.verified = result.expected
            self.issue = None
        else:
            self.issue = result.outcome.value
        return result

    def reconcile(self, history):
        with self.lock:
            checked = self.clock()
            if self._expired(checked):
                return self.last_check
            at = history.requested_at if isinstance(history, IntradayHistory) else None
            if (not self.history or at is None or history.instrument_key != self.mapping.provider_instrument_id
                    or history.timeframe != "1m" or not isinstance(at, datetime)
                    or at.utcoffset() is None or not self.start <= at <= checked
                    or (self.pending_timeout and self.last_check and self.last_check.requested_at
                        and at < self.last_check.requested_at)):
                self._finish(HistoryCheck(Outcome.BINDING, None, checked, merged=len(self.bars)))
                raise ValueError("Incorrect intraday binding")
            expected = (min(at, self.end) - self.start) // MINUTE
            try:
                bars = map_upstox_candles(history.response, self.mapping.instrument_id)
                batch = self._merge(bars, at)
            except _InvalidMinute as exc:
                self._finish(HistoryCheck(exc.outcome, at, checked, expected,
                                          merged=len(self.bars), offending_open=exc.at))
                raise
            except (ValueError, TypeError, ArithmeticError, AttributeError):
                self._finish(HistoryCheck(Outcome.INVALID, at, checked, expected, merged=len(self.bars)))
                raise ValueError("Invalid history payload") from None

            # Only this response can prove coverage. A stream candle cannot fill a REST gap.
            required = (self.start + i * MINUTE for i in range(expected))
            gaps = [minute for minute in required if minute not in batch]
            outside = sum(not self.start <= b.open_time < self.end for b in bars)
            outcome = Outcome.INCOMPLETE if gaps else Outcome.VERIFIED
            through = self.start + expected * MINUTE
            pending_open = deadline = None
            if (self.pending_timeout and gaps == [through - MINUTE]
                    and gaps[0] in self.stream_minutes and self.verified < expected):
                pending_open = gaps[0]
                deadline = through + self.pending_timeout
                outcome = Outcome.OVERDUE if checked >= deadline else Outcome.PENDING
            # A late response cannot clear an older outstanding deadline.
            if self.pending_timeout and self._expired(self.clock()):
                return self.last_check
            return self._finish(HistoryCheck(
                outcome, at, checked, expected,
                pending_open=pending_open, pending_deadline=deadline,
                verified_through=(gaps[0] if gaps else through) if self.start in batch else None,
                sent_at=history.sent_at, headers_at=history.headers_at, body_at=history.body_at,
                elapsed_us=history.elapsed_us, server_date=history.server_date,
                cache_age_seconds=history.cache_age_seconds,
                rest_eligible=len(batch), merged=len(self.bars), missing=len(gaps),
                first_missing=gaps[0] if gaps else None, last_missing=gaps[-1] if gaps else None,
                latest_rest_open=max(batch, default=None), outside_session=outside,
                not_closed=len(bars) - len(batch) - outside))

    def history_unavailable(self, at=None, outcome=Outcome.UNAVAILABLE):
        with self.lock:
            now = self.clock()
            if self._expired(now):
                return self.last_check
            return self._finish(HistoryCheck(outcome, at, now, merged=len(self.bars)))

    def update(self, row):
        with self.lock:
            if self.terminal or (self.pending and self._expired(self.clock())):
                return
            self.status, self.reason = row.health, row.reason
            self.received = row.received_at
            if row.health != "OBSERVING":
                self.latest = None
            elif row.market:
                trade = row.market.trade_at
                if trade and self.trade and trade < self.trade:
                    raise ValueError("Last trade clock reversed")
                batch = self._merge(row.market.candles, row.envelope_at)
                if self.pending_timeout:
                    self.stream_minutes.update(batch)
                self.last_update = monotonic()
                self.latest = row
                self.trade = trade or self.trade

    def read(self):
        with self.lock:
            now = self.clock()
            self._expired(now)
            row = self.latest
            status, reason = self.status, self.reason
            elapsed = monotonic() - self.last_update if row else None
            if now >= self.end:
                status, reason = "CLOSED", "END_OF_WINDOW"
            elif row and (now < row.received_at or now - row.envelope_at >= self.timeout
                          or elapsed >= self.timeout.total_seconds()):
                status, reason = "STALE", "UPDATE_TIMEOUT"
            market = row.market if row and status == "OBSERVING" else None
            bars = [self.bars[t] for t in sorted(self.bars)]
            expected = (min(now, self.end) - self.start) // MINUTE
            complete = (not self.issue and len(bars) == expected and
                        (not self.history or (self.last_check is not None and self.verified == expected)))
            label = "Stream only"
            if self.history:
                label = self.issue or ("REST reconciled" if complete else "REST pending")
            if not complete:
                label += " · incomplete prefix"
            trade = market.trade_at if market else None
            depth = [dict(bid=b, bid_qty=bq, ask=a, ask_qty=aq)
                     for b, bq, a, aq in market.depth] if market else []
            data = dict(observation=True, source=("SYNTHETIC" if self.synthetic else "Upstox V3")
                        + " · Observation only · " + label,
                        contract=self.mapping.provider_symbol, now=now, depth=depth,
                        reconciliation=dict(self.last_check.fields() if self.last_check else {},
                                            current_expected=expected, current_merged=len(bars),
                                            complete=bool(self.history and complete)) if self.history else None,
                        bid=depth[0]["bid"] if depth else None, ask=depth[0]["ask"] if depth else None,
                        recovery=reason, candles=[b.model_dump() for b in bars],
                        health=dict(status=status, last_received=self.received, last_trade=trade,
                                    price=market.price if trade else None, fresh=False,
                                    trade_stale=not trade or now - trade >= self.timeout,
                                    envelope=row.envelope_at if row else None,
                                    update_age_ms=int(elapsed*1000) if row else None,
                                    envelope_age_ms=int((now-row.envelope_at).total_seconds()*1000) if row else None,
                                    trade_age_ms=int((now-trade).total_seconds()*1000) if trade else None,
                                    market="NORMAL_OPEN" if market else "UNCONFIRMED",
                                    quote_age="UNKNOWN", execution_eligible=False))
            if not complete or not market or self.issue or now < self.start + WINDOW:
                return data
            args = dict(instrument_id=self.mapping.instrument_id, start=self.start, as_of=now)
            try:
                opening = calculate_opening_range(bars, end=self.start+WINDOW, **args)
                data["opening_range"] = dict(high=opening.high, low=opening.low)
                if self.cutoff:
                    signal = first_breakout(bars, entry_cutoff=self.cutoff, **args)
                    if signal:
                        data["signals"] = [dict(signal_id=str(signal.signal_id),
                            direction=signal.direction.value, status="OBSERVED",
                            reason="Research only · no execution", generated=signal.generated_at,
                            expires=signal.expires_at, entry=signal.suggested_entry,
                            stop=signal.suggested_stop_loss, target=signal.suggested_target)]
            except ValueError:
                data["source"] += " · ORB unavailable"
            return data
