"""Private, in-memory observation projection. No trading or journal callbacks."""

from threading import Lock
from time import monotonic

from quantedge.market_data.providers.upstox import map_upstox_candles
from quantedge.strategies.orb.opening_range import calculate_opening_range
from quantedge.strategies.orb.research import first_breakout, MINUTE, WINDOW


class ObservationDesk:
    def __init__(self, *, mapping, start, end, cutoff, timeout, clock, history, synthetic=False):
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

    def _merge(self, bars, as_of):
        batch = {}
        for bar in bars:
            at = bar.open_time
            if bar.instrument_id != self.mapping.instrument_id or at.second or at.microsecond:
                raise ValueError("Invalid candle identity or grid")
            if at < self.start or bar.close_time > min(as_of, self.end):
                continue
            prior = self.bars.get(at)
            if (bar.volume is None or at in batch or
                    (prior and prior.model_dump(exclude={"open_interest"}) !=
                     bar.model_dump(exclude={"open_interest"}))):
                raise ValueError("Duplicate, incomplete or revised candle")
            batch[at] = bar
        self.bars.update(batch)
        return batch

    def reconcile(self, history):
        with self.lock:
            if (not self.history or history.instrument_key != self.mapping.provider_instrument_id
                    or history.timeframe != "1m" or not self.start <= history.requested_at <= self.clock()):
                raise ValueError("Incorrect intraday binding")
            bars = map_upstox_candles(history.response, self.mapping.instrument_id)
            batch = self._merge(bars, history.requested_at)
            expected = (min(history.requested_at, self.end) - self.start) // MINUTE
            if len(batch) == expected:
                self.verified = expected
                self.issue = None
            else:
                self.issue = "INCOMPLETE_HISTORY"

    def history_unavailable(self):
        with self.lock:
            self.issue = "HISTORY_UNAVAILABLE"

    def update(self, row):
        with self.lock:
            self.status, self.reason = row.health, row.reason
            self.received = row.received_at
            if row.health != "OBSERVING":
                self.latest = None
            elif row.market:
                trade = row.market.trade_at
                if trade and self.trade and trade < self.trade:
                    raise ValueError("Last trade clock reversed")
                self._merge(row.market.candles, row.envelope_at)
                self.last_update = monotonic()
                self.latest = row
                self.trade = trade or self.trade

    def read(self):
        with self.lock:
            now = self.clock()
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
            complete = len(bars) == expected and (not self.history or self.verified == expected)
            label = self.issue or ("REST reconciled" if self.history else "Stream only")
            if not complete:
                label += " · incomplete prefix"
            trade = market.trade_at if market else None
            depth = [dict(bid=b, bid_qty=bq, ask=a, ask_qty=aq)
                     for b, bq, a, aq in market.depth] if market else []
            data = dict(observation=True, source=("SYNTHETIC" if self.synthetic else "Upstox V3")
                        + " · Observation only · " + label,
                        contract=self.mapping.provider_symbol, now=now, depth=depth,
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
