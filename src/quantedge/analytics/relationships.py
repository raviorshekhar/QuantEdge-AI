"""Descriptive close relationships for one fixed, point-in-time cohort.

The caller supplies ordered, completed exchange sessions, membership known at
the cutoff and comparable closes on one adjustment basis. A date alone cannot
verify publication times or corporate actions. No capital flow is inferred.
"""
from datetime import date
from decimal import Context, Decimal, localcontext


def _window(series, sessions):
    if not isinstance(series, dict):
        raise ValueError("Expected closes keyed by session date")
    prices = []
    for day in sessions:
        if day not in series:
            prices.append(None)
            continue
        value = series[day]
        if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
            raise ValueError("Expected finite positive Decimal closes")
        prices.append(value)
    return prices


def _direction(prices):
    prior, last = prices[-2:]
    if prior is None or last is None:
        return "Unknown"
    return "Up" if last > prior else "Down" if last < prior else "Flat"


def _metrics(prices):
    # Never compress a gap into a daily return, or change the comparison window.
    if None in prices:
        return None, ()
    momentum = (prices[-1] - prices[0]) / prices[0] * 100
    returns = [(b - a) / a for a, b in zip(prices, prices[1:])]
    # Subtract the first return before centering. Identical nonzero returns
    # then contribute exactly zero variance even for repeating decimals.
    offsets = [r - returns[0] for r in returns]
    mean = sum(offsets) / len(offsets)
    return momentum, tuple(r - mean for r in offsets)


def _display(value, places=2):
    if value is None:
        return None
    return format(value, f"z.{places}f")


def _correlation(member, reference):
    if not member:
        return None, "MISSING_CLOSE"
    if not reference:
        return None, "MISSING_BENCHMARK"
    if len(member) < 2:
        return None, "INSUFFICIENT_RETURNS"
    variance_product = sum(x*x for x in member) * sum(y*y for y in reference)
    if not variance_product:
        return None, "ZERO_VARIANCE"
    covariance = sum(x*y for x, y in zip(member, reference, strict=True))
    return _display(covariance / variance_product.sqrt(), 3), None


def analyze(*, as_of: date, sessions: tuple[date, ...], benchmark: str,
            membership: dict[str, str], closes: dict[str, dict[date, Decimal]]) -> dict:
    """Compare simple window returns and Pearson correlation of daily returns.

    Relative strength is the member return minus the benchmark return in
    percentage points. Breadth is the percent strictly above the prior close
    among members with both latest closes. Missing dates must be omitted.
    Inputs outside the explicit window and cohort are never consumed.
    """
    if (type(as_of) is not date or not isinstance(sessions, tuple) or len(sessions) < 2
            or any(type(day) is not date for day in sessions)
            or any(a >= b for a, b in zip(sessions, sessions[1:])) or sessions[-1] > as_of):
        raise ValueError("Expected at least two ordered completed session dates")
    if (not isinstance(membership, dict) or not membership or not isinstance(closes, dict)
            or any(type(name) is not str or not name.strip() or name != name.strip()
                   for name in (benchmark, *membership, *membership.values()))
            or benchmark in membership):
        raise ValueError("Expected a separate benchmark and named sector members")

    with localcontext(Context(prec=34)):
        baseline, reference = _metrics(_window(closes.get(benchmark, {}), sessions))
        members, sectors = [], {}
        for name, sector in sorted(membership.items()):
            prices = _window(closes.get(name, {}), sessions)
            direction = _direction(prices)
            daily, _ = _metrics(prices[-2:])
            momentum, centered = _metrics(prices)
            relative = momentum - baseline if momentum is not None and baseline is not None else None
            correlation, reason = _correlation(centered, reference)
            members.append(dict(name=name, sector=sector, direction=direction, daily=_display(daily),
                                momentum=_display(momentum), relative=_display(relative),
                                correlation=correlation, reason=reason))
            row = sectors.setdefault(sector, dict(name=sector, total=0, eligible=0, up=0))
            row["total"] += 1
            row["eligible"] += direction != "Unknown"
            row["up"] += direction == "Up"
        for row in sectors.values():
            row["breadth"] = (_display(Decimal(row["up"]) * 100 / row["eligible"])
                              if row["eligible"] else None)
        return dict(members=members, sectors=[sectors[key] for key in sorted(sectors)],
                    benchmark_momentum=_display(baseline))
