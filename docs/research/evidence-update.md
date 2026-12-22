# NIFTY December 2026 · independent evidence review

**21 December 2026 IST · offline use only.** Public circulars and local data
were cross-checked against the [acquisition register](evidence-checklist.md).
No account, broker endpoint or paid feed was accessed. No values were
loaded into financial configuration. References remain subject to publisher
terms. Keep the licensed dataset and any private account evidence outside Git.

## Contract-level checks

The local validated one-minute series for NSE-FUT-NIFTY-20261229 dated
2–25 November has SHA-256
`5e18ef9f34917d0440edad4ef5f0050c6ff05fd6d6d0a9a6905364a90026b553`.
All 6,240 rows share this internal ID. It does not prove the provider key.

- **Lot consistency.** [NSE 70616](https://nsearchives.nseindia.com/content/circulars/FAOP70616.pdf)
  changed the NIFTY lot from 75 to 65 effective 28 October 2025 EOD with a
  transition through the 30 December 2025 monthly expiry. Every nonzero
  volume (6,172 rows) and nonzero open interest (6,240 rows) divides
  evenly by 65. The greatest common divisor of each series is 65.
  This corroborates the candidate unit convention. Smaller divisors also
  fit. A dated master and the provider quantity units remain mandatory.
- **Tick consistency.** Under [NSE 67135](https://nsearchives.nseindia.com/content/circulars/FAOP67135.pdf),
  effective 15 April 2025, the preceding trading month-end underlying
  close sets the applicable bracket. Checking all four Decimal prices per
  bar produced zero off-grid rows at ₹0.05 and ₹0.10, and 3,952 at ₹0.20.
  Neither the minimum observed increment nor the futures price can establish
  the official tick. Check the underlying close on 30 October and later notices.
- **Expiry and hours.** The last Tuesday rule in [NSE 68747](https://nsearchives.nseindia.com/content/circulars/FAOP68747.pdf)
  is consistent with 29 December 2026. The local series ends before expiry.
  [NSE 71777](https://nsearchives.nseindia.com/content/circulars/FAOP71777.pdf)
  excludes 10 and 24 November. All 16 remaining weekdays have consecutive
  minutes from 09:15 through the bar ending at 15:40 IST. The additional
  80-minute Sunday session matches [NSE 76940](https://archives.nseindia.com/content/circulars/FAOP76940.pdf)
  for 8 November, 14:20–15:40 IST. No internal minute gaps were observed.
  Confirm the actual session for each prospective date, including subsequent
  December changes and earlier closure of expiring instruments.

## Financial scope and outstanding work

[NSE levies](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies)
confirm futures sale STT at 0.05% from 1 April 2026, consistent with the
previously recorded public tariff. Applicability of the customer's brokerage,
tax bases and contract-note rounding remains unverified. The
[NSE Clearing framework](https://www.nseclearing.in/risk-management/equity-derivatives/margins)
does not establish a historical account margin. Keep both constraints
unconfigured until effective, decision-time evidence is available.

Public retrieval did not yield the dated compressed contract master, the
monthly lot CSV or the preceding October close. Obtain
`NSE_FO_contract_02112026.csv.gz` and each relevant revision from
[NSE derivatives reports](https://www.nseindia.com/all-reports-derivatives)
and the NIFTY 50 close from [NSE Indices historical data](https://www.niftyindices.com/reports/historical-data).
Join FUTIDX, NIFTY and expiry to contemporaneous provider mapping. Record
the exact tick conversion, lot, multiplier, currency, publication times and
hashes before accepting a schedule. Follow the register for contemporaneous
margin snapshots, independent tariff examples, authorized depth observations
and non-overlapping expiry cycles. None of these can be reconstructed from
the observed volume divisibility or one-minute prices.
