"""Synthetic five minutes through the observation worker and V2 supervisor, no socket."""
from decimal import Decimal
import json
from threading import Event
from types import SimpleNamespace as NS

from quantedge.api.demo import ID, MINUTE, SECOND, START, _bar
from quantedge.api.observation import ObservationDesk
from quantedge.api.observation_trial import FiveMinuteReview
from quantedge.api.observation_v2 import serialize
from quantedge.api.observe import observe
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.observation import Observation
from quantedge.market_data.projection import MarketView


def rehearse(omitted=(1,), *, clean_stop=True):
    # Fixture settings have no connection authority and cannot produce an eligible trial.
    begin = START + 15*MINUTE
    plan = NS(session_start=START, begin=begin, end=begin+5*MINUTE, observation_v2=True,
              history=True, history_delay_ms=2000, history_pending_timeout_ms=82000,
              timeout_seconds=10, retries=0, orb_cutoff=None)
    mapping = NS(instrument_id=ID, provider_instrument_id="NSE_FO|DEMO", provider_symbol=ID)
    now = begin
    checks, requests = [], []
    desk = ObservationDesk(mapping=mapping, start=START, end=plan.end, cutoff=None, clock=lambda: now,
                           history=True, synthetic=True, timeout=plan.timeout_seconds*SECOND,
                           pending_timeout=plan.history_pending_timeout_ms*SECOND/1000, record=checks.append)
    review = FiveMinuteReview(plan, mapping, synthetic=True)
    bars = tuple(_bar(i) for i in range(20))

    def feed(_):
        nonlocal now
        for i in range(300):
            now = begin + i*SECOND
            bar = bars[14+i//60]
            price = Decimal(bar.close)
            levels = tuple((price-j, 10, price+j, 10) for j in range(1, 6))
            view = MarketView(price, now, levels, (bar,))
            yield Observation("OBSERVING", "D5_RECEIVED", now, now, i+1, market=view)
            review.sample(json.loads(serialize(desk.read())), now)
        now = plan.end
        yield Observation("CLOSED", "END_OF_WINDOW", now)

    def get(_):
        index = (now-begin)//MINUTE
        requests.append(index)
        rows = [[b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, 0]
                for b in bars[:15+index-int(index in omitted)]]
        return IntradayHistory(mapping.provider_instrument_id, "1m", now,
                               dict(status="success", data=dict(candles=rows)))

    revoked = Event()
    observe(plan, desk, NS(run=feed), NS(revoke=revoked.set), Event(), lambda: now, history=get)
    if requests != list(range(5)) or len(checks) != 5 or review.samples != 300 or now != plan.end:
        raise RuntimeError("Incomplete synthetic trial")
    return review.finish(stopped_at=now, clean_shutdown=clean_stop and revoked.is_set())


if __name__ == "__main__":
    for gaps in [(), (1,), (0, 1, 2, 3), (4,)]:
        report = rehearse(gaps)
        if report["passed"] != (4 not in gaps) or report["longer_review_candidate"]:
            raise SystemExit("Unexpected trial result")
        print(json.dumps(report))
