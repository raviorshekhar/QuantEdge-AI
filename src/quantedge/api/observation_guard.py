"""Fail-closed decision for a private V2 supervisor. No credentials or network."""

from datetime import datetime, timedelta

from quantedge.api.reconciliation import Outcome
from quantedge.market_data.projection import _side


def _require(condition):
    if not condition:
        raise ValueError("Observation gate failed")


def _stamp(value):
    stamp = datetime.fromisoformat(value)
    _require(stamp.utcoffset() is not None)
    return stamp


def inspect_snapshot(data, *, plan, mapping, now, synthetic=False):
    """Return only safe counters. Stop on any exception. The window alarm remains external."""
    try:
        _require(type(synthetic) is bool and plan.observation_v2 is True and plan.history is True
                 and plan.orb_cutoff is None and plan.retries == 0)
        _require(data["schema_version"] == 2 and data["observation"] is True
                 and data["mode"] == ("synthetic_observation" if synthetic else "observation")
                 and data["contract"] == mapping.provider_symbol
                 and not set(data).intersection({"signals", "trades", "position", "demo", "orders"}))
        at = _stamp(data["now"])
        _require(plan.begin <= at <= now < plan.end
                 and now-at < timedelta(seconds=plan.timeout_seconds))
        health = data["health"]
        status = health["status"]
        _require(status in ("SYNCING", "OBSERVING") and health["execution_eligible"] is False
                 and health["quote_age"] == "UNKNOWN")
        levels = data["depth"]
        _require(type(levels) is list)
        if status == "OBSERVING":
            _require(health["market"] == "NORMAL_OPEN" and len(levels) == 5)
            previous = None
            for level in levels:
                _require(type(level["bid_qty"]) is int and type(level["ask_qty"]) is int)
                bid = _side(level["bid"], level["bid_qty"])
                ask = _side(level["ask"], level["ask_qty"])
                if previous is None:
                    _require(0 < bid < ask)
                else:
                    _require((not bid or bid < previous[0]) and (not ask or 0 < previous[1] < ask))
                previous = (bid, ask)
            for key in ("update_age_ms", "envelope_age_ms"):
                age = health[key]
                _require(type(age) is int and 0 <= age and
                         timedelta(milliseconds=age) + (now-at) < timedelta(seconds=plan.timeout_seconds))
        else:
            _require(not levels and health["price"] is None)
        check = data["reconciliation"]
        code, complete = check["outcome"], check["complete"]
        merged = check["current_merged"]
        minute = timedelta(minutes=1)
        expected = (at-plan.session_start) // minute
        _require(type(complete) is bool and type(merged) is int and 0 <= merged <= expected
                 and type(check["current_expected"]) is int and check["current_expected"] == expected)
        bars = data["series"]["1m"]
        _require(type(bars) is list and len(bars) <= merged)
        if code is None:
            _require(not bars and not complete and all(check[k] is None for k in (
                "expected", "rest_eligible", "missing", "first_missing", "checked_at",
                "pending_open", "pending_deadline", "verified_through")))
        else:
            _require(code in (Outcome.VERIFIED, Outcome.PENDING))
            pending = code == Outcome.PENDING
            count = len(bars)
            _require(all(type(check[k]) is int for k in ("expected", "rest_eligible", "missing")))
            checked = _stamp(check["checked_at"])
            _require(plan.begin <= checked <= at
                     and plan.session_start + check["expected"]*minute <= checked
                     and check["rest_eligible"] == count and check["missing"] == int(pending)
                     and check["expected"] == count + int(pending) <= merged
                     and complete == (count == expected and not pending))
            through = plan.session_start + count * minute
            if count:
                _require(_stamp(check["verified_through"]) == through)
                for i, bar in enumerate(bars):
                    _require(bar["instrument_id"] == mapping.instrument_id
                             and _stamp(bar["timestamp"]) == plan.session_start + i * minute)
            if pending:
                deadline = _stamp(check["pending_deadline"])
                _require(plan.history_pending_timeout_ms is not None
                         and _stamp(check["first_missing"]) == _stamp(check["pending_open"]) == through
                         and deadline == through + minute + timedelta(milliseconds=plan.history_pending_timeout_ms)
                         and now < deadline)
            else:
                _require(check["pending_open"] is None and check["pending_deadline"] is None
                         and check["first_missing"] is None and expected - count <= 1)
        return dict(status=status, history_outcome=code, history_complete=complete,
                    depth_levels=len(levels), verified_minutes=len(bars), merged_minutes=merged)
    except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError):
        raise ValueError("Observation gate failed") from None
