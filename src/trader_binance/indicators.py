"""Pure deterministic SMA/EMA over *admitted* closed Spot candles.

Important: source CODEX Trader EMA/SMA use frozen binary64 kernel semantics and
session-aware provenance. This adaptation intentionally uses decimal arithmetic;
it is a NEW crypto-domain contract, not byte-identical reuse of frozen behavior.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, localcontext

from .market import Candle, SpotSymbol, _utc

_WORK_PRECISION = 34  # fixed independent of caller's decimal context


@dataclass(frozen=True, slots=True)
class IndicatorValue:
    indicator: str
    pair: SpotSymbol
    timeframe: timedelta
    period: int
    as_of: datetime
    value: Decimal
    input_event_ids: tuple[str, ...]


def _admit(
    bars: tuple[Candle, ...], period: int, *, as_of: datetime
) -> tuple[Candle, ...]:
    if isinstance(period, bool) or not isinstance(period, int) or period < 1:
        raise ValueError("period must be a positive integer")
    if not isinstance(bars, tuple) or not bars or not all(isinstance(b, Candle) for b in bars):
        raise ValueError("bars must be a non-empty tuple of Candle")
    if len(bars) < period:
        raise ValueError("insufficient closed candles for warmup")
    cutoff = _utc(as_of, "as_of")
    first = bars[0]
    seen: set[str] = set()
    for index, bar in enumerate(bars):
        if bar.pair != first.pair or bar.timeframe != first.timeframe or bar.source != first.source:
            raise ValueError("mixed pair/timeframe/source in indicator input")
        if not bar.closed:
            raise ValueError("forming candle cannot inform an indicator")
        if bar.close_time > cutoff:
            raise ValueError("future candle (look-ahead) not allowed")
        if bar.source_event_id in seen:
            raise ValueError("duplicate source_event_id")
        seen.add(bar.source_event_id)
        if index > 0 and bars[index - 1].close_time != bar.open_time:
            raise ValueError("non-contiguous or unordered candle input")
    return bars


def sma_close(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Exact rolling-window SMA (latest period candles); no truncation to float."""
    admitted = _admit(bars, period, as_of=as_of)
    selected = admitted[-period:]
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        value = sum((bar.close for bar in selected), Decimal(0)) / Decimal(period)
        value = +value
    return IndicatorValue(
        "SMA_CLOSE", selected[-1].pair, selected[-1].timeframe,
        period, selected[-1].close_time, value,
        tuple(bar.source_event_id for bar in selected),
    )


def ema_close(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """SMA-seeded EMA using full causal prefix, oldest first, Decimal precision 34.

    The caller is responsible for the historical start anchor. Different valid
    start anchors can produce different EMA values; this is NOT a stabilized EMA.
    """
    admitted = _admit(bars, period, as_of=as_of)
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        seed = sum((b.close for b in admitted[:period]), Decimal(0)) / Decimal(period)
        alpha = Decimal(2) / Decimal(period + 1)
        ema = seed
        for bar in admitted[period:]:
            ema = alpha * bar.close + (Decimal(1) - alpha) * ema
        value = +ema
    return IndicatorValue(
        "EMA_CLOSE", admitted[-1].pair, admitted[-1].timeframe,
        period, admitted[-1].close_time, value,
        tuple(b.source_event_id for b in admitted),
    )


# --- TB-006-A: indicators for literature strategy families ------------------
# Same admission rules as SMA/EMA (closed, contiguous, single source, no
# look-ahead). All arithmetic is Decimal with fixed precision 34.


def _value(name: str, period: int, used: tuple[Candle, ...], value: Decimal) -> IndicatorValue:
    return IndicatorValue(
        name, used[-1].pair, used[-1].timeframe, period, used[-1].close_time,
        value, tuple(b.source_event_id for b in used),
    )


def highest_high(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Max HIGH of the latest `period` candles (Donchian upper band)."""
    selected = _admit(bars, period, as_of=as_of)[-period:]
    return _value("HIGHEST_HIGH", period, selected, max(b.high for b in selected))


def lowest_low(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Min LOW of the latest `period` candles (Donchian lower band)."""
    selected = _admit(bars, period, as_of=as_of)[-period:]
    return _value("LOWEST_LOW", period, selected, min(b.low for b in selected))


def close_return(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Simple return close[-1] / close[-1-period] - 1 (needs period+1 candles)."""
    selected = _admit(bars, period + 1, as_of=as_of)[-(period + 1):]
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        value = +(selected[-1].close / selected[0].close - Decimal(1))
    return _value("CLOSE_RETURN", period, selected, value)


def return_stdev(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Sample standard deviation of the latest `period` simple close returns.

    Per-bar (not annualized). Needs period+1 candles and period >= 2.
    """
    if isinstance(period, bool) or not isinstance(period, int) or period < 2:
        raise ValueError("period must be integer >= 2")
    selected = _admit(bars, period + 1, as_of=as_of)[-(period + 1):]
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        rets = [b.close / a.close - Decimal(1) for a, b in zip(selected, selected[1:])]
        mean = sum(rets, Decimal(0)) / Decimal(period)
        var = sum(((r - mean) ** 2 for r in rets), Decimal(0)) / Decimal(period - 1)
        value = +var.sqrt()
    return _value("RETURN_STDEV", period, selected, value)


def _true_ranges(selected: tuple[Candle, ...]) -> list[Decimal]:
    return [
        max(cur.high - cur.low, abs(cur.high - prev.close), abs(cur.low - prev.close))
        for prev, cur in zip(selected, selected[1:])
    ]


def atr_wilder(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Wilder ATR over the full admitted prefix (needs period+1 candles).

    Seeded with the mean of the first `period` true ranges, then Wilder
    smoothing. Like EMA, the value depends on the caller's start anchor.
    """
    admitted = _admit(bars, period + 1, as_of=as_of)
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        tr = _true_ranges(admitted)
        atr = sum(tr[:period], Decimal(0)) / Decimal(period)
        for value in tr[period:]:
            atr = (atr * Decimal(period - 1) + value) / Decimal(period)
        atr = +atr
    return _value("ATR_WILDER", period, admitted, atr)


def rsi_wilder(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Wilder RSI in [0, 100] over the full admitted prefix (needs period+1).

    No losses -> 100; no gains and no losses -> 50. Anchor-dependent like EMA.
    """
    admitted = _admit(bars, period + 1, as_of=as_of)
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        changes = [b.close - a.close for a, b in zip(admitted, admitted[1:])]
        gains = [c if c > 0 else Decimal(0) for c in changes]
        losses = [-c if c < 0 else Decimal(0) for c in changes]
        avg_gain = sum(gains[:period], Decimal(0)) / Decimal(period)
        avg_loss = sum(losses[:period], Decimal(0)) / Decimal(period)
        for g, l in zip(gains[period:], losses[period:]):
            avg_gain = (avg_gain * Decimal(period - 1) + g) / Decimal(period)
            avg_loss = (avg_loss * Decimal(period - 1) + l) / Decimal(period)
        if avg_loss == 0:
            value = Decimal(50) if avg_gain == 0 else Decimal(100)
        else:
            value = Decimal(100) - Decimal(100) / (Decimal(1) + avg_gain / avg_loss)
        value = +value
    return _value("RSI_WILDER", period, admitted, value)


def close_stdev(bars: tuple[Candle, ...], period: int, *, as_of: datetime) -> IndicatorValue:
    """Population standard deviation of the latest `period` closes (Bollinger)."""
    if isinstance(period, bool) or not isinstance(period, int) or period < 2:
        raise ValueError("period must be integer >= 2")
    selected = _admit(bars, period, as_of=as_of)[-period:]
    with localcontext() as ctx:
        ctx.prec = _WORK_PRECISION
        mean = sum((b.close for b in selected), Decimal(0)) / Decimal(period)
        var = sum(((b.close - mean) ** 2 for b in selected), Decimal(0)) / Decimal(period)
        value = +var.sqrt()
    return _value("CLOSE_STDEV", period, selected, value)
