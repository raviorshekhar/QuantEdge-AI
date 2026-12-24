"""Offline ORB input coverage. Never grants data access or trading authority."""

import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path

from quantedge.backtesting.models import BacktestConfig
from quantedge.backtesting.orb_research import validate_orb_config
from quantedge.instruments.specifications import IST
from quantedge.market_data.observation_contract import verify_contract
from quantedge.strategies.orb.research import MINUTE, WINDOW


def _interval(start: datetime, end: datetime) -> dict:
    return {"from_ist": start.astimezone(IST).isoformat(), "until_ist": end.astimezone(IST).isoformat()}


def _margin_gaps(policy, spec, start, cutoff):
    """Inspect continuous acceptance and fill times, including sub-minute changes."""
    cursor = start
    for requirement in sorted(policy.margins, key=lambda m: m.valid_from):
        if requirement.instrument_id != spec.instrument_id or requirement.currency != spec.currency:
            continue
        left = max(start, requirement.valid_from, requirement.known_at)
        right = min(cutoff, requirement.valid_until)
        if right <= left:
            continue
        # The runtime resolver remains authoritative at every effective transition.
        policy.resolve(spec, left)
        if cursor < left:
            yield _interval(cursor, left)
        cursor = right
    if cursor < cutoff:
        yield _interval(cursor, cutoff)


def coverage(config: BacktestConfig, contract: dict | None = None) -> dict:
    """Check one validated session against optional trusted, local contract evidence."""
    validate_orb_config(config)
    session, = config.sessions
    start = session.start + WINDOW + MINUTE
    if start >= session.entry_cutoff:
        raise ValueError("No eligible ORB decision interval")
    terms = config.economics
    day = session.start.astimezone(IST).date()
    spec = terms.contracts.resolve(session.start)
    terms.costs.resolve(session.square_off)
    policy = terms.sizing
    gaps = list(_margin_gaps(policy, spec, start, session.entry_cutoff))
    issues = []
    if contract is None:
        issues.append("CONTRACT_EVIDENCE_REQUIRED")
    else:
        try:
            mapping = verify_contract(contract, day)
        except ValueError:
            issues.append("CONTRACT_EVIDENCE_INVALID")
        else:
            instrument = terms.contracts.instrument
            if (mapping.instrument_id != config.instrument_id or instrument.exchange != mapping.exchange
                    or instrument.underlying_id != "NSE-INDEX-NIFTY50" or spec.currency != "INR"
                    or instrument.status.value != "ACTIVE" or spec.expiry_date.isoformat() != contract["expiry"]):
                issues.append("CONTRACT_IDENTITY_MISMATCH")
            try:
                spec.validate_provider_terms(tick_size=Decimal(contract["tick_rupees"]), lot_size=contract["lot"])
            except ValueError:
                issues.append("CONTRACT_TERMS_MISMATCH")
    if policy.fixed_quantity is not None:
        try:
            spec.lots_for_quantity(policy.fixed_quantity)
        except ValueError:
            issues.append("INVALID_FIXED_QUANTITY")
    if gaps:
        issues.append("MARGIN_COVERAGE_GAP")
    if policy.risk_budget is None and policy.risk_fraction is None:
        issues.append("TRADE_BUDGET_MISSING")
    if terms.daily_planned_risk_cap is None:
        issues.append("SESSION_BUDGET_MISSING")
    return dict(scope="offline-orb-input-coverage/1", execution_authorized=False,
                source_certified=False, session_date=day.isoformat(),
                entry_window=_interval(start, session.entry_cutoff), margin_gaps=gaps, issues=issues)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON keys")
    return result


def _reject_number(_):
    raise ValueError("Use quoted decimal strings")


def _read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular file")
    raw = path.read_bytes()
    data = json.loads(raw, object_pairs_hook=_unique, parse_float=_reject_number, parse_constant=_reject_number)
    if type(data) is not dict:
        raise ValueError("Expected a JSON object")
    return raw, data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="Single-session BacktestConfig JSON")
    parser.add_argument("--contract", type=Path, help="Trusted local observation contract object only")
    args = parser.parse_args(argv)
    try:
        config = BacktestConfig.model_validate_json(_read(args.config)[0])
        result = coverage(config, _read(args.contract)[1] if args.contract else None)
    except (ValueError, TypeError, ArithmeticError, OSError, RecursionError):
        # Never echo operator paths, data, account values or validation exceptions.
        parser.error("Invalid offline inputs. Verify the session, dated economics and JSON format.")
    print(json.dumps(result, sort_keys=True))
    return int(bool(result["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
