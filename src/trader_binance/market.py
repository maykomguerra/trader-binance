"""Pure Spot candle model: Decimal, UTC and fractional volumes.

Raw exchange payload conversion is deliberately OUT of scope.
Float-to-Decimal coercion is prohibited at this domain boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import re

_VENUE = re.compile(r"^[A-Z][A-Z0-9_]{1,23}$", re.ASCII)
_ASSET = re.compile(r"^[A-Z0-9]{2,20}$", re.ASCII)


def _utc(value: datetime, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _decimal(value: Decimal, name: str, *, positive: bool) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal (never float)")
    if (positive and value <= 0) or (not positive and value < 0):
        raise ValueError(f"{name} must be {'positive' if positive else 'non-negative'}")
    return value


def _label(value: str, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} must be a nonempty trimmed string")
    return value


@dataclass(frozen=True, slots=True)
class SpotSymbol:
    """Explicit venue and base/quote assets; no implicit splitting of symbols."""

    venue: str
    symbol: str
    base_asset: str
    quote_asset: str

    def __post_init__(self) -> None:
        if not isinstance(self.venue, str) or not _VENUE.fullmatch(self.venue):
            raise ValueError("venue must be uppercase and explicit")
        for name in ("symbol", "base_asset", "quote_asset"):
            value = getattr(self, name)
            if not isinstance(value, str) or not _ASSET.fullmatch(value):
                raise ValueError(f"{name} must be uppercase A-Z0-9")
        if self.base_asset == self.quote_asset:
            raise ValueError("base_asset and quote_asset cannot be equal")
        if self.symbol != self.base_asset + self.quote_asset:
            raise ValueError("symbol must equal base_asset + quote_asset in this v1 contract")


@dataclass(frozen=True, slots=True)
class Candle:
    """One *declared* interval; closed=True is supplied evidence, not inferred.

    Not yet validated for completeness, time availability or exchange authenticity.
    The quality gate and indicator sequence checks are distinct.
    """

    pair: SpotSymbol
    timeframe: timedelta
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    base_volume: Decimal
    quote_volume: Decimal | None
    source: str
    source_event_id: str
    closed: bool

    def __post_init__(self) -> None:
        if not isinstance(self.pair, SpotSymbol):
            raise ValueError("pair must be SpotSymbol")
        if not isinstance(self.timeframe, timedelta) or self.timeframe <= timedelta():
            raise ValueError("timeframe must be positive timedelta")
        object.__setattr__(self, "open_time", _utc(self.open_time, "open_time"))
        object.__setattr__(self, "close_time", _utc(self.close_time, "close_time"))
        if self.close_time - self.open_time != self.timeframe:
            raise ValueError("candle interval must match timeframe exactly")
        for name in ("open", "high", "low", "close"):
            _decimal(getattr(self, name), name, positive=True)
        _decimal(self.base_volume, "base_volume", positive=False)
        if self.quote_volume is not None:
            _decimal(self.quote_volume, "quote_volume", positive=False)
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("OHLC bounds are inconsistent")
        if self.low > self.high:
            raise ValueError("low must not exceed high")
        _label(self.source, "source")
        _label(self.source_event_id, "source_event_id")
        if not isinstance(self.closed, bool):
            raise ValueError("closed must be a bool")
