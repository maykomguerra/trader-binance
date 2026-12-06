"""TB-009-B: point-in-time market-structure features (offline, research only).

Tops/bottoms, Dow structure and Fibonacci levels are usually drawn AFTER the
chart is known. Here every feature exists only from the bar at which it could
have been known (TB-ARCH-002 section 6):

- A pivot HIGH at bar i is confirmed at the CLOSE of bar i + k: its high is
  strictly above the k highs before it and not below the k highs after it
  (LOW symmetric). Left strict / right non-strict makes ties deterministic.
- Dow structure uses only confirmed pivots.
- Fibonacci retracements/extensions use the last confirmed up-swing
  (confirmed LOW followed by a later confirmed HIGH).

Truncation property (tested in CI): the features computed at bar t from
bars[:t+1] are identical to those computed from a longer history and then
filtered to `confirmed_at <= close_time(t)`; a confirmed pivot never moves
(no repaint). Decimal prices, no network, not a trading signal by itself.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum

from .indicators import _admit
from .market import Candle, _decimal

_PRECISION = 34
_ONE = Decimal(1)


class PivotKind(str, Enum):
    HIGH = "HIGH"
    LOW = "LOW"


@dataclass(frozen=True, slots=True)
class Pivot:
    kind: PivotKind
    bar_open_time: datetime   # the pivot bar itself
    confirmed_at: datetime    # close of bar i + k: first instant it is known
    price: Decimal


class StructureTrend(str, Enum):
    UP = "UP"            # higher highs and higher lows
    DOWN = "DOWN"        # lower highs and lower lows
    SIDEWAYS = "SIDEWAYS"
    UNDEFINED = "UNDEFINED"  # fewer than two confirmed highs or lows


def _k(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 50:
        raise ValueError("pivot k must be integer in [1, 50]")
    return value


def confirmed_pivots(bars: tuple[Candle, ...], k: int, *, as_of: datetime) -> tuple[Pivot, ...]:
    """All pivots confirmed by `as_of`, in confirmation order (HIGH before LOW
    when both are confirmed by the same bar)."""
    _k(k)
    admitted = _admit(bars, 1, as_of=as_of)
    out: list[Pivot] = []
    n = len(admitted)
    for i in range(k, n - k):
        bar = admitted[i]
        left, right = admitted[i - k:i], admitted[i + 1:i + k + 1]
        confirmed = admitted[i + k].close_time
        if all(bar.high > b.high for b in left) and all(bar.high >= b.high for b in right):
            out.append(Pivot(PivotKind.HIGH, bar.open_time, confirmed, bar.high))
        if all(bar.low < b.low for b in left) and all(bar.low <= b.low for b in right):
            out.append(Pivot(PivotKind.LOW, bar.open_time, confirmed, bar.low))
    return tuple(out)


def _last(pivots: tuple[Pivot, ...], kind: PivotKind, count: int) -> list[Pivot]:
    return [p for p in pivots if p.kind is kind][-count:]


def last_pivot(pivots: tuple[Pivot, ...], kind: PivotKind) -> Pivot | None:
    found = _last(pivots, kind, 1)
    return found[0] if found else None


def dow_trend(pivots: tuple[Pivot, ...]) -> StructureTrend:
    """Dow structure from the last two confirmed highs and lows."""
    highs, lows = _last(pivots, PivotKind.HIGH, 2), _last(pivots, PivotKind.LOW, 2)
    if len(highs) < 2 or len(lows) < 2:
        return StructureTrend.UNDEFINED
    if highs[1].price > highs[0].price and lows[1].price > lows[0].price:
        return StructureTrend.UP
    if highs[1].price < highs[0].price and lows[1].price < lows[0].price:
        return StructureTrend.DOWN
    return StructureTrend.SIDEWAYS


def breaks_last_low(close: Decimal, pivots: tuple[Pivot, ...]) -> bool:
    """Structural invalidation: a close below the last confirmed LOW."""
    low = last_pivot(pivots, PivotKind.LOW)
    return low is not None and close < low.price


@dataclass(frozen=True, slots=True)
class UpSwing:
    low: Pivot
    high: Pivot

    @property
    def size(self) -> Decimal:
        return self.high.price - self.low.price

    def retracement(self, ratio: Decimal) -> Decimal:
        """H - r x (H - L)."""
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            return +(self.high.price - ratio * self.size)

    def extension(self, ratio: Decimal) -> Decimal:
        """L + e x (H - L); e = 1.272 puts the target 27.2% of the swing above H."""
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            return +(self.low.price + ratio * self.size)


def last_up_swing(pivots: tuple[Pivot, ...]) -> UpSwing | None:
    """Last confirmed HIGH and the last confirmed LOW whose bar precedes it."""
    high = last_pivot(pivots, PivotKind.HIGH)
    if high is None:
        return None
    lows = [p for p in pivots if p.kind is PivotKind.LOW
            and p.bar_open_time < high.bar_open_time]
    if not lows or lows[-1].price >= high.price:
        return None
    return UpSwing(lows[-1], high)


def touch_with_rejection(
    bar: Candle, level: Decimal, atr: Decimal, tolerance_atr: Decimal = Decimal("0.25"),
) -> bool:
    """Low within +/- tolerance x ATR of the level and close above the level."""
    _decimal(level, "level", positive=True)
    _decimal(atr, "atr", positive=False)
    _decimal(tolerance_atr, "tolerance_atr", positive=False)
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        band = tolerance_atr * atr
        return abs(bar.low - level) <= band and bar.close > level


def nearest_touched_level(
    bar: Candle, swing: UpSwing, ratios: tuple[Decimal, ...], atr: Decimal,
    tolerance_atr: Decimal = Decimal("0.25"),
) -> Decimal | None:
    """First ratio (in the declared order) whose level the bar touched and rejected."""
    if not ratios or not all(isinstance(r, Decimal) and 0 < r < _ONE for r in ratios):
        raise ValueError("ratios must be Decimals in (0, 1)")
    for ratio in ratios:
        if touch_with_rejection(bar, swing.retracement(ratio), atr, tolerance_atr):
            return ratio
    return None
