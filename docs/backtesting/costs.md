# Phase 4B.3 · Execution costs

CostSchedule models one account, segment, product and currency at a time.
The caller selects the applicable schedule. No tariff ships with QuantEdge.
Each CostPeriod identifies its schedule, version, evidence reference, currency,
ordered rules and inclusive start and exclusive end dates in Asia/Kolkata.
Overlapping periods fail validation. An execution outside coverage fails
lookup. Resolve entry and exit separately, using BUY then SELL for a long
and SELL then BUY for a short.

## Rule semantics

Build CostRule objects from approved data using exact Decimal values.
Every rule specifies a component name, side (BUY, SELL or BOTH), basis,
value, rounding mode and currency quantum. Component names must be unique
per side. Both sides must have explicit coverage. Absence of a particular
tax or levy cannot be detected automatically. Verify completeness against
the source before accepting the schedule.

| Basis | Assessment before bounds |
| --- | --- |
| FLAT | Supplied currency amount per executed order |
| TURNOVER | Fraction times absolute currency turnover |
| COMPONENTS | Fraction times sum of earlier, explicitly named assessed charges |

Fractions are dimensionless. Convert any quoted percentage or per-turnover
unit to a fraction before constructing the rule. Turnover already reflects
the actual simulated fill, quantity in units and point value per unit.
Exclude slippage from explicit charges since the fill includes it.

Apply any minimum and cap before rounding each component using DOWN, UP,
HALF_UP or HALF_EVEN on the supplied quantum. Bounds must be on that grid.
Calculations use a separate 64-digit Decimal context and trap inexact intermediate
arithmetic. The result retains inputs, source period, each line's base,
unbounded raw amount, assessed amount and total. Deserialization recomputes
the breakdown and rejects inconsistent results.

## Evidence and release gate

Only one complete fill per executed order is supported. The model cannot
represent daily or contract-note aggregation, partial fills, rebates, an
unrounded dependent tax base or account-specific discounts across orders.
Do not approximate such rules as independent per-order charges. Do not
silently assume a zero fee for unavailable schedules. Explicit zero amounts
are appropriate only with documented evidence or a labelled diagnostic.
Before financial use, reconcile each effective period and side against
independent dated evidence, including contract notes at cap and rounding
boundaries. Synthetic arithmetic tests do not certify a broker tariff.

## References and design decisions

- [Upstox pricing](https://upstox.com/brokerage-charges/) lists side-dependent
  futures charges, date changes and taxable components. Adopted side filtering,
  ordered dependencies and dated rules. Rejected copying current rates into
  historical simulations.
- [NSE consolidated member circular](https://nsearchives.nseindia.com/content/members/mem_comp_annexB.pdf)
  discusses contract-note levies and brokerage in section 2.6. Adopted separately
  auditable lines and source references. Verify subsequent amendments for each
  date. Public regulatory and broker pages are reference material with their
  respective owners' rights retained. No tariff tables or text were copied.
- [LEAN fee models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/transaction-fees/supported-models)
  illustrate keeping fee computation outside strategy logic. Adopted that
  boundary without importing a framework or its default brokerage assumptions.
  [LEAN source license](https://github.com/QuantConnect/Lean/blob/master/LICENSE)
  is Apache 2.0. No source was copied.
- [Python Decimal](https://docs.python.org/3/library/decimal.html) documents
  local contexts and rounding. Used the standard library under the
  [Python license](https://docs.python.org/3/license.html) without additional
  dependencies. Exponent-only quantization cannot enforce arbitrary fee grids.
