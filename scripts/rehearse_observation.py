"""Rehearse only in-memory synthetic events. No endpoints, plans or credentials."""

from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import json
from threading import Event
from types import SimpleNamespace as NS

from quantedge.api.dashboard import _serialize
from quantedge.api.observation import ObservationDesk
from quantedge.api.observe import observe
from quantedge.instruments.provider_mapping import InstrumentProviderMapping
from quantedge.market_data.depth import decode_depth
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.observation import Observer


# All constants below describe a synthetic fixture, never a provider schedule or policy.
START = datetime(2026, 11, 18, 3, 45, tzinfo=timezone.utc)
MINUTE = timedelta(minutes=1)
MS = timedelta(milliseconds=1)
TIMEOUT = 3000 * MS
KEY = "NSE_FO|REHEARSAL"
MAPPING = InstrumentProviderMapping(
    mapping_id="synthetic", instrument_id="fixture", provider="UPSTOX",
    provider_instrument_id=KEY, provider_symbol="SYNTHETIC", exchange="NSE",
    segment="NSE_FO", valid_from=START.date(),
)


class _SyntheticMessage:
    """Fake decoded V3 fields, including a current trade and no exchange book time."""

    def ParseFromString(self, raw):
        kind, stamp = raw.split()
        self.currentTs = int(stamp)
        self.type = {b"status": 2, b"snapshot": 0, b"update": 1}[kind]
        self.marketInfo = NS(segmentStatus={"NSE_FO": 2}, expiringIndexStatus={},
                             preOpenSessionStatus={}, casMarketStatus={})
        levels = [NS(bidP=100-i, askP=101+i, bidQ=i+1, askQ=i+2) for i in range(5)]
        market = NS(marketLevel=NS(bidAskQuote=levels), ltpc=NS(ltp=100, ltt=self.currentTs))
        market.marketOHLC = NS(ohlc=[NS(interval="I1", ts=int(START.timestamp())*1000,
                                       open=100, high=102, low=99, close=101, vol=20)])
        full = NS(HasField=lambda k: k == "marketFF", marketFF=market)
        self.feeds = {} if self.type == 2 else {KEY: NS(requestMode=1, fullFeed=full)}

    def HasField(self, key):
        return key == "marketInfo" and self.type == 2


def _require(condition, check):
    if not condition:
        raise RuntimeError("Synthetic rehearsal failed at " + check)


def scenario(fault=None):
    """Run the real observer, worker, desk and display mapper on a boundary crossing."""
    if fault not in (None, "gap", "timeout", "duplicate", "deadline"):
        raise ValueError("Unknown fixture")
    boundary = START + 2 * MINUTE
    now = boundary - 100 * MS
    plan = NS(begin=now, session_start=START, end=boundary+MINUTE, retries=0, history=True)
    checks, requests, samples = [], [], []
    args = dict(start=START, end=plan.end, clock=lambda: now, timeout=TIMEOUT, mapping=MAPPING)
    desk = ObservationDesk(**args, cutoff=None, history=True, synthetic=True, record=checks.append)
    observer = Observer(**args, response_factory=_SyntheticMessage)

    def sample():
        view = json.loads(_serialize(desk.read()))
        h = view["health"]
        _require(h["quote_age"] == "UNKNOWN" and h["execution_eligible"] is False
                 and not h["fresh"] and not view["signals"] and not view["position"]
                 and not view["trades"], "observation isolation")
        return h["status"], len(view["depth"]), view["reconciliation"]["complete"]

    def fetch(_transport):
        nonlocal now
        at = now
        requests.append(at)
        now += 200 * MS
        rows = [[(START + i * MINUTE).isoformat(), 100, 102, 99, 101, 20, 0] for i in (1, 0)]
        if len(requests) == 2:
            if fault == "gap":
                rows.pop()  # stream already has this minute
            if fault == "timeout":
                raise TimeoutError
            if fault == "duplicate":
                rows.append(rows[0])
            if fault == "deadline":
                now = plan.end
        return IntradayHistory(KEY, "1m", at, dict(status="success", data=dict(candles=rows)))

    def events():
        nonlocal now
        for kind in ("status", "snapshot", "update", "update"):
            stamp = (now - datetime(1970, 1, 1, tzinfo=timezone.utc)) // MS
            raw = f"{kind} {stamp}".encode()
            if kind == "update":
                book = decode_depth(raw, _SyntheticMessage, instrument_key=KEY,
                                    instrument_id=MAPPING.instrument_id, received_at=now)
                if book.exchange_at is not None:
                    raise ValueError("Unexpected exchange timestamp")
            yield "binary", raw
            if kind == "update":
                samples.append(sample())
        # No fresh book at equality, even with intervening heartbeats.
        now = requests[-1] + TIMEOUT - MS
        yield "heartbeat", None
        samples.append(sample())
        now += MS
        yield "heartbeat", None

    wire = NS(instrument_key=KEY, observe=lambda: nullcontext(events()),
              revoked=False)
    wire.revoke = lambda: setattr(wire, "revoked", True)
    observe(plan, desk, observer, wire, Event(), lambda: now, history=fetch)
    end = sample()
    _require(wire.revoked and len(requests) == 2, "bounded requests and revocation")
    _require(checks and checks[0].expected == checks[0].rest_eligible == 1
             and checks[0].not_closed == 1 and checks[0].outcome == "VERIFIED",
             "request-start cutoff")
    _require(samples[:1] == [("OBSERVING", 5, False)], "pending next minute")
    expected = {
        None: ("VERIFIED", "STALE"), "gap": ("INCOMPLETE_HISTORY", "HALTED"),
        "timeout": ("HISTORY_TIMEOUT", "HALTED"), "duplicate": ("DUPLICATE_MINUTE", "HALTED"),
        "deadline": (None, "CLOSED"),
    }
    outcome, status = expected[fault]
    _require(end[:2] == (status, 0), "withdrawal")
    if outcome is None:
        _require(len(checks) == 1 and not end[2], "deadline discard")
    else:
        _require(len(checks) == 2 and checks[-1].outcome == outcome, "history outcome")
    if fault is None:
        _require(samples[1:] == [("OBSERVING", 5, True)] * 2, "complete before stale")
    elif fault == "gap":
        _require(checks[-1].merged == 2 and checks[-1].missing == 1
                 and checks[-1].first_missing == START and not end[2], "masked gap")
    return dict(case=fault or "boundary", status=status, checks=[c.fields() for c in checks],
                quote_age="UNKNOWN", execution_eligible=False)


if __name__ == "__main__":
    cases = [scenario(case) for case in (None, "gap", "duplicate", "timeout", "deadline")]
    print(json.dumps(dict(mode="SYNTHETIC_ONLY", live_authorized=False, cases=cases), indent=2))
