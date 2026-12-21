"""Loopback-only monitor of a recovered paper session or the repository sample."""

import argparse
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
    return dict(
        source="Offline paper replay · " + run.config.instrument_id,
        health=dict(status=run.health, fresh=False, price=reported,
                    last_received=run.at, last_trade=run.last_trade),
        candles=[b.model_dump(mode="json") for b in run.bars],
        opening_range=dict(high=opening.high, low=opening.low) if opening else None,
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--journal", type=Path)
    source.add_argument("--sample", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    if args.sample:
        bars = load_candles(Path("data/sample/nifty_futures_sample.csv"))
        def read():
            return dict(source="CSV fixture · chart only · no strategy or fills",
                        candles=[b.model_dump(mode="json") for b in bars],
                        health=dict(status="SAMPLE", price=bars[-1].close, fresh=False))
    else:
        def read():
            return snapshot(PaperReplay(args.journal))
    read()
    with make_server(read, args.port) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
