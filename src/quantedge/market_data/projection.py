"""Indicative-only projection of Upstox V3 full-mode market data."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from quantedge.market_data.models import MarketCandle


@dataclass(frozen=True, slots=True)
class MarketView:
    """Provider observations. Depth has no exchange timestamp or execution authority."""

    price: Decimal | None
    trade_at: datetime | None
    depth: tuple[tuple[Decimal, int, Decimal, int], ...]
    candles: tuple[MarketCandle, ...]


def _time(ms):
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)


def _side(price, quantity):
    value = Decimal(str(price))
    if (not value.is_finite() or value < 0 or quantity < 0
            or (quantity == 0) != (value == 0)):
        raise ValueError("Invalid depth side")
    return value


def project_market(market, *, instrument_id: str, start: datetime, stamp: datetime) -> MarketView:
    """Called after D5 validation. I1 labels are interpreted as interval opens.

    Only publish a provider-supplied bar whose entire interval elapsed by
    envelope time. Do not finalize a forming bar by carrying its values forward.
    """
    depth = []
    for q in market.marketLevel.bidAskQuote:
        bid, ask = _side(q.bidP, q.bidQ), _side(q.askP, q.askQ)
        if depth:
            last_bid, _, last_ask, _ = depth[-1]
            if (bid and bid >= last_bid) or (ask and (not last_ask or ask <= last_ask)):
                raise ValueError("Invalid level ordering")
        depth.append((bid, q.bidQ, ask, q.askQ))

    price = trade_at = None
    trade = getattr(market, "ltpc", None)
    if trade and trade.ltt:
        at = _time(trade.ltt)
        if at > stamp:
            raise ValueError("Trade after envelope")
        if at >= start:
            price = Decimal(str(trade.ltp))
            if not price.is_finite() or price <= 0:
                raise ValueError("Invalid trade")
            trade_at = at

    bars = {}
    for item in getattr(getattr(market, "marketOHLC", None), "ohlc", ()):
        if item.interval != "I1":
            continue
        at = _time(item.ts)
        if at > stamp or at.second or at.microsecond:
            raise ValueError("Invalid I1 label")
        if at < start or at + timedelta(minutes=1) > stamp:
            continue
        candle = MarketCandle(instrument_id=instrument_id, timestamp=at, volume=item.vol,
                              open=item.open, high=item.high, low=item.low, close=item.close)
        if bars.setdefault(at, candle) != candle:
            raise ValueError("Conflicting I1 candles")
    return MarketView(price, trade_at, tuple(depth), tuple(bars[t] for t in sorted(bars)))
