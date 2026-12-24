"""Adversarial synthetic checks. No provider I/O or live policy defaults."""

from dataclasses import replace
from datetime import timedelta
import json
from types import SimpleNamespace

import pytest

from quantedge.api.dashboard import _serialize
from quantedge.api.demo import END, MINUTE, SECOND, START
from quantedge.api.observation import ObservationDesk
from quantedge.api.reconciliation import Outcome
from test_observation_workspace import AT, MAPPING, history, update


LIMIT = 90 * SECOND  # Synthetic fixture only.
TICK = timedelta.resolution


def session(at=AT):
    state = SimpleNamespace(now=at, checks=[])
    # Enable research annotations only in this synthetic desk to detect leaks.
    app = ObservationDesk(mapping=MAPPING, start=START, end=END, cutoff=END,
                          timeout=5 * SECOND, clock=lambda: state.now, history=True,
                          pending_timeout=LIMIT, synthetic=True, record=state.checks.append)
    return state, app


def assert_blocked(app):
    data = json.loads(_serialize(app.read()))
    assert data["reconciliation"]["complete"] is False
    assert data["health"]["execution_eligible"] is False
    assert data["health"]["quote_age"] == "UNKNOWN"
    assert not data["signals"] and not data["opening_range"]
    assert not data["position"] and not data["trades"]
    return data


@pytest.mark.parametrize("count,offset_us,elapsed_us", [
    (7, 372972, 50585), (15, 21476433, 51516),
])
def test_synthetic_incident_timing_preserves_only_display_depth(count, offset_us, elapsed_us):
    # Recorded timing and coverage, entirely synthetic prices and instrument.
    closed = START + count * MINUTE
    requested = closed + offset_us * TICK
    state, app = session(requested)
    app.update(update(requested, [count - 1]))
    state.now += elapsed_us * TICK
    result = app.reconcile(replace(history(count - 1), requested_at=requested))
    assert result.outcome == Outcome.PENDING
    assert result.merged == result.expected == count and result.rest_eligible == count - 1
    assert result.first_missing == result.last_missing == closed - MINUTE
    assert result.fields()["request_offset_us"] == offset_us
    assert state.checks == [result]
    data = assert_blocked(app)
    assert data["health"]["status"] == "OBSERVING" and len(data["depth"]) == 5
    check = data["reconciliation"]
    assert check["pending_open"] == check["verified_through"] == (closed - MINUTE).isoformat()
    assert check["pending_deadline"] == (closed + LIMIT).isoformat()


def test_only_full_matching_prefix_restores_analytics():
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    assert_blocked(app)
    state.now += 5 * SECOND
    stale = assert_blocked(app)
    assert not stale["depth"] and stale["health"]["status"] == "STALE"
    state.now = AT + MINUTE + SECOND
    app.update(update(state.now, [16]))
    assert_blocked(app)
    result = app.reconcile(replace(history(17), requested_at=state.now))
    assert result.outcome == Outcome.VERIFIED
    data = app.read()
    assert data["reconciliation"]["complete"] and data["signals"]
    assert not data["health"]["execution_eligible"]


@pytest.mark.parametrize("omissions", [(0,), (14,), (0, 15), (14, 15)])
def test_stream_cannot_hide_interior_or_multiple_gaps(omissions):
    _, app = session()
    app.update(update())
    receipt = history()
    for i in reversed(omissions):
        receipt.response["data"]["candles"].pop(i)
    assert app.reconcile(receipt).outcome == Outcome.INCOMPLETE
    assert_blocked(app)


def test_previously_verified_rest_bar_cannot_substitute_for_stream():
    _, app = session()
    app.update(update(bars=[]))
    assert app.reconcile(history()).outcome == Outcome.VERIFIED
    # No stream evidence for the newly missing open, despite a full merged map.
    assert app.reconcile(history(15)).outcome == Outcome.INCOMPLETE
    assert_blocked(app)


def test_previous_gap_still_missing_despite_newer_rest_bar():
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    state.now += MINUTE
    app.update(update(state.now, [16]))
    receipt = replace(history(17), requested_at=state.now)
    receipt.response["data"]["candles"].pop(15)
    assert app.reconcile(receipt).outcome == Outcome.INCOMPLETE
    assert_blocked(app)


@pytest.mark.parametrize("fault", ["duplicate", "revision"])
def test_catch_up_rejects_duplicate_or_revised_pending_minute(fault):
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    state.now += MINUTE
    app.update(update(state.now, [16]))
    receipt = replace(history(17), requested_at=state.now)
    rows = receipt.response["data"]["candles"]
    if fault == "duplicate":
        rows.append(rows[15])
    else:
        rows[15][5] += 1
    with pytest.raises(ValueError):
        app.reconcile(receipt)
    assert state.checks[-1].outcome == (Outcome.DUPLICATE if fault == "duplicate" else Outcome.REVISION)
    assert_blocked(app)


def test_deadline_anchored_to_close_even_after_delayed_receipt_and_fresh_depth():
    state, app = session(AT + 21 * SECOND)
    app.update(update(state.now, [15]))
    assert app.reconcile(replace(history(15), requested_at=state.now)).outcome == Outcome.PENDING
    state.now = AT + LIMIT - TICK
    app.update(update(state.now, []))
    assert assert_blocked(app)["depth"]
    state.now += TICK
    expired = assert_blocked(app)
    assert expired["health"]["status"] == "HALTED" and not expired["depth"]
    count = len(state.checks)
    assert_blocked(app)
    assert len(state.checks) == count


def test_clearing_previous_gap_allows_a_new_independent_deadline():
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    state.now = AT + MINUTE
    app.update(update(state.now, [16]))
    new = app.reconcile(replace(history(16), requested_at=state.now))
    assert new.outcome == Outcome.PENDING and new.first_missing == AT
    state.now = AT + LIMIT
    app.update(update(state.now, []))
    assert assert_blocked(app)["depth"]
    state.now = AT + MINUTE + LIMIT - TICK
    app.update(update(state.now, []))
    assert assert_blocked(app)["depth"]
    state.now += TICK
    assert assert_blocked(app)["health"]["status"] == "HALTED"


@pytest.mark.parametrize("arrival", ["at_deadline", "while_recording"])
@pytest.mark.parametrize("new_coverage", [16, 17])
def test_expiry_wins_over_late_or_slowly_recorded_response(arrival, new_coverage):
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    requested = AT + MINUTE
    state.now = requested
    app.update(update(state.now, [16]))

    def persist(check):
        state.checks.append(check)
        state.now = AT + LIMIT  # Model storage completing at the old deadline.

    app.record = persist
    if arrival == "at_deadline":
        state.now = AT + LIMIT
    result = app.reconcile(replace(history(new_coverage), requested_at=requested))
    assert result.outcome == state.checks[-1].outcome == Outcome.OVERDUE
    assert result.pending_open == AT - MINUTE and result.pending_deadline == AT + LIMIT
    assert assert_blocked(app)["health"]["status"] == "HALTED"


@pytest.mark.parametrize("failure", ["missing", "revised", "timeout", "persistence"])
def test_terminal_history_failures_cannot_be_cleared_by_later_data(failure):
    state, app = session()
    app.update(update(bars=[15]))
    assert app.reconcile(history(15)).outcome == Outcome.PENDING
    state.now += MINUTE
    app.update(update(state.now, [16]))
    receipt = replace(history(17), requested_at=state.now)
    if failure == "missing":
        receipt.response["data"]["candles"].pop(15)
        assert app.reconcile(receipt).outcome == Outcome.INCOMPLETE
    elif failure == "revised":
        receipt.response["data"]["candles"][15][5] += 1
        with pytest.raises(ValueError):
            app.reconcile(receipt)
    elif failure == "timeout":
        assert app.history_unavailable(state.now, Outcome.TIMEOUT).outcome == Outcome.TIMEOUT
    else:
        def broken(_):
            raise OSError("synthetic-private-message")
        app.record = broken
        with pytest.raises(RuntimeError, match="Evidence write failed"):
            app.reconcile(receipt)
        app.record = state.checks.append

    failed = assert_blocked(app)
    assert failed["health"]["status"] == "HALTED" and not failed["depth"]
    assert "synthetic-private-message" not in json.dumps(failed)
    state.now += SECOND
    app.update(update(state.now, []))
    app.reconcile(replace(history(17), requested_at=state.now))
    after = assert_blocked(app)
    assert after["reconciliation"]["outcome"] == failed["reconciliation"]["outcome"]
    assert after["health"]["status"] == "HALTED" and not after["depth"]
