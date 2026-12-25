"""Single-writer research annotations on the synthetic observation fixture only."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal

from quantedge.api.demo import END, ID, START
from quantedge.api.observation import ObservationDesk
from quantedge.api.observation_v2 import _verified_bars
from quantedge.api.reconciliation import Outcome
from quantedge.strategies.orb.research import MINUTE, WINDOW, first_breakout


@dataclass(frozen=True, slots=True)
class Annotation:
    signal_id: str
    direction: str
    entry: Decimal
    stop: Decimal
    target: Decimal
    generated_at: datetime
    expires_at: datetime
    first_seen_at: datetime
    event_at: datetime
    state: str
    reason: str
    checked_at: datetime

    def arrival_timing(self) -> dict:
        """Timing at first visibility, unchanged by later lifecycle events.

        checked_at belongs to the complete prefix used to issue this annotation.
        It is a local reconciliation timestamp, never a provider publication time.
        """
        return dict(
            verification_lag_us=(self.checked_at - self.generated_at) // timedelta.resolution,
            visibility_lag_us=(self.first_seen_at - self.generated_at) // timedelta.resolution,
            remaining_at_visibility_us=max(
                0, (self.expires_at - self.first_seen_at) // timedelta.resolution),
            expired_on_arrival=self.first_seen_at >= self.expires_at,
        )


class SyntheticOrbShadow:
    """Read a synthetic desk without changing it. No journal, order or fill interface."""

    def __init__(self, desk: ObservationDesk, *, entry_cutoff: datetime):
        self._desk = desk
        self._check_source()
        if (entry_cutoff.utcoffset() is None or entry_cutoff.second or entry_cutoff.microsecond
                or not START + WINDOW + MINUTE < entry_cutoff <= END):
            raise ValueError("Invalid synthetic entry cutoff")
        self._cutoff = entry_cutoff
        self._last_at = None
        self._events = ()

    def _check_source(self):
        desk = self._desk
        if (desk.synthetic is not True or desk.history is not True or desk.cutoff is not None
                or desk.mapping.instrument_id != ID or desk.mapping.provider_instrument_id != "NSE_FO|DEMO"
                or desk.start != START or desk.end != END):
            raise ValueError("Requires the isolated synthetic observation fixture")

    @property
    def events(self) -> tuple[Annotation, ...]:
        return self._events

    def sample(self) -> dict:
        self._check_source()
        data = self._desk.read()
        health, check, now = data["health"], data["reconciliation"], data["now"]
        if (data["observation"] is not True or not data["source"].startswith("SYNTHETIC · ")
                or health["execution_eligible"] is not False or health["quote_age"] != "UNKNOWN"
                or self._last_at and now < self._last_at):
            raise ValueError("Invalid synthetic mode or clock")
        self._last_at = now
        frame = dict(mode="SYNTHETIC_SHADOW", at=now, execution_eligible=False, current=None)

        # Expiry is a clock event even if the next independent batch is unavailable.
        if self.events and self.events[-1].state == "OBSERVED" and now >= self.events[-1].expires_at:
            self._events += (replace(self.events[-1], event_at=now, state="EXPIRED",
                                     reason="LIFETIME_ELAPSED"),)
        if health["status"] != "OBSERVING" or health["market"] != "NORMAL_OPEN":
            return dict(frame, status=health["status"])
        if health["trade_stale"] or health["price"] is None:
            return dict(frame, status="STALE_TRADE")
        if check.get("outcome") != Outcome.VERIFIED or check["complete"] is not True:
            return dict(frame, status="WAITING_FOR_VERIFICATION")

        bars = _verified_bars(data, check)
        if not bars or now < START + WINDOW:
            return dict(frame, status="BUILDING_RANGE")
        checked = datetime.fromisoformat(check["checked_at"])
        if (bars[0].instrument_id != ID or bars[0].open_time != START
                or not bars[-1].close_time <= checked <= now):
            raise ValueError("Inconsistent synthetic prefix")
        signal = first_breakout(bars, instrument_id=ID, start=START,
                                entry_cutoff=self._cutoff, as_of=now)
        if signal is None:
            return dict(frame, status="NO_BREAKOUT")
        if not self.events:
            expired = now >= signal.expires_at
            self._events = (Annotation(
                signal.signal_id, signal.direction.value, signal.suggested_entry,
                signal.suggested_stop_loss, signal.suggested_target, signal.generated_at,
                signal.expires_at, now, now, "EXPIRED" if expired else "OBSERVED",
                "EXPIRED_ON_ARRIVAL" if expired else "VERIFIED_CLOSE", checked_at=checked),)
        event = self.events[-1]
        if signal.signal_id != event.signal_id:
            raise ValueError("First breakout changed within the synthetic session")
        return dict(frame, status=event.state, current=event if event.state == "OBSERVED" else None)
