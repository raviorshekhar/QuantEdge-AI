"""Recorded full-mode Upstox V3 book projections. No transport or credentials."""

import json
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


class Depth(BaseModel):
    """Quantities are underlying units, never contracts or aggregate book totals."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instrument_id: str = Field(min_length=1)
    bid: Decimal = Field(strict=True, gt=0, allow_inf_nan=False)
    ask: Decimal = Field(strict=True, gt=0, allow_inf_nan=False)
    bid_qty: int = Field(strict=True, ge=0)
    ask_qty: int = Field(strict=True, ge=0)
    provider_at: AwareDatetime
    received_at: AwareDatetime
    # Only independently time-stamped books or explicit synthetic fixtures
    # may provide this. V3 currentTs and LTPC.ltt cannot establish it.
    exchange_at: AwareDatetime | None = None

    @field_validator("provider_at", "received_at")
    @classmethod
    def normalize(cls, v):
        return v.astimezone(timezone.utc)

    @field_validator("exchange_at")
    @classmethod
    def normalize_exchange(cls, value):
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def check(self):
        if self.exchange_at is not None and self.exchange_at > self.provider_at:
            raise ValueError("Exchange book timestamp follows provider timestamp")
        if self.ask <= self.bid or self.provider_at > self.received_at:
            raise ValueError("Invalid book or timestamp")
        return self

    def side(self, buy: bool):
        return (self.ask, self.ask_qty) if buy else (self.bid, self.bid_qty)


def subscription(instrument_key: str) -> bytes:
    """Prepare a single-key full-mode request. This does not open a connection."""
    if not instrument_key.startswith("NSE_FO|") or not instrument_key[7:].isalnum():
        raise ValueError("Expected one futures key")
    return json.dumps({"guid": str(uuid4()), "method": "sub",
                       "data": {"mode": "full", "instrumentKeys": [instrument_key]}}).encode()


def decode_depth(raw: bytes, response_factory, *, instrument_key: str, instrument_id: str,
                 received_at: datetime) -> Depth:
    """Require the generated V3 schema, verified one-key mapping and full D5 live data."""
    try:
        if not isinstance(raw, bytes) or not instrument_key.startswith("NSE_FO|") or not instrument_key[7:]:
            raise ValueError
        msg = response_factory()
        msg.ParseFromString(raw)
        if msg.type != 1 or set(msg.feeds) != {instrument_key} or msg.currentTs <= 0:
            raise ValueError
        feed = msg.feeds[instrument_key]
        if feed.requestMode != 1 or not feed.fullFeed.HasField("marketFF"):
            raise ValueError
        quotes = feed.fullFeed.marketFF.marketLevel.bidAskQuote
        if not 1 <= len(quotes) <= 5:
            raise ValueError
        best = quotes[0]
        if any((q.bidQ and q.bidP > best.bidP) or (q.askQ and q.askP < best.askP)
               for q in quotes[1:]):
            raise ValueError
        return Depth(
            instrument_id=instrument_id, bid=Decimal(str(best.bidP)), ask=Decimal(str(best.askP)),
            bid_qty=best.bidQ, ask_qty=best.askQ, received_at=received_at,
            provider_at=datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=msg.currentTs),
        )
    except Exception:
        raise ValueError("Invalid or unavailable full depth") from None
