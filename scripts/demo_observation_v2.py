"""Synthetic V2 observation exercise only. No account, token or provider transport."""
from decimal import Decimal
from time import monotonic
from types import SimpleNamespace

from quantedge.api.demo import END, ID, MINUTE, SECOND, START, _bar
from quantedge.api.monitor import serve_local
from quantedge.api.observation import ObservationDesk
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.observation import Observation
from quantedge.market_data.projection import MarketView


def fixture(stage, tick=0):
    """Recreate independent demo snapshots from synthetic minutes only."""
    if stage not in ("pending", "verified", "stale", "overdue"):
        raise ValueError("Invalid fixture stage")
    mapping = SimpleNamespace(instrument_id=ID, provider_symbol=ID, provider_instrument_id="NSE_FO|DEMO")
    count = 60 + int(stage == "verified")
    at = START + count*MINUTE + 2*SECOND
    desk = ObservationDesk(mapping=mapping, start=START, end=END, clock=lambda: at,
                           cutoff=None, history=True, synthetic=True, timeout=10*SECOND,
                           pending_timeout=90*SECOND)
    bars = tuple(_bar(i) for i in range(count))
    price = bars[-1].close + Decimal("0.25")*(tick % 4)
    levels = tuple((price-i, 15*i, price+i, 10*i) for i in range(1, 6))
    market = MarketView(price, at, levels, (bars[-1],))
    desk.update(Observation("OBSERVING", "D5_RECEIVED", at, at, 1, market=market))
    rows = [[b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, 0]
            for b in (bars if stage == "verified" else bars[:-1])]
    desk.reconcile(IntradayHistory(mapping.provider_instrument_id, "1m", at,
                                   dict(status="success", data=dict(candles=rows))))
    if stage == "overdue":
        at += 88*SECOND
    if stage == "stale":
        at += 10*SECOND
    return desk.read()


if __name__ == "__main__":
    origin = monotonic()

    def read():
        tick = int(monotonic()-origin)
        stage = ("pending", "verified", "stale", "overdue")[(tick//8) % 4]
        return fixture(stage, tick)

    serve_local(read, 0, private=True, observation_v2=True)
