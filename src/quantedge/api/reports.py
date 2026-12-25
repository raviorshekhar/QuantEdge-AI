"""Read-only single-session analytics over an already validated V2 minute prefix."""
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from quantedge.analytics.intelligence import confirmation_factors, describe
from quantedge.risk.calculations import _exact_context
from quantedge.strategies.orb.research import IST, MINUTE, STRATEGY, VERSION


def _forward(bars, available, direction):
    """Price observations only, never assume an executable entry or fill."""
    closes = {bar.close_time: bar for bar in bars}
    anchor = closes.get(available)
    rows = []
    for length in (5, 15, 30, 60):
        endpoint = available + length * MINUTE
        points, reason = None, None
        if not anchor:
            reason = "NO_EXACT_ANCHOR"
        elif endpoint.astimezone(IST).date() != available.astimezone(IST).date():
            reason = "SESSION_BOUNDARY"
        elif not bars or endpoint > bars[-1].close_time:
            reason = "INSUFFICIENT_PREFIX"
        else:
            window = [closes.get(available + i * MINUTE) for i in range(length + 1)]
            if any(not bar or bar.instrument_id != anchor.instrument_id or not bar.volume for bar in window):
                reason = "INCOMPLETE_OR_NO_VOLUME"
            else:
                movement = window[-1].close - anchor.close
                points = str(movement if direction == "LONG" else -movement)
        rows.append(dict(minutes=length, at=endpoint.isoformat(), points=points, reason=reason))
    return rows


def _excursions(bars, trade, at):
    """Bounds from fully exposed bars only. Never use a partial entry/exit bar."""
    start = datetime.fromisoformat(trade["opened"])
    closed = trade.get("closed")
    end = datetime.fromisoformat(closed) if closed else at
    if end > at or start > end:
        raise ValueError("Invalid visible exposure")
    # Intrabar exits are reported at close but can precede either extreme.
    strict_exit = closed and trade.get("reason") != "SESSION_END"
    eligible = [b for b in bars if b.open_time >= start and b.close_time <= end
                and not (strict_exit and b.close_time == end)]
    measured = [b for b in eligible if b.volume]
    result = dict(mfe=None, mae=None, bars=len(measured), excluded_volume=len(eligible)-len(measured),
                  from_time=measured[0].open_time.isoformat() if measured else None,
                  until=measured[-1].close_time.isoformat() if measured else None)
    if measured:
        entry = Decimal(trade["entry"])
        up = max(Decimal(0), max(b.high for b in measured) - entry)
        down = max(Decimal(0), entry - min(b.low for b in measured))
        favorable, adverse = (up, down) if trade["direction"] == "LONG" else (down, up)
        result.update(mfe=str(favorable), mae=str(adverse))
    return result


def report(view, bars, at, risk):
    """PaperReplay currently enforces one session, proposal and possible fill."""
    if len(view["signals"]) > 1 or len(view["trades"]) > 1:
        raise ValueError("Multi-signal sessions require explicit event joins")
    result = dict(version="session/1", date=at.astimezone(IST).date().isoformat() if at else None,
                  instrument=bars[0].instrument_id if bars else None, strategy=None,
                  signal_count=len(view["signals"]), closed=len(view["trades"]),
                  edge=None, excursions=None, journal=None, regime=None)
    allowed = {"demo": ("SIMULATED", "SESSION CLOSED"), "history": ("HISTORICAL",),
               "sample": ("SAMPLE",), "journal": ("REPLAY", "RECORDED")}
    if (view["health"]["status"] not in allowed.get(view["mode"], ())
            or view.get("recovery") == "Recovery required"):
        return dict(result, unavailable=True, closed=None, signal_count=None)
    if at:
        result["regime"] = describe(bars, at)
    if view["mode"] not in ("demo", "journal"):
        return result
    result["strategy"] = f"{STRATEGY}/{VERSION}"
    with localcontext(_exact_context()):
        trade = next(iter(view["trades"]), None)
        exposure = trade or view["position"]
        if exposure:
            result["excursions"] = _excursions(bars, exposure, at)
        if trade:
            net = Decimal(trade["net"])
            if Decimal(trade["gross"]) - Decimal(trade["charges"]) != net:
                raise ValueError("Unreconciled trade")
            result["journal"] = dict(
                outcome="Win" if net > 0 else "Loss" if net < 0 else "Flat",
                **{k: str(risk[k]) if risk and risk.get(k) is not None else None
                   for k in ("planned", "filled", "net_r", "stop", "target")})
        if not view["signals"]:
            return result
        signal, = view["signals"]
        generated = datetime.fromisoformat(signal["generated"])
        events = view["events"]
        proposal = next((e for e in events if e["type"] == "PROPOSED"), None)
        available = datetime.fromisoformat(proposal["at"]) if proposal else None
        if generated > at or (available and not generated <= available <= at):
            raise ValueError("Invalid signal clock")
        decision = next((e for e in events if e["type"] in ("ACCEPTED", "REJECTED")), None)
        latency = None
        if decision and available:
            decided = datetime.fromisoformat(decision["at"])
            if not available <= decided <= at:
                raise ValueError("Invalid decision clock")
            latency = str((decided - available) // timedelta.resolution)
        status, reason = signal["status"], signal["reason"]
        # The proposal batch proves receipt through the confirming bar only.
        # Later backfill must never redefine what was known at proposal time.
        on_time = available == generated
        rows = _forward(bars, generated, signal["direction"]) if on_time else []
        result["edge"] = dict(
            status=status, reason=reason, signal_id=signal["signal_id"], direction=signal["direction"],
            decision=decision["type"] if decision else None, latency_us=latency,
            available=available.isoformat() if available else None,
            counts=dict(accepted=int(bool(decision and decision["type"] == "ACCEPTED")),
                        rejected=int(status == "REJECTED"), expired=int(status == "EXPIRED"),
                        missed=int(reason == "MISSED_OPEN"), ignored=int(status == "IGNORED")),
            rejection_reasons={reason or "UNSPECIFIED": 1} if status == "REJECTED" else {},
            withheld=None if on_time else "Delayed or missing proposal receipt",
            forward=rows, measured=sum(r["points"] is not None for r in rows),
            context=confirmation_factors(bars, generated, available, signal["direction"]) if available else None)
    return result
