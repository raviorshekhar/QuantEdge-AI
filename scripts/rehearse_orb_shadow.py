"""Exercise the verified synthetic feed to ORB path without provider or paper access."""

from dataclasses import asdict
import json
from types import SimpleNamespace

from quantedge.api.demo import END, ID, MINUTE, SECOND, START, _bar, _fixture_config
from quantedge.api.observation import ObservationDesk
from quantedge.api.orb_shadow import SyntheticOrbShadow
from quantedge.market_data.live import IntradayHistory
from quantedge.market_data.observation import Observation
from quantedge.market_data.projection import MarketView


def exercise(*, delayed: bool):
    mapping = SimpleNamespace(instrument_id=ID, provider_symbol=ID, provider_instrument_id="NSE_FO|DEMO")
    now = START
    desk = ObservationDesk(mapping=mapping, start=START, end=END, cutoff=None,
                           clock=lambda: now, history=True, synthetic=True,
                           timeout=10*SECOND, pending_timeout=90*SECOND)
    shadow = SyntheticOrbShadow(desk, entry_cutoff=_fixture_config().sessions[0].entry_cutoff)
    states = []
    for count in (15, 16, 17):
        now = START + count*MINUTE + 2*SECOND
        bar = _bar(count-1)
        levels = tuple((bar.close-i, 15*i, bar.close+i, 10*i) for i in range(1, 6))
        desk.update(Observation("OBSERVING", "D5_RECEIVED", now, now, count,
                                market=MarketView(bar.close, now, levels, (bar,))))
        eligible = count - int(delayed and count == 16)
        rows = [[b.open_time.isoformat(), b.open, b.high, b.low, b.close, b.volume, 0]
                for b in map(_bar, range(eligible))]
        desk.reconcile(IntradayHistory(mapping.provider_instrument_id, "1m", now,
                                       dict(status="success", data=dict(candles=rows))))
        frame = shadow.sample()
        if shadow.sample() != frame or frame["execution_eligible"]:
            raise RuntimeError("Unexpected annotation change")
        states.append(frame["status"])
    expected = "WAITING_FOR_VERIFICATION" if delayed else "OBSERVED"
    if states != ["NO_BREAKOUT", expected, "EXPIRED"] or len(shadow.events) != (1 if delayed else 2):
        raise RuntimeError("Unexpected synthetic lifecycle")
    return dict(states=states, events=[asdict(item) for item in shadow.events])


if __name__ == "__main__":
    print(json.dumps(dict(mode="SYNTHETIC_ONLY", execution_eligible=False,
                          timely=exercise(delayed=False), delayed=exercise(delayed=True)),
                     default=str, indent=2))
