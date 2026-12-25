"""Synthetic, single-writer dashboard exercise. No provider, token or trading defaults."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from threading import RLock
from uuid import UUID, uuid4

from quantedge.api.monitor import snapshot
from quantedge.backtesting import BacktestConfig, BacktestSession, Economics
from quantedge.backtesting.orb_research import replay_orb
from quantedge.backtesting.costs import CostPeriod, CostRule, CostSchedule
from quantedge.instruments.models import Instrument
from quantedge.instruments.specifications import ContractSchedule, ContractSpecification
from quantedge.market_data.depth import Depth
from quantedge.market_data.models import MarketCandle
from quantedge.paper_trading.journal import Journal, JournalConflict
from quantedge.paper_trading.manual import ManualReplay
from quantedge.paper_trading.replay import dump
from quantedge.risk.models import RiskGeometry
from quantedge.risk.sizing import MarginRequirement, SizingPolicy

# All numbers here belong exclusively to a fictitious instrument and replay clock.
ID = "DEMO-FUT-SYNTHETIC"
START = datetime(2026, 11, 18, 3, 45, tzinfo=timezone.utc)
MINUTE = timedelta(minutes=1)
SECOND = timedelta(seconds=1)
COUNT = 385
END = START + COUNT * MINUTE


def _fixture_config():
    day = START.date()
    spec = ContractSpecification(
        instrument_id=ID, valid_from=day, valid_until=day + timedelta(days=1),
        expiry_date=day, tick_size=D("0.25"), lot_size=5, point_value_per_unit=D("2"),
        currency="INR", source_reference="synthetic", specification_version="demo",
    )
    instrument = Instrument(
        instrument_id=ID, underlying_id="SYNTHETIC", instrument_type="FUTURE", exchange="NSE",
        currency="INR", name="Synthetic example", symbol=ID, expiry_date=day,
    )
    margin = MarginRequirement(instrument_id=ID, currency="INR", known_at=START,
                               valid_from=START, valid_until=END, margin_per_lot=D("50"),
                               source_reference="synthetic", version="demo")
    period = CostPeriod(
        schedule_id="synthetic", version="demo", source_reference="synthetic", currency="INR",
        valid_from=day, valid_until=spec.valid_until,
        rules=tuple(CostRule(name="demo", side=side, basis="FLAT", value=D(value),
                             rounding="DOWN", quantum=D("0.01"))
                    for side, value in [("BUY", "2"), ("SELL", "3")]),
    )
    terms = Economics(
        contracts=ContractSchedule(instrument=instrument, specifications=[spec]),
        sizing=SizingPolicy(margins=[margin], fixed_quantity=10, reserve=D("100"),
                            risk_budget=D("1500")),
        geometry=RiskGeometry(stop_basis="PLANNED_PRICE", target_basis="FILLED_R",
                              reward_multiple=D(2), target_rounding="DOWN"),
        daily_planned_risk_cap=D("1500"), execution_rounding="ADVERSE",
        costs=CostSchedule(periods=[period]),
    )
    session = BacktestSession(start=START, entry_cutoff=END - 2 * MINUTE,
                              square_off=END, max_entries=1)
    return BacktestConfig(instrument_id=ID, start_time=START, end_time=END,
                          initial_capital=D("10000"), sessions=[session], economics=terms,
                          slippage_bps=D("1"), signal_timing="AVAILABLE_AT")


def _bar(i):
    # A bounded zigzag of integer tick offsets exercises both chart directions.
    def value(n):
        if n < 15:
            return D(25100 + (7 * n) % 13)
        if n == 15:
            return D(25120)
        return D(25124 + (n * 5) % 11 + min((n - 16) // 4, 58) - (n // 71) * 9)
    op, close = value(max(0, i - 1)), value(i)
    return MarketCandle(instrument_id=ID, timestamp=START + i * MINUTE, open=op,
                        close=close, high=max(op, close) + 2, low=min(op, close) - 2,
                        volume=100 + i % 29)


class Demo:
    """Server-authoritative virtual time. Only an explicit user command can advance it."""

    actions = frozenset({"ACCEPT", "REJECT", "STEP", "TICK", "FAST", "FINISH", "RESET", "RELOAD"})

    def __init__(self, directory: Path):
        self.directory = directory
        self.lock = RLock()
        self.revision = 0
        self.pointer = directory / "demo-active"
        if self.pointer.exists():
            self.path = directory / (UUID(self.pointer.read_text()).hex + ".sqlite")
            self._restore()
        else:
            self._start()

    def _restore(self):
        run = ManualReplay(self.path)
        if run.config != _fixture_config() or run.max_age != 5 * SECOND:
            raise ValueError("Unexpected synthetic session configuration")
        self.run = run
        self.recovery = ("Interrupted decision · no fill" if run.status == "ACCEPTED"
                         else "Journal verified")

    def _verified_batches(self):
        if self.pointer.is_symlink() or self.pointer.read_text() != self.path.stem:
            raise JournalConflict("Active session changed")
        batches = Journal(self.path).initial_batches
        if not self.run.matches_history(batches):
            raise JournalConflict("Journal changed. Recover before continuing.")
        return batches

    def _start(self):
        self.path = self.directory / (uuid4().hex + ".sqlite")
        self.run = ManualReplay.create(self.path, _fixture_config(), max_age=5 * SECOND)
        self.recovery = "New synthetic session"
        self._advance(START + 16 * MINUTE)
        pending = self.path.with_suffix(".pending")
        pending.write_text(self.path.stem)
        pending.replace(self.pointer)

    def _advance(self, until):
        while len(self.run.bars) < COUNT:
            bar = _bar(len(self.run.bars))
            # Play, step and fast-forward must consume the same book sequence.
            # Only the already completed close is available to the simulated book.
            if self.run.position:
                for offset in (10, 20, 30, 40, 50):
                    at = bar.open_time + offset * SECOND
                    if (self.run.position and self.run.at < at <= until
                            and at > self.run.position["entry_time"] + SECOND):
                        bid = self.run.bars[-1].close + D(offset // 10 - 3) / 4
                        self._publish(bid, at)
            if bar.close_time > until:
                break
            self.run.completed(bar, bar.close_time)
        self.run.advance(until)

    def _quote(self, bid):
        at = self.run.at + SECOND
        self._advance(at)
        self._publish(bid, at)

    def _publish(self, bid, at):
        self.run.depth(Depth(instrument_id=ID, bid=bid, ask=bid + D("0.25"),
                             bid_qty=20, ask_qty=20, exchange_at=at, provider_at=at, received_at=at))

    def apply(self, action, revision, signal_id):
        with self.lock:
            run = self.run
            if (revision != self.revision or action not in self.actions
                    or signal_id != (run.signal.signal_id if run.signal else None)):
                return None
            if action != "RELOAD":
                self._verified_batches()
            if self.recovery == "Recovery required" and action != "RELOAD":
                return None
            if action in ("ACCEPT", "REJECT") and run.status != "PENDING":
                return None
            if action == "RESET" and run.position:
                return None
            if action in ("STEP", "FAST", "TICK", "FINISH") and run.at >= END:
                return None
            self.revision += 1
            try:
                if action == "RELOAD":
                    self._restore()
                elif action == "RESET":
                    self._start()
                elif action in ("ACCEPT", "REJECT"):
                    # Receipt is the current virtual instant. Prices come later.
                    run.decide(action, run.at, reason="manual" if action == "REJECT" else None)
                    if run.status == "ACCEPTED":
                        self._quote(D("25120"))
                        if run.position:
                            self._quote(D("25124"))
                else:
                    delta = dict(TICK=SECOND, STEP=MINUTE, FAST=30 * MINUTE, FINISH=END - run.at)
                    self._advance(min(END, run.at + delta[action]))
            except Exception:
                self.recovery = "Recovery required"
                raise
            return self.read()

    def read(self):
        with self.lock:
            run = self.run
            data = snapshot(run)
            book = run.book
            fresh = bool(book and book.exchange_at and run.at - book.exchange_at < run.max_age and not run.unresolved)
            remaining = (max(0, (run.signal.expires_at - run.at) // SECOND)
                         if run.signal and run.status in ("PENDING", "ACCEPTED") else 0)
            batches = self._verified_batches()[1:]
            # Bind the chart prefix to the original proposal. A later observation,
            # even at the same clock instant, must never expand that prefix.
            if run.signal and run.status != "PENDING":
                proposals = [(i, event) for i, batch in enumerate(batches, 1)
                             for event in batch.events if event["type"] == "PROPOSED"]
                if len(proposals) != 1 or proposals[0][1]["signal"] != dump(run.signal):
                    raise JournalConflict("Inconsistent proposal history")
                seq = proposals[0][0]
                prefix = batches[:seq]
                if all(b.observation["kind"] == "bar" for b in prefix) and all(
                    b.observation["bar"] == data["candles"][i]
                    and datetime.fromisoformat(b.observation["at"]) == run.bars[i].close_time
                    for i, b in enumerate(prefix)
                ):
                    choices = [b.observation["at"] for b in batches[seq:]
                               if b.observation["kind"] == "decision"]
                    if len(choices) > 1:
                        raise JournalConflict("Ambiguous decision")
                    data["choice_at"] = choices[0] if choices else None
                    data["proposal_sequence"] = seq
                    data["run_id"] = sha256(self.path.stem.encode()).hexdigest()
            events = [dict(at=b.observation["at"], type=e["type"], reason=e.get("reason"))
                      for b in batches for e in b.events]
            data.update(source="Synthetic demo · simulated clock", demo=True, total=COUNT,
                        revision=self.revision, now=run.at, remaining=remaining,
                        recovery=self.recovery, events=events, valuation=run.valuation(run.at),
                        bid=book.bid if fresh else None, ask=book.ask if fresh else None)
            status = "SIMULATED" if run.at < END else "SESSION CLOSED"
            data["health"].update(status=run.health if run.unresolved else status,
                                  fresh=fresh, last_received=run.at)
            if fresh and self.recovery != "Recovery required":
                data["display_depth"] = [dict(bid=book.bid, ask=book.ask,
                                              bid_qty=book.bid_qty, ask_qty=book.ask_qty)]
            if run.unresolved or self.recovery == "Recovery required":
                data["health"].update(fresh=False, price=None)
                data["valuation"] = None
            if len(run.bars) == COUNT:
                result = replay_orb(run.config, list(run.bars))
                data["backtest"] = dict(gross=result.total_gross_pnl, net=result.total_net_pnl,
                                        charges=result.total_charges, trades=len(result.trades),
                                        drawdown=result.max_drawdown_pct,
                                        reason=(result.trades[-1].exit_reason.value if result.trades else
                                                result.terminal_events[0].reason.value))
            return data
