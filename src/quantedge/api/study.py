"""Session-local ORB sensitivity using the closed synthetic replay only."""

from decimal import Decimal, localcontext
from hashlib import sha256
import json
import re

from quantedge.analytics.intelligence import confirmation_factors
from quantedge.api.demo import COUNT, END, ID, START, _bar, _fixture_config
from quantedge.backtesting import BacktestConfig
from quantedge.backtesting.orb_research import replay_orb
from quantedge.risk.calculations import _exact_context
from quantedge.strategies.orb.research import IST, STRATEGY, VERSION, first_breakout


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return sha256(_encode(value).encode()).hexdigest()


def _fixture(snapshot):
    health = snapshot.get("health") or {}
    if (snapshot.get("schema_version") != 2 or snapshot.get("mode") != "demo"
            or snapshot.get("demo") is not True or snapshot.get("historical")
            or snapshot.get("observation") or health.get("execution_eligible") is not False
            or health.get("status") != "SESSION CLOSED" or snapshot.get("recovery") == "Recovery required"
            or snapshot.get("now") != END.isoformat() or snapshot.get("total") != COUNT
            or type(snapshot.get("revision")) is not int or snapshot["revision"] < 0):
        raise ValueError("Finish a verified synthetic session first")
    bars = [_bar(i) for i in range(COUNT)]
    rows = [dict(instrument_id=ID, timestamp=b.open_time.isoformat(), open=str(b.open),
                 high=str(b.high), low=str(b.low), close=str(b.close), volume=b.volume)
            for b in bars]
    digest = _digest(rows)
    if (_digest(snapshot.get("candles")) != digest or
            _digest(snapshot["series"].get("1m") if isinstance(snapshot.get("series"), dict) else None) != digest):
        raise ValueError("Synthetic candle evidence mismatch")
    return bars, digest


def _scenario(base, buy, sell, slippage):
    for value, places in ((buy, 2), (sell, 2), (slippage, 6)):
        if type(value) is not str or not re.fullmatch(rf"[0-9]{{1,12}}(?:\.[0-9]{{1,{places}}})?", value):
            raise ValueError("Expected unsigned decimal amounts")
    config = base.model_dump(mode="json", round_trip=True)
    config["slippage_bps"] = slippage
    period, = config["economics"]["costs"]["periods"]
    for rule in period["rules"]:
        if rule["basis"] != "FLAT" or rule["side"] not in ("BUY", "SELL"):
            raise ValueError("Expected synthetic flat charges")
        rule["value"] = buy if rule["side"] == "BUY" else sell
    return BacktestConfig.model_validate_json(_encode(config))


def _run(config, bars, signal_id):
    result = replay_orb(config, bars)
    if [event.signal_id for event in result.terminal_events] != [signal_id]:
        raise ValueError("Experiment and confirmation evidence disagree")
    period, = config.economics.costs.periods
    fees = {rule.side.lower(): str(rule.value) for rule in period.rules}
    # This experiment is intentionally restricted to the single-entry fixture.
    if len(result.trades) > 1:
        raise ValueError("Expected at most one closed ORB trade")
    points = [dict(at=START.isoformat(), equity=str(result.initial_capital), drawdown="0")]
    trade = result.trades[0] if result.trades else None
    risk = trade.accounting.risk if trade else None
    if trade:
        points.append(dict(at=trade.exit_time.isoformat(), equity=str(result.final_capital),
                           drawdown=str(result.max_drawdown_pct)))
    if points[-1]["at"] != END.isoformat():
        points.append(dict(points[-1], at=END.isoformat()))
    denials = [event.reason.value for event in result.terminal_events if event.trade_id is None]
    return dict(**fees, slippage=str(config.slippage_bps),
                config_sha256=_digest(config.model_dump(mode="json", round_trip=True)),
                gross=str(result.total_gross_pnl), net=str(result.total_net_pnl),
                charges=str(result.total_charges), drawdown=str(result.max_drawdown_pct),
                trades=len(result.trades), planned_risk=str(risk.plan.price_risk_amount) if risk else None,
                filled_risk=str(risk.filled_risk_amount) if risk else None,
                net_r=str(trade.realized_net_r) if trade else None,
                net_r_display=format(trade.realized_net_r, ".4f") if trade else None,
                reason=trade.exit_reason.value if trade else next(iter(denials), "NO_SIGNAL"),
                denials=denials, equity=points)


def study(snapshot: dict, *, buy: str, sell: str, slippage: str) -> dict:
    """Reprice both sides in isolated engine runs, never modifying manual replay state."""
    bars, digest = _fixture(snapshot)
    with localcontext(_exact_context()):
        base = _fixture_config()
        scenario = _scenario(base, buy, sell, slippage)
        manifest = dict(version="synthetic-sensitivity/1", mode="demo", source_sha256=digest,
                        instrument_id=ID, strategy=f"{STRATEGY}/{VERSION}", revision=snapshot["revision"],
                        session_date=START.astimezone(IST).date().isoformat(), as_of=END.isoformat())
        session, = base.sessions
        signal = first_breakout(bars, instrument_id=ID, start=session.start,
                                entry_cutoff=session.entry_cutoff, as_of=session.entry_cutoff)
        if signal is None:
            raise ValueError("Missing synthetic confirmation")
        # Recompute on the trusted fixture. Manual acceptance and journal outcomes
        # are neither inputs nor labels for the independent research comparison.
        context = confirmation_factors(bars, signal.generated_at, signal.generated_at,
                                       signal.direction.value)
        manifest.update(signal_id=signal.signal_id, context_sha256=_digest(context))
        baseline = _run(base, bars, signal.signal_id)
        trial = _run(scenario, bars, signal.signal_id)
        changes = {key: str(Decimal(trial[key]) - Decimal(baseline[key]))
                   for key in ("net", "gross", "charges", "drawdown")}
        if Decimal(changes["gross"]) - Decimal(changes["charges"]) != Decimal(changes["net"]):
            raise ValueError("Unreconciled research comparison")
        return dict(manifest=manifest, baseline=baseline, scenario=trial,
                    context=context, changes=changes)
