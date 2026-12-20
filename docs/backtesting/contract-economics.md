# Phase 4B.1 · Futures contract economics

These utilities validate supplied facts. The existing ingestion, paper trading
and backtesting paths do not invoke them automatically.

## Historical lookup

Use `ContractSchedule` and `ContractSpecification` from
`quantedge.instruments.specifications`. Build a schedule for one registered
future from verified, dated specifications. Each snapshot requires the
instrument ID, currency, expiry date, validity dates, lot size, price tick,
currency value per point per unit, source reference and version. Supply decimal
strings or Decimal values for exact fractional terms.

- The interval includes valid_from and excludes valid_until. To cover expiry
  day, valid_until must be the following calendar date. Provider mappings use
  an inclusive valid_to and cannot be copied directly into this field.
- Resolve with an aware datetime. Selection uses the Asia/Kolkata date.
  This checks the contract date only. Trading hours require separate session
  validation. Expired contracts can still be replayed on covered dates.
- A schedule rejects overlapping periods and inconsistent identity, currency
  or expiry. Missing coverage raises an error. No current-master fallback.
- The provider adapter must verify price units against dated evidence.
  Call validate_provider_terms with normalized same-date tick and lot values.
  A difference raises an error. No automatic scale factor is inferred.
  Source references identify evidence but do not authenticate it.

## Price and quantity checks

Use `quantedge.risk.pricing` for explicit price operations. Validate original
observations with is_tick_aligned. Never rewrite historical prices. For a
derived price, round_to_tick requires TickRounding.UP or TickRounding.DOWN.
Validate the resulting entry, stop and target together with
validate_price_geometry. An off-grid, zero, inverted or collapsed level
fails validation. No order-side rounding policy is applied automatically.

Call lots_for_quantity with a positive integer quantity in underlying units.
It returns an exact integer lot count or fails without resizing. The economic
exposure convention is quantity in units multiplied by point_value_per_unit
for each price point. Do not apply lot size a second time.

No tariff, margin requirement, capital allocation or trading rule is provided.
