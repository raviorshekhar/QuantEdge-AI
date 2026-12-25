"""Supervised observation. Validating a plan never opens a network connection."""

import argparse
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from getpass import getpass, GetPassWarning
from hashlib import sha256
import json
from pathlib import Path
import sys
from threading import Event, Thread
from time import monotonic
import warnings

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, model_validator

from quantedge.api.monitor import serve_local
from quantedge.api.observation import ObservationDesk
from quantedge.api.reconciliation import Outcome, private_recorder
from quantedge.market_data.observation import Observation, Observer
from quantedge.market_data.observation_contract import verify_contract, verify_nse_row
from quantedge.market_data.providers.network import (
    HistoryWindowElapsed, InvalidIntradayPayload, build_transport, fetch_intraday,
)
from quantedge.strategies.orb.research import MINUTE, WINDOW


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)
    contract: dict
    session_start: AwareDatetime
    session_end: AwareDatetime
    begin: AwareDatetime
    end: AwareDatetime
    token_expiry: AwareDatetime
    orb_cutoff: AwareDatetime | None
    host: str = Field(pattern=r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.upstox\.com$")
    timeout_seconds: float = Field(gt=0)
    clock_tolerance_ms: float = Field(gt=0)
    max_bytes: int = Field(gt=0)
    retries: int = Field(ge=0)
    retry_seconds: float = Field(gt=0)
    history: bool
    # Omission preserves existing plans. Positive offsets need a newly approved digest.
    history_delay_ms: int = Field(default=0, ge=0, lt=60_000)
    observation_v2: bool = False
    history_pending_timeout_ms: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_window(self):
        start, end = self.session_start, self.session_end
        if not start <= self.begin < self.end <= end or self.end > self.token_expiry:
            raise ValueError("Invalid observation window")
        if self.host in {"xyz.upstox.com", "fixture.upstox.com"}:
            raise ValueError("Example hosts are not permitted")
        if start.date() != end.date() or any(
            d.utcoffset() != timedelta(hours=5, minutes=30)
            for d in (start, self.begin, self.end, end)
        ) or any(t.second or t.microsecond for t in (start, end)):
            raise ValueError("Specify one IST session on minute boundaries")
        if self.history_delay_ms:
            minute = max(1, (self.begin - start) // MINUTE)
            first = start + minute * MINUTE + timedelta(milliseconds=self.history_delay_ms)
            if not self.history or first >= self.end:
                raise ValueError("No eligible delayed intraday check in this window")
        if self.observation_v2 and (not self.history or self.orb_cutoff is not None):
            raise ValueError("Read-only V2 requires verified history and disabled annotations")
        budget = self.history_pending_timeout_ms
        if budget is not None:
            if not self.history or self.orb_cutoff is not None or self.retries:
                raise ValueError("Pending policy requires a single read-only observation with history")
            # One GET per minute. Leave room for the next scheduled check.
            if not 60_000 + self.history_delay_ms < budget < (self.end - self.begin) // timedelta(milliseconds=1):
                raise ValueError("Pending deadline must allow another check within the observation duration")
        cutoff = self.orb_cutoff
        if cutoff and (not start + WINDOW + MINUTE < cutoff <= end or cutoff.second
                       or cutoff.microsecond or cutoff.utcoffset() != start.utcoffset()):
            raise ValueError("Invalid research cutoff")
        return self


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate fields")
    return dict(pairs)


def load_plan(path):
    raw = path.read_bytes()
    json.loads(raw, object_pairs_hook=_unique)
    plan = Plan.model_validate_json(raw)
    mapping = verify_contract(plan.contract, plan.session_start.date())
    if plan.observation_v2:
        verify_nse_row(plan.contract)
    return plan, mapping, sha256(raw).hexdigest()


def observe(plan, desk, observer, transport, stop, clock, history=None):
    """One worker owns the transport. REST opt-in is limited to once per minute."""
    last = None
    delay = timedelta(milliseconds=getattr(plan, "history_delay_ms", 0))
    try:
        for attempt in range(plan.retries + 1):
            if stop.is_set() or not plan.begin <= clock() < plan.end:
                return
            for row in observer.run(transport):
                if stop.is_set() or not plan.begin <= clock() < plan.end:
                    return
                desk.update(row)
                if desk.expired(clock()):
                    return
                if not plan.history or not row.market:
                    continue
                started = clock()
                if stop.is_set() or not plan.begin <= started < plan.end:
                    return
                # Keep processing D5 without sleeping or spending the single GET early.
                minute, elapsed = divmod(started - plan.session_start, MINUTE)
                if minute > 0 and elapsed >= delay and (last is None or minute > last):
                    last = minute
                    failure = None
                    try:
                        if history is None:
                            boundary = plan.session_start + minute * MINUTE
                            response = fetch_intraday(
                                transport, window=(boundary + delay, min(boundary + MINUTE, plan.end)))
                        else:
                            response = history(transport)
                    except HistoryWindowElapsed:
                        # Dispatch crossed a boundary. No GET was sent.
                        continue
                    except PermissionError:
                        failure = Outcome.DENIED
                    except InvalidIntradayPayload:
                        failure = Outcome.INVALID
                    except TimeoutError:
                        failure = Outcome.TIMEOUT
                    except ConnectionError:
                        failure = Outcome.UNAVAILABLE
                    if stop.is_set() or not plan.begin <= clock() < plan.end:
                        return
                    if failure is None:
                        result = desk.reconcile(response)
                    else:
                        result = desk.history_unavailable(started, failure)
                        if failure == Outcome.DENIED:
                            raise PermissionError("History authorization ended")
                    # Never rely on browser polling or a substring in a translated display label.
                    if result.outcome not in (Outcome.VERIFIED, Outcome.PENDING):
                        desk.update(Observation("HALTED", result.outcome.value, clock()))
                        return
            if row.health not in ("DISCONNECTED", "STALE") or attempt == plan.retries:
                return
            if stop.wait(plan.retry_seconds):
                return
    except PermissionError:
        desk.update(Observation("AUTH_REQUIRED", "AUTHORIZATION_ENDED", clock()))
    except Exception:
        desk.update(Observation("HALTED", "INVALID_OR_CONFLICTING_DATA", clock()))
    finally:
        transport.revoke()


def launch(plan, mapping, response_factory, token):
    def clock():
        return datetime.now(timezone.utc)

    now = clock()
    if not plan.begin <= now < plan.end:
        raise ValueError("Outside approved time")
    origin = monotonic()
    deadline = origin + (plan.end - now).total_seconds()
    stop = Event()

    desk = None

    def guarded_clock():
        current = clock()
        tick = monotonic()
        drift = (current - now).total_seconds() - (tick - origin)
        if (stop.is_set() or tick >= deadline or not plan.begin <= current < plan.end
                or abs(drift) * 1000 >= plan.clock_tolerance_ms
                or (desk is not None and desk.must_stop(current))):
            stop.set()
            raise PermissionError("Observation window or clock guard failed")
        return current

    def finished():
        try:
            guarded_clock()
        except PermissionError:
            return True
        return False

    timeout = timedelta(seconds=plan.timeout_seconds)
    transport = build_transport(
        instrument_key=mapping.provider_instrument_id, allowed_host=plan.host,
        timeout=timeout, clock=guarded_clock, token=token, expires_at=plan.end,
        max_bytes=plan.max_bytes, allow_history=plan.history)
    args = dict(mapping=mapping, start=plan.session_start, end=plan.end, timeout=timeout, clock=clock)
    observer = Observer(**args, response_factory=response_factory)
    evidence = (private_recorder(Path.home() / ".quantedge" / "reconciliation")
                if plan.history else nullcontext(None))
    try:
        with evidence as record:
            budget = getattr(plan, "history_pending_timeout_ms", None)
            desk = ObservationDesk(**args, history=plan.history, cutoff=plan.orb_cutoff, record=record,
                                   pending_timeout=timedelta(milliseconds=budget) if budget else None)
            worker = Thread(target=observe, args=(plan, desk, observer, transport, stop, clock), daemon=True)
            try:
                serve_local(desk.read, 0, private=True, start=worker.start, finished=finished,
                            observation_v2=getattr(plan, "observation_v2", False))
            finally:
                stop.set()
                current = clock()
                if desk.must_stop(current):
                    transport.revoke()
                    desk.expired(current)
    finally:
        transport.revoke()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--connect-approved", metavar="APPROVED_PLAN_SHA256")
    args = parser.parse_args()
    try:
        plan, mapping, digest = load_plan(args.plan)
    except Exception:
        parser.error("Invalid plan, contract or source evidence. Check the observation runbook.")
    if args.connect_approved is None:
        print("Offline validation only.", mapping.instrument_id, "Plan SHA256", digest)
        return
    if args.connect_approved != digest or not sys.stdin.isatty():
        parser.error("Require the approved plan digest and interactive terminal")
    if not plan.begin <= datetime.now(timezone.utc) < plan.end:
        parser.error("Outside approved observation window")
    try:
        from MarketDataFeed_pb2 import FeedResponse
        import websockets.client  # fail before prompting if the isolated runtime is incomplete
    except ImportError:
        parser.error("Missing generated schema or isolated dependencies")
    if input("Type OBSERVE to confirm separate approval for this exact plan: ") != "OBSERVE":
        parser.error("Cancelled")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            token = SecretStr(getpass("Read-only Upstox Analytics Token (hidden): "))
        launch(plan, mapping, FeedResponse, token)
    except Exception:
        parser.error("Observation stopped. Verify the plan, dependencies and local runtime.")


if __name__ == "__main__":
    main()
