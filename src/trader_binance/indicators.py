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
