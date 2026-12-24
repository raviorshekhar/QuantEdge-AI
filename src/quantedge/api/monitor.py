"""Loopback-only monitor of a recovered paper session or the repository sample."""

import argparse
import fcntl
from contextlib import contextmanager, nullcontext
import os
from datetime import date
from tempfile import TemporaryDirectory
from pathlib import Path

from quantedge.api.dashboard import make_server
from quantedge.market_data.csv_reader import load_candles
from quantedge.paper_trading.replay import PaperReplay


def snapshot(run: PaperReplay) -> dict:
    signal, pos, trade, opening = run.signal, run.position, run.trade, run.opening
    last = run.bars[-1] if run.bars else None
    reported = run.price if run.health in ("RECORDED", "REPLAY") else None
    if reported is None and last and run.health == "REPLAY":
        reported = last.close
    risk = trade.accounting.risk if trade else None
    return dict(
        closed_risk=dict(planned=risk.plan.price_risk_amount, filled=risk.filled_risk_amount,
                         net_r=trade.realized_net_r, stop=risk.effective_stop,
                         target=risk.effective_target) if risk else None,
        source="Offline paper replay · " + run.config.instrument_id,
        health=dict(status=run.health, fresh=False, price=reported,
                    last_received=run.at, last_trade=run.last_trade),
        candles=[b.model_dump(mode="json") for b in run.bars],
        initial_capital=run.config.initial_capital,
        currency=(run.config.economics.contracts.instrument.currency if run.config.economics else None),
        opening_range=dict(high=opening.high, low=opening.low,
                           start=opening.start, end=opening.end) if opening else None,
        signals=[dict(signal_id=signal.signal_id, direction=signal.direction.value,
                      generated=signal.generated_at, expires=signal.expires_at,
                      status=run.status, reason=run.reason, entry=signal.suggested_entry,
                      stop=signal.suggested_stop_loss, target=signal.suggested_target)] if signal else [],
        position=dict(direction=signal.direction.value, quantity=pos["decision"].quantity,
                      entry=pos["entry_price"], stop=pos["stop"], target=pos["target"],
                      opened=pos["entry_time"], margin=pos["decision"].margin,
                      planned=pos["risk"].plan.price_risk_amount,
                      costs=pos["risk"].estimated_stop_costs,
                      estimate=pos["risk"].estimated_loss_at_stop,
                      risk=pos["risk"].filled_risk_amount) if pos else None,
        trades=[dict(trade_id=trade.trade_id, direction=trade.direction.value,
                     quantity=trade.quantity, entry=trade.entry_price, exit=trade.exit_price,
                     opened=trade.entry_time, closed=trade.exit_time,
                     opening_fee=trade.accounting.entry_costs.total,
                     closing_fee=trade.accounting.exit_costs.total,
                     gross=trade.gross_pnl, charges=trade.charges, net=trade.net_pnl,
                     reason=trade.exit_reason.value)] if trade else [],
        gross=trade.gross_pnl if trade else 0, net=trade.net_pnl if trade else 0,
    )


@contextmanager
def state_owner(directory: Path):
    """Hold a process-exclusive advisory lease for the entire server lifetime."""
    fd = os.open(directory / ".workspace.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("State directory already in use. Stop the other workspace first.") from None
        yield
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--journal", type=Path)
    source.add_argument("--sample", action="store_true")
    source.add_argument("--demo", action="store_true", help="interactive synthetic paper session")
    source.add_argument("--history", type=Path, help="private historical minute Parquet")
    parser.add_argument("--date", type=date.fromisoformat, help="historical date in IST")
    parser.add_argument("--state", type=Path, default=Path.home() / ".quantedge" / "offline")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--v2", action="store_true", help="use the private offline V2 workspace")
    args = parser.parse_args()
    if bool(args.history) != bool(args.date):
        parser.error("Use --history with --date YYYY-MM-DD")
    if args.demo or args.history:
        args.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = args.state.stat()
        if args.state.is_symlink() or info.st_uid != os.getuid() or info.st_mode & 0o077:
            parser.error("Choose a private state directory with mode 0700")
    with state_owner(args.state) if args.demo or args.history else nullcontext():
        _serve(args)


def _serve(args):
    controller = None
    if args.demo or args.history:
        if args.demo:
            from quantedge.api.demo import Demo
            controller = Demo(args.state)
        else:
            from quantedge.api.history import History
            controller = History(args.history, args.date, args.state)
        read = controller.read
    elif args.sample:
        bars = load_candles(Path("data/sample/nifty_futures_sample.csv"))
        def read():
            return dict(source="CSV fixture · chart only · no strategy or fills",
                        candles=[b.model_dump(mode="json") for b in bars],
                        health=dict(status="SAMPLE", price=bars[-1].close, fresh=False))
    else:
        def read():
            run = PaperReplay(args.journal)
            data = snapshot(run)
            if args.v2:
                data["events"] = run.recovered_events()
            return data
    read()
    serve_local(read, args.port, controller=controller, private=bool(args.journal), v2=args.v2)


def serve_local(read, port, *, controller=None, private=False, start=None, finished=None, v2=False,
                observation_v2=False):
    with TemporaryDirectory() as temp, make_server(
            read, port, demo=controller, private=private, v2=v2, observation_v2=observation_v2) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        if server.capability:
            launcher = Path(temp) / "QuantEdge.html"
            launcher.touch(mode=0o600)
            launcher.write_text(
                '<!doctype html><meta name="referrer" content="no-referrer">'
                f'<a href="{url}#{server.capability}">Open private QuantEdge workspace</a>'
            )
            print(launcher.as_uri(), flush=True)
        else:
            print(url, flush=True)
        try:
            if start:
                start()
            if finished:
                server.timeout = 0.25
                while not finished():
                    server.handle_request()
            else:
                server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
