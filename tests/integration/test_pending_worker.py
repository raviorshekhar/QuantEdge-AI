"""End-to-end synthetic worker checks. No provider access."""
from dataclasses import replace
from threading import Event
from types import SimpleNamespace

from quantedge.api import observe
from quantedge.api.demo import START, END, MINUTE, SECOND
from quantedge.api.observation import ObservationDesk
from quantedge.api.reconciliation import Outcome
from test_observation_workspace import AT, MAPPING, history, update


def test_original_cadence_catches_up_without_additional_gets():
    now = [AT]
    checks, gets = [], []
    plan = SimpleNamespace(begin=AT, end=END, session_start=START, retries=0,
                           history=True, history_delay_ms=2000)
    desk = ObservationDesk(mapping=MAPPING, start=START, end=END, clock=lambda: now[0],
                           timeout=10*SECOND, cutoff=None, history=True, record=checks.append,
                           pending_timeout=90*SECOND, synthetic=True)
    def run(_):
        for offset in [2, 3, 59, 60, 61, 62, 63]:
            now[0] = AT + offset*SECOND
            yield update(now[0], [15 if offset < 60 else 16])

    def fetch(_):
        gets.append(now[0])
        return replace(history(15 if len(gets) == 1 else 17), requested_at=now[0],
                       sent_at=now[0], headers_at=now[0], body_at=now[0], elapsed_us=0,
                       cache_age_seconds=4)

    revoked = Event()
    observe.observe(plan, desk, SimpleNamespace(run=run), SimpleNamespace(revoke=revoked.set),
                    Event(), lambda: now[0], history=fetch)
    assert gets == [AT+2*SECOND, AT+62*SECOND] and revoked.is_set()
    assert [c.outcome for c in checks] == [Outcome.PENDING, Outcome.VERIFIED]
    assert checks[0].verified_through == AT-MINUTE and checks[1].verified_through == AT+MINUTE
    assert checks[0].fields()["cache_age_seconds"] == 4
    assert desk.read()["reconciliation"]["complete"] and not desk.must_stop(now[0])


def test_silent_deadline_without_browser_or_worker_progress():
    desk = ObservationDesk(mapping=MAPPING, start=START, end=END, clock=lambda: AT,
                           timeout=10*SECOND, cutoff=None, history=True, synthetic=True,
                           pending_timeout=90*SECOND)
    desk.update(update())
    desk.reconcile(history(15))
    # Disk may still hold the lock. The transport guard must never block.
    with desk.lock:
        assert not desk.must_stop(AT+89*SECOND)
        assert desk.must_stop(AT+90*SECOND)
    assert desk.expired(AT+90*SECOND)
    assert desk.last_check.outcome == Outcome.OVERDUE


def test_supervised_launch_expires_without_browser_requests(monkeypatch):
    from contextlib import nullcontext
    from datetime import timezone
    now = [AT]
    records, revoked = [], []
    plan = SimpleNamespace(begin=AT, end=AT+5*MINUTE, session_start=START, retries=0,
                           history=True, history_delay_ms=2000, history_pending_timeout_ms=90000,
                           timeout_seconds=10, clock_tolerance_ms=100, orb_cutoff=None,
                           host="fixture.upstox.com", max_bytes=1, observation_v2=True)
    monkeypatch.setattr(observe, "datetime", SimpleNamespace(now=lambda zone: now[0].astimezone(timezone.utc)))
    monkeypatch.setattr(observe, "monotonic", lambda: (now[0]-AT).total_seconds())
    monkeypatch.setattr(observe, "private_recorder", lambda _: nullcontext(records.append))
    monkeypatch.setattr(observe, "Observer", lambda **kw: None)
    monkeypatch.setattr(observe, "build_transport",
                        lambda **kw: SimpleNamespace(revoke=lambda: revoked.append(True)))

    def local(read, port, **options):
        assert options["private"] and options["observation_v2"]
        desk = read.__self__
        desk.update(update())
        desk.reconcile(history(15))
        now[0] = AT+89*SECOND
        assert not options["finished"]()
        now[0] += SECOND
        assert options["finished"]()
    monkeypatch.setattr(observe, "serve_local", local)
    observe.launch(plan, MAPPING, object, None)
    assert revoked and [r.outcome for r in records] == [Outcome.PENDING, Outcome.OVERDUE]
