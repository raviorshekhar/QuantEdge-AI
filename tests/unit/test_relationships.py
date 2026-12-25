"""Synthetic prices only. No provider, account or data acquisition."""
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_UP, localcontext

import pytest

from quantedge.analytics.relationships import analyze


DAYS = tuple(date(2025, 2, d) for d in (6, 7, 10, 11))


def series(*values):
    return dict(zip(DAYS, map(Decimal, values)))


def run(data, **changes):
    params = dict(as_of=DAYS[-1], sessions=DAYS, benchmark="Index",
                  membership={name: "Group" for name in data},
                  closes={"Index": series(100, 110, 99, 99), **data})
    return analyze(**(params | changes))


def test_excess_uses_window_percent_and_correlation_uses_daily_returns():
    report = run({"C": series(100, 110, 121, "96.8"),  # +10%, +10%, -20%
                  "B": series(100, 90, 99, 99),
                  "A": series(100, 120, 96, 96)})
    a, b, c = report["members"]
    assert report["benchmark_momentum"] == "-1.00"
    assert a == dict(name="A", sector="Group", direction="Flat", daily="0.00", momentum="-4.00",
                     relative="-3.00", correlation="1.000", reason=None)
    assert b["correlation"] == "-1.000" and b["relative"] == "0.00"
    assert c["correlation"] == "0.000" and c["direction"] == "Down"
    assert report["sectors"] == [dict(name="Group", total=3, eligible=3, up=0, breadth="0.00")]


def test_missing_window_cannot_bridge_gaps_or_silently_shrink_denominators():
    gap = series(1, 2, 3, 4)
    del gap[DAYS[1]]
    membership = {"X": "Two", "A": "One", "B": "One", "C": "One", "D": "One"}
    report = run({"A": gap, "B": series(1, 2, 3), "C": series(1, 2, 3, 3),
                  "D": series(1, 2, 3, 5)}, membership=membership)
    a, b, *_ = report["members"]
    assert a["direction"] == "Up" and b["direction"] == "Unknown"
    assert a["daily"] == "33.33" and b["daily"] is None
    for member in (a, b):
        assert member["reason"] == "MISSING_CLOSE"
        assert member["correlation"] is member["relative"] is member["momentum"] is None
    assert report["sectors"] == [
        dict(name="One", total=4, eligible=3, up=2, breadth="66.67"),
        dict(name="Two", total=1, eligible=0, up=0, breadth=None),
    ]


def test_unavailable_benchmark_does_not_erase_independent_member_measures():
    report = run({"A": {}}, closes={"A": series(4, 5, 6, 7)})
    member, = report["members"]
    assert report["benchmark_momentum"] is member["relative"] is member["correlation"] is None
    assert member["reason"] == "MISSING_BENCHMARK"
    assert member["momentum"] == "75.00" and member["direction"] == "Up"


@pytest.mark.parametrize("prices", [(1, 1, 1, 1), (1, 2, 4, 8), (27, 36, 48, 64)])
def test_constant_returns_do_not_imply_zero_correlation(prices):
    for index, member in [(prices, (1, 2, 3, 4)), ((1, 2, 3, 4), prices)]:
        row, = run({"A": {}}, closes={"Index": series(*index), "A": series(*member)})["members"]
        assert row["correlation"] is None and row["reason"] == "ZERO_VARIANCE"
        assert row["relative"] is not None


def test_two_closes_support_direction_but_no_correlation():
    row, = run({"A": series(2, 3, 9, 11)}, sessions=DAYS[:2], as_of=DAYS[1])["members"]
    assert row["reason"] == "INSUFFICIENT_RETURNS" and row["correlation"] is None
    assert row["momentum"] == "50.00" and row["relative"] == "40.00"


def test_cutoff_and_context_independence():
    values = {"A": series(3, 4, 5, 6)}
    cutoff = dict(sessions=DAYS[:3], as_of=DAYS[2])
    expected = run(values, **cutoff)
    prices = {"Index": series(100, 110, 99, "NaN"), "A": series(3, 4, 5, 0)}
    with localcontext() as ctx:
        ctx.prec = 2
        ctx.rounding = ROUND_UP
        assert run(values, closes=prices, **cutoff) == expected
    assert expected["members"][0]["relative"] == "67.67"


@pytest.mark.parametrize("invalid", [Decimal("NaN"), Decimal("Infinity"), Decimal(0),
                                     Decimal(-1), 2, 2.1, None, True, "20"])
def test_reject_invalid_supplied_prices(invalid):
    with pytest.raises(ValueError):
        run({"A": {DAYS[0]: invalid}})


@pytest.mark.parametrize("options", [
    dict(sessions=()), dict(sessions=DAYS[:1]), dict(sessions=DAYS[::-1]),
    dict(sessions=(DAYS[0], DAYS[0])), dict(as_of=DAYS[-1]-timedelta(days=1)),
    dict(sessions=(*DAYS, datetime(2025, 2, 12))), dict(as_of=datetime(2025, 2, 12)),
    dict(membership={}), dict(membership={"A": " "}), dict(benchmark="A"), dict(benchmark=""),
])
def test_reject_ambiguous_universe_or_date_grid(options):
    with pytest.raises(ValueError):
        run({"A": series(1, 2, 3, 4)}, **options)
