"""Monitor one supervised five-minute trial. No transport, credentials or activation."""

from datetime import timedelta
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json

from quantedge.api.observation_guard import _require, _stamp, inspect_snapshot
from quantedge.api.reconciliation import Outcome
from quantedge.market_data.models import MarketCandle

MINUTE = timedelta(minutes=1)
MICROSECOND = timedelta(microseconds=1)


def _fingerprint(bars):
    # Keep the comparison local. Never persist candles or their fingerprints.
    # Equal Decimal prices may have different display scales after REST refresh.
    # adjusted() and the significant digits avoid rounding to a context precision.
    def price(value):
        return value.adjusted(), "".join(map(str, value.as_tuple().digits)).rstrip("0")

    digest = sha256()
    try:
        for row in bars:
            _require(type(row.get("volume")) is int)
            bar = MarketCandle.model_validate(row)
            record = [bar.instrument_id, bar.timestamp.isoformat(), bar.volume, bar.open_interest,
                      *(price(v) for v in (bar.open, bar.high, bar.low, bar.close))]
            digest.update(json.dumps(record).encode())
    except (ValueError, TypeError, AttributeError):
        raise ValueError("Invalid verified minute") from None
    return digest.digest()


class FiveMinuteReview:
    """Single supervisor reader. Record counters only, never any market payload."""

    def __init__(self, plan, mapping, *, synthetic=False):
        _require(plan.end - plan.begin == 5 * MINUTE and plan.begin.second == 0
                 and plan.begin.microsecond == 0 and plan.begin >= plan.session_start + MINUTE
                 and plan.observation_v2 and plan.history and plan.orb_cutoff is None
                 and not plan.retries and type(synthetic) is bool)
        self.plan, self.mapping, self.synthetic = plan, mapping, synthetic
        self.first = (plan.begin - plan.session_start) // MINUTE
        self.last = self.checked = self.pending = None
        self.covered = self.recovered = 0
        self.failed = self.closed = self.complete = False
        self.samples = 0
        self.first_feed = self.snapshot_at = self.last_trade = None
        self.fresh_minutes = set()
        self.prefix_size = 0
        self.prefix_digest = None
        self.check_lags = [None] * 5
        self.visibility_lags = [None] * 5

    def _check_prefix(self, bars):
        if self.prefix_size:
            _require(len(bars) >= self.prefix_size and
                     _fingerprint(bars[:self.prefix_size]) == self.prefix_digest)
        if len(bars) > self.prefix_size:
            self.prefix_size = len(bars)
            self.prefix_digest = _fingerprint(bars)

    def sample(self, snapshot, now):
        _require(not self.closed and not self.failed)
        self.failed = True
        result = inspect_snapshot(snapshot, plan=self.plan, mapping=self.mapping,
                                  synthetic=self.synthetic, now=now)
        if self.last is not None:
            _require(self.last <= now and now-self.last < timedelta(seconds=self.plan.timeout_seconds))
        at = _stamp(snapshot["now"])
        _require(self.snapshot_at is None or at >= self.snapshot_at)
        self.snapshot_at = at
        self.last = now
        if result["status"] == "SYNCING":
            _require(self.samples == 0 and result["history_outcome"] is None)
        else:
            self.samples += 1
            self.first_feed = self.first_feed or at
            health = snapshot["health"]
            if health["trade_stale"] is False:
                trade = _stamp(health["last_trade"])
                _require(self.plan.session_start <= trade <= at and
                         (self.last_trade is None or trade >= self.last_trade))
                try:
                    price = Decimal(health["price"])
                except (TypeError, InvalidOperation):
                    raise ValueError("Invalid last trade") from None
                _require(price.is_finite() and price > 0)
                if now - trade < timedelta(seconds=self.plan.timeout_seconds) and trade >= self.plan.begin:
                    self.fresh_minutes.add((trade-self.plan.begin)//MINUTE)
                self.last_trade = trade
        self.complete = result["history_complete"]
        check = snapshot["reconciliation"]
        if check["outcome"] is None:
            _require(self.checked is None)
        else:
            checked = _stamp(check["checked_at"])
            self._check_prefix(snapshot["series"]["1m"])
            if checked != self.checked:
                _require(self.checked is None or checked > self.checked)
                _require(check["expected"] == self.first + self.covered)
                close = self.plan.begin + self.covered * MINUTE
                delay = timedelta(milliseconds=getattr(self.plan, "history_delay_ms", 0))
                # checked_at is the local check time. Dispatch still needs recorder review.
                _require(checked >= close + delay)
                if self.pending:
                    _require(checked < self.pending and result["verified_minutes"] >= self.first + self.covered - 1)
                    self.recovered += 1
                    self.visibility_lags[self.covered-1] = (now - (close - MINUTE)) // MICROSECOND
                self.pending = (_stamp(check["pending_deadline"])
                                if check["outcome"] == Outcome.PENDING else None)
                self.check_lags[self.covered] = (checked - close) // MICROSECOND
                if not self.pending:
                    self.visibility_lags[self.covered] = (now - close) // MICROSECOND
                self.checked = checked
                self.covered += 1
            else:
                _require(check["expected"] == self.first + self.covered - 1
                         and (check["outcome"] == Outcome.PENDING) == bool(self.pending))
        self.failed = False
        return result

    def finish(self, *, stopped_at, clean_shutdown):
        """Require separately witnessed transport shutdown within the approved window."""
        _require(not self.closed)
        self.closed = True
        passed = bool(not self.failed and clean_shutdown is True and self.last is not None
                      and self.last <= stopped_at <= self.plan.end
                      and self.plan.end-self.last < timedelta(seconds=self.plan.timeout_seconds)
                      and self.covered == 5 and self.complete and not self.pending
                      and len(self.fresh_minutes) == 5)
        return dict(synthetic=self.synthetic, fresh_trade_minutes=len(self.fresh_minutes),
                    first_feed_at=self.first_feed.isoformat() if self.first_feed else None,
                    observed_ms=(self.snapshot_at-self.first_feed)//timedelta(milliseconds=1)
                    if self.first_feed else 0, checked_minutes=self.covered, recovered=self.recovered,
                    # Indexed by scheduled minute close. Neither is provider publication time.
                    history_check_lag_us=list(self.check_lags),
                    first_verified_seen_lag_us=list(self.visibility_lags),
                    unresolved=self.pending is not None, passed=passed,
                    longer_review_candidate=passed and not self.synthetic,
                    connectivity_authorized=False, execution_eligible=False)
