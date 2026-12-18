# Phase 4A · Execution integrity

Scope covers simulated opening-price fills. No strategy conditions are inferred.
Use the [research protocol](../strategies/orb-phase3-research.md) for the remaining
decisions before any strategy experiment.

## Migration

**The approved default changes missed entries.** New BacktestConfig instances
use MissedEntryPolicy.CANCEL. For exact legacy queue behavior, including
when loading an older config without a policy field, explicitly pass
`missed_entry_policy=MissedEntryPolicy.RETRY`. The previous-volume guard
defaults to off. Record both options with each replay.

```python
from quantedge.backtesting import BacktestConfig, BacktestEngine, MissedEntryPolicy

config = BacktestConfig(
    **legacy_config_fields,
    missed_entry_policy=MissedEntryPolicy.RETRY,
    guard_previous_zero_volume=False,
)
result = BacktestEngine().run(
    config, candles, signals, invalidations={signal_id: invalidation_time},
)
```

The optional invalidations argument maps submitted IDs to aware instants
when cancellation became known. Unknown IDs, naive times and times before
submission fail validation. An invalidation at a prospective fill instant
prevents entry. A later one never reverses a fill. Retain the supplied
mapping with the experiment because only effective cancellations appear
as terminal events. No trading condition is inferred from prices.

## Reading a result

The existing three-argument BacktestEngine.run call still works. New results
retain the sorted submitted_signals, signal_timing, signal_events and
zero_volume_closes. The additional fields change the serialized result shape.
Legacy results without submitted_signals can still be read. They have no
auditable signal history. Do not interpret an absent historical ledger as
evidence of zero rejected signals.

Each submitted signal has a RECEIVED event at its supplied generated_at.
This is the input timestamp, which may be a historical label. Join by
signal_id within one run to recover the original levels, direction,
instrument, strategy, version and expires_at. The tuple index is the event
sequence within a run. Ties retain stable replay order. Use terminal_events
to count one final outcome per input. A fill terminates the signal, while
the linked trade describes the subsequent position exit.

## Timing and missed entries

- NEXT_OPEN retains the strict generated_at < open_time comparison.
  AVAILABLE_AT permits equality. In that mode, generated_at must be when the
  information is actually available, including delay. A decision using
  a completed candle cannot predate its close. The engine cannot verify the
  provenance of a caller's timestamp.
- An open at expires_at is too late. A signal labelled on a minute boundary
  under NEXT_OPEN with a one-minute validity window has no eligible open.
  No artificial extension or timestamp shift is applied.
- Only supplied opens can be attempted. Scheduled runs still require complete
  data. Inputs outside the configured time window or trading session are
  retained as IGNORED. A signal generated at or after the entry cutoff cannot
  enter. Pending signals expire at the earliest applicable deadline, with
  expiry taking reporting priority over simultaneous invalidation, followed
  by cutoff or IST date change. This tie-break affects attribution only.
- In the existing queue, earlier generation wins. Scheduled ties sort by
  signal ID and legacy ties keep input order. One attempt per open is allowed.
  A prior position blocks entry even if it closes during this bar. Conflicts
  and positions terminate the signal as IGNORED under CANCEL. Under RETRY
  they record BLOCKED and allow another eligible open while valid. The same
  policy applies to the optional volume guard. A reached session cap is final. A failed gap check consumes that attempt and
  permanently rejects the signal. No other signal takes its place at that open.
- The last data bar cannot open a new position. At replay completion the
  reporting horizon is the last included candle close. An input with no
  observable resolution is UNRESOLVED, never assumed expired. For an input
  generated after available observations this record is dated at submission.
  The ledger describes the supplied batch, including out-of-window inputs.
  It must not be fed back into strategy decisions.

## Event vocabulary

| Disposition | Reason codes | Terminal |
| --- | --- | --- |
| SUBMITTED | RECEIVED | No |
| BLOCKED | POSITION_OPEN, CONFLICT, PREVIOUS_ZERO_VOLUME, FINAL_BAR | No |
| INVALIDATED | CALLER_INVALIDATION | Yes |
| FILLED | ENTRY_FILLED | Yes |
| REJECTED | INVALID_GAP, including slippage moving the attempt outside the proposed levels | Yes |
| EXPIRED | EXPIRED at the actual deadline | Yes |
| IGNORED | OUTSIDE_WINDOW, OUTSIDE_SESSION, ENTRY_CUTOFF, SESSION_LIMIT, POSITION_OPEN, CONFLICT, PREVIOUS_ZERO_VOLUME | Yes |
| UNRESOLVED | END_OF_DATA | Yes for this replay only |

Both fills and gap rejections record the attempted price. Each fill must match
one trade with the same IDs, instrument, direction, entry time and price.
Reconciliation runs at result construction and on validated JSON reload.
It detects missing, duplicate and unmatched records. It does not recompute
P&L or authenticate inputs. Trade IDs may recur across scenarios.

## Volume and prices

The closing timestamps of processed bars with reported volume zero appear
in zero_volume_closes. The subset with an open position or a successful
entry, including entry-bar exits, appears in zero_volume_exposure_closes.
With guard_previous_zero_volume enabled, only the immediately preceding
completed minute on the same IST date within the replayed session can block
entry. No observation before a gap or session start is carried forward.
A missing volume is unknown and does not trigger this guard. Current-bar volume is
never used to approve or veto its opening fill. The diagnostic preserves
the existing OHLC simulation, including exits. A simulated price on a flagged
bar does not prove liquidity. Compare exposure intervals against these flags
before interpreting results.

Slippage must be finite and satisfy 0 <= bps < 10000. A value that would
round the sell multiplier to zero under the Decimal context also fails
configuration validation. Valid inputs retain the prior adverse adjustment.
