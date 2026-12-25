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


def exercise(*, delayed: bool, recovery_unavailable: bool = False):
    if recovery_unavailable and not delayed:
        raise ValueError("Missing recovery requires a pending minute")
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
        if recovery_unavailable and count == 17:
            desk.history_unavailable(now)
        else:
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
    final = "HALTED" if recovery_unavailable else "EXPIRED"
    event_count = 0 if recovery_unavailable else (1 if delayed else 2)
    if states != ["NO_BREAKOUT", expected, final] or len(shadow.events) != event_count:
        raise RuntimeError("Unexpected synthetic lifecycle")
    return dict(states=states, events=[asdict(item) for item in shadow.events],
                history_outcome=desk.last_check.outcome,
                timing=shadow.events[0].arrival_timing() if shadow.events else None)


def rehearsal():
    """Count scenarios, not distinct market signals or trading opportunities."""
    cases = dict(timely=exercise(delayed=False), delayed=exercise(delayed=True),
                 unresolved=exercise(delayed=True, recovery_unavailable=True))
    measured = [case["timing"] for case in cases.values() if case["timing"] is not None]
    expired = sum(item["expired_on_arrival"] for item in measured)
    coverage = dict(scenarios=len(cases), observed_before_expiry=len(measured) - expired,
                    expired_on_arrival=expired, unverified=len(cases) - len(measured))
    return dict(mode="SYNTHETIC_ONLY", execution_eligible=False, coverage=coverage, **cases)


if __name__ == "__main__":
    print(json.dumps(rehearsal(), default=str, indent=2))
