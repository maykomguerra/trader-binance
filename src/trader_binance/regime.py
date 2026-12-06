"""TB-009-C: market regime classifier (Tharp G1 + DMI G3), point in time.

Layer C1 of the confluence funnel (TB-ARCH-002). It labels each closed bar of
a (daily) series with:

- direction (Tharp, "six market types"): trailing `lookback`-bar close change
  above +threshold -> UP, below -threshold -> DOWN, else SIDEWAYS;
- volatility: ATR(Wilder)/close above threshold -> VOLATILE, else CALM;
- trending (Didi/DMI, G3): NOT trending when ADX is below both DI+ and DI-, or
  when ADX is falling and <= 32.

Thresholds are DATA, not opinions: `calibrate_tharp_thresholds` takes the
median |change| and median ATR% of a calibration sample and REFUSES any bar
closing after 2024-12-31 (2025 is the sealed holdout, D-014/D-021). The
regime series carries `available_at` so lower-timeframe strategies read only
labels known at their decision time.

Series helpers are incremental and equal, bar by bar, to recomputing the
Wilder value over the same prefix (tested). Research only; no network.
"""
from __future__ import annotations

import bisect
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from enum import Enum

from .indicators import _admit
from .market import Candle, _decimal, _utc

_PRECISION = 34
_ZERO = Decimal(0)
_HUNDRED = Decimal(100)
SEALED_FROM = datetime(2025, 1, 1, tzinfo=timezone.utc)
DMI_FALLING_CEILING = Decimal(32)


def _period(value: int, name: str, minimum: int = 1) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= 1000:
        raise ValueError(f"{name} must be integer in [{minimum}, 1000]")
    return value


def wilder_atr_series(bars: tuple[Candle, ...], period: int) -> tuple[Decimal | None, ...]:
    """ATR at each index, identical to `atr_wilder(bars[:i+1], period)`."""
    _period(period, "period")
    out: list[Decimal | None] = [None] * len(bars)
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        trs: list[Decimal] = []
        atr: Decimal | None = None
        for i in range(1, len(bars)):
            prev, cur = bars[i - 1], bars[i]
            tr = max(cur.high - cur.low, abs(cur.high - prev.close), abs(cur.low - prev.close))
            if atr is None:
                trs.append(tr)
                if len(trs) == period:
                    atr = sum(trs, _ZERO) / Decimal(period)
                    out[i] = +atr
            else:
                atr = (atr * Decimal(period - 1) + tr) / Decimal(period)
                out[i] = +atr
    return tuple(out)


@dataclass(frozen=True, slots=True)
class DmiValue:
    plus_di: Decimal
    minus_di: Decimal
    adx: Decimal
    adx_previous: Decimal | None


def dmi_series(bars: tuple[Candle, ...], period: int) -> tuple[DmiValue | None, ...]:
    """Wilder DMI/ADX at each index (DI from index `period`; value from 2*period-1)."""
    _period(period, "period")
    out: list[DmiValue | None] = [None] * len(bars)
    p = Decimal(period)
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        seed_tr: list[Decimal] = []
        seed_pdm: list[Decimal] = []
        seed_mdm: list[Decimal] = []
        s_tr = s_pdm = s_mdm = _ZERO
        dxs: list[Decimal] = []
        adx: Decimal | None = None
        adx_prev: Decimal | None = None
        for i in range(1, len(bars)):
            prev, cur = bars[i - 1], bars[i]
            up, down = cur.high - prev.high, prev.low - cur.low
            pdm = up if up > down and up > 0 else _ZERO
            mdm = down if down > up and down > 0 else _ZERO
            tr = max(cur.high - cur.low, abs(cur.high - prev.close), abs(cur.low - prev.close))
            if len(seed_tr) < period:
                seed_tr.append(tr)
                seed_pdm.append(pdm)
                seed_mdm.append(mdm)
                if len(seed_tr) < period:
                    continue
                s_tr, s_pdm, s_mdm = sum(seed_tr, _ZERO), sum(seed_pdm, _ZERO), sum(seed_mdm, _ZERO)
            else:
                s_tr = s_tr - s_tr / p + tr
                s_pdm = s_pdm - s_pdm / p + pdm
                s_mdm = s_mdm - s_mdm / p + mdm
            if s_tr == 0:
                plus = minus = _ZERO
            else:
                plus, minus = _HUNDRED * s_pdm / s_tr, _HUNDRED * s_mdm / s_tr
            total = plus + minus
            dx = _ZERO if total == 0 else _HUNDRED * abs(plus - minus) / total
            if adx is None:
                dxs.append(dx)
                if len(dxs) == period:
                    adx = sum(dxs, _ZERO) / p
            else:
                adx_prev = adx
                adx = (adx * (p - 1) + dx) / p
            if adx is not None:
                out[i] = DmiValue(+plus, +minus, +adx, None if adx_prev is None else +adx_prev)
    return tuple(out)


def dmi_no_trend(value: DmiValue) -> bool:
    """G3 (Didi): no trend if ADX < DI+ and ADX < DI-, or ADX falling and <= 32."""
    if value.adx < value.plus_di and value.adx < value.minus_di:
        return True
    return (value.adx_previous is not None and value.adx < value.adx_previous
            and value.adx <= DMI_FALLING_CEILING)


class Direction(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    SIDEWAYS = "SIDEWAYS"


class Volatility(str, Enum):
    CALM = "CALM"
    VOLATILE = "VOLATILE"


@dataclass(frozen=True, slots=True)
class RegimeThresholds:
    direction_change: Decimal       # |close change over lookback| for UP/DOWN
    volatility_atr_fraction: Decimal  # ATR/close above this is VOLATILE
    lookback: int = 91              # 13 weeks of daily bars (Tharp)
    atr_period: int = 20
    dmi_period: int = 14
    calibrated_until: date | None = None  # last calibration day (must be < 2025)

    def __post_init__(self) -> None:
        _decimal(self.direction_change, "direction_change", positive=True)
        _decimal(self.volatility_atr_fraction, "volatility_atr_fraction", positive=True)
        _period(self.lookback, "lookback")
        _period(self.atr_period, "atr_period")
        _period(self.dmi_period, "dmi_period", 2)
        if self.calibrated_until is not None and self.calibrated_until >= SEALED_FROM.date():
            raise ValueError("thresholds calibrated on the sealed 2025 holdout are refused")

    @property
    def sha256(self) -> str:
        raw = json.dumps({
            "direction_change": str(self.direction_change),
            "volatility_atr_fraction": str(self.volatility_atr_fraction),
            "lookback": self.lookback, "atr_period": self.atr_period,
            "dmi_period": self.dmi_period,
            "calibrated_until": None if self.calibrated_until is None
            else self.calibrated_until.isoformat(),
        }, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    @property
    def warmup_bars(self) -> int:
        return max(self.lookback + 1, self.atr_period + 1, 2 * self.dmi_period + 1)


@dataclass(frozen=True, slots=True)
class RegimeLabel:
    as_of: datetime          # close of the labelled bar
    available_at: datetime   # first instant a decision may read it
    direction: Direction
    volatility: Volatility
    trending: bool
    change: Decimal
    atr_fraction: Decimal
    thresholds_sha256: str
    method_id: str = "THARP_G1+DMI_G3/v1"


def _median(values: list[Decimal]) -> Decimal:
    ordered = sorted(values)
    mid = len(ordered) // 2
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        if len(ordered) % 2:
            return ordered[mid]
        return +((ordered[mid - 1] + ordered[mid]) / 2)


def _raw_series(bars: tuple[Candle, ...], lookback: int, atr_period: int):
    atr = wilder_atr_series(bars, atr_period)
    out = []
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for i, bar in enumerate(bars):
            if i < lookback or atr[i] is None:
                out.append(None)
                continue
            change = +(bar.close / bars[i - lookback].close - 1)
            out.append((change, +(atr[i] / bar.close)))
    return out


def calibrate_tharp_thresholds(
    bars: tuple[Candle, ...], *, lookback: int = 91, atr_period: int = 20,
    dmi_period: int = 14,
) -> RegimeThresholds:
    """Median |change| and median ATR% of the sample; refuses sealed data."""
    if not bars:
        raise ValueError("calibration needs bars")
    if any(b.close_time > SEALED_FROM for b in bars):
        raise ValueError("calibration may not read bars closing after 2024-12-31 (sealed)")
    admitted = _admit(bars, max(lookback, atr_period) + 2, as_of=bars[-1].close_time)
    raw = [x for x in _raw_series(admitted, lookback, atr_period) if x is not None]
    if len(raw) < 30:
        raise ValueError("calibration sample too short (< 30 labelled bars)")
    return RegimeThresholds(
        _median([abs(c) for c, _ in raw]), _median([a for _, a in raw]),
        lookback, atr_period, dmi_period,
        (admitted[-1].close_time - timedelta(microseconds=1)).date(),
    )


def build_regime_series(
    bars: tuple[Candle, ...], thresholds: RegimeThresholds,
    *, latency: timedelta = timedelta(0),
) -> tuple[RegimeLabel, ...]:
    """One label per bar after warmup; `available_at = close + latency`."""
    if not isinstance(thresholds, RegimeThresholds):
        raise ValueError("thresholds must be RegimeThresholds")
    if not isinstance(latency, timedelta) or latency < timedelta(0):
        raise ValueError("latency must be a non-negative timedelta")
    if not bars:
        return ()
    admitted = _admit(bars, 1, as_of=bars[-1].close_time)
    raw = _raw_series(admitted, thresholds.lookback, thresholds.atr_period)
    dmi = dmi_series(admitted, thresholds.dmi_period)
    digest = thresholds.sha256
    out: list[RegimeLabel] = []
    for bar, values, d in zip(admitted, raw, dmi):
        if values is None or d is None:
            continue
        change, atr_fraction = values
        if change > thresholds.direction_change:
            direction = Direction.UP
        elif change < -thresholds.direction_change:
            direction = Direction.DOWN
        else:
            direction = Direction.SIDEWAYS
        volatility = (Volatility.VOLATILE if atr_fraction > thresholds.volatility_atr_fraction
                      else Volatility.CALM)
        out.append(RegimeLabel(bar.close_time, bar.close_time + latency, direction,
                               volatility, not dmi_no_trend(d), change, atr_fraction, digest))
    return tuple(out)


@dataclass(frozen=True, slots=True)
class RegimeSeries:
    """Point-in-time lookup; hashable so a strategy holding it stays a plugin."""

    labels: tuple[RegimeLabel, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.labels, tuple) or not all(
                isinstance(x, RegimeLabel) for x in self.labels):
            raise ValueError("labels must be a tuple of RegimeLabel")
        times = [x.available_at for x in self.labels]
        if times != sorted(times):
            raise ValueError("labels must be ordered by available_at")

    def at(self, decided_at: datetime) -> RegimeLabel | None:
        """Latest label with available_at <= decided_at, or None."""
        when = _utc(decided_at, "decided_at")
        index = bisect.bisect_right(self.labels, when, key=lambda x: x.available_at)
        return self.labels[index - 1] if index else None
