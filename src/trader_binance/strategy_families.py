"""TB-006-B: P1 literature strategy families as StrategySpec plugins.

All rules are long/flat Spot, decided at a bar close from admitted candles
only. Parameters are pre-registered in `strategy_library.REGISTRY`; nothing
here claims these rules are profitable.

Sources (see proposal TB-006 / D-014):
- TimeSeriesMomentum: Moskowitz, Ooi & Pedersen (2012); Liu & Tsyvinski (2021).
- DonchianBreakout: Faith, Way of the Turtle (2007); Covel, Trend Following.
- LongTrendFilter: Brock, Lakonishok & LeBaron (1992); Faber (2007).
- VolatilityTarget overlay: Moreira & Muir (2017); Harvey et al. (2018).
- RsiReversion: Connors & Alvarez, Short Term Trading Strategies That Work (2009).
- BollingerReversion: Bollinger (2001); Chan, Algorithmic Trading (2013).
P1 families were ARCHIVED on 2026-12-05 (D-015) after TB-006-C.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal, localcontext

from .indicators import (
    close_return, close_stdev, ema_close, highest_high, lowest_low, return_stdev,
    rsi_wilder, sma_close,
)
from .market import Candle, _decimal
from .strategy_plugin import StrategySpec, check_spec

_ONE = Decimal(1)
_ZERO = Decimal(0)
_PRECISION = 34
_SECONDS_PER_YEAR = Decimal(31_557_600)  # 365.25 days: crypto trades 24/7


def _period(value: int, name: str, minimum: int = 1) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be integer >= {minimum}")


def _binary(previous: Decimal | None) -> Decimal | None:
    if previous is None:
        return None
    return _ONE if previous > 0 else _ZERO


@dataclass(frozen=True, slots=True)
class TimeSeriesMomentum:
    """Long while the trailing `lookback`-bar return is positive, else cash."""

    lookback: int
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _period(self.lookback, "lookback")
        _decimal(self.base_quantity, "base_quantity", positive=True)

    family = property(lambda self: "tsmom")
    variant_id = property(lambda self: f"tsmom{self.lookback}")
    params = property(lambda self: (("lookback", str(self.lookback)),))
    warmup_bars = property(lambda self: self.lookback + 1)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        value = close_return(admitted, self.lookback, as_of=admitted[-1].close_time).value
        return _ONE if value > 0 else _ZERO


@dataclass(frozen=True, slots=True)
class DonchianBreakout:
    """Enter when the close breaks the prior `entry`-bar high; exit when it
    breaks the prior `exit`-bar low. Channels exclude the decision bar."""

    entry: int
    exit: int
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _period(self.entry, "entry", 2)
        _period(self.exit, "exit", 2)
        if self.exit >= self.entry:
            raise ValueError("exit channel must be shorter than entry channel")
        _decimal(self.base_quantity, "base_quantity", positive=True)

    family = property(lambda self: "donchian")
    variant_id = property(lambda self: f"donchian{self.entry}_{self.exit}")
    params = property(lambda self: (("entry", str(self.entry)), ("exit", str(self.exit))))
    warmup_bars = property(lambda self: self.entry + 1)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        prior = admitted[:-1]
        as_of = prior[-1].close_time
        close = admitted[-1].close
        if previous is not None and previous > 0:
            return _ZERO if close < lowest_low(prior, self.exit, as_of=as_of).value else _ONE
        return _ONE if close > highest_high(prior, self.entry, as_of=as_of).value else _ZERO


@dataclass(frozen=True, slots=True)
class LongTrendFilter:
    """Long while the close is above its `period`-bar SMA, else cash.

    A NEW hypothesis distinct from the archived short EMA/SMA crossover:
    one long average on daily bars (D-014)."""

    period: int
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _period(self.period, "period", 2)
        _decimal(self.base_quantity, "base_quantity", positive=True)

    family = property(lambda self: "trend_filter")
    variant_id = property(lambda self: f"sma{self.period}_filter")
    params = property(lambda self: (("period", str(self.period)),))
    warmup_bars = property(lambda self: self.period)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        sma = sma_close(admitted, self.period, as_of=admitted[-1].close_time).value
        return _ONE if admitted[-1].close > sma else _ZERO


@dataclass(frozen=True, slots=True)
class VolatilityTarget:
    """Scale a binary inner rule by target_vol / realized_vol, capped at 1.

    Realized vol = sample stdev of the last `lookback` close returns,
    annualized with the candle timeframe over a 365.25-day year.
    """

    inner: StrategySpec
    annual_target: Decimal
    lookback: int

    def __post_init__(self) -> None:
        check_spec(self.inner)
        if isinstance(self.inner, VolatilityTarget):
            raise ValueError("nested volatility targeting is not allowed")
        _decimal(self.annual_target, "annual_target", positive=True)
        if self.annual_target > Decimal(5):
            raise ValueError("annual_target looks like a percent; use a fraction (e.g. 0.4)")
        _period(self.lookback, "lookback", 2)

    family = property(lambda self: "vol_target")
    variant_id = property(lambda self: (
        f"{self.inner.variant_id}_vt{self.annual_target.normalize()}_{self.lookback}"
    ))
    params = property(lambda self: (
        ("inner_family", self.inner.family), *self.inner.params,
        ("annual_target", str(self.annual_target)), ("lookback", str(self.lookback)),
    ))
    warmup_bars = property(lambda self: max(self.inner.warmup_bars, self.lookback + 1))
    base_quantity = property(lambda self: self.inner.base_quantity)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal | None:
        raw = self.inner.target_exposure(admitted, _binary(previous))
        if raw is None or raw == 0:
            return raw
        stdev = return_stdev(admitted, self.lookback, as_of=admitted[-1].close_time).value
        if stdev == 0:
            return raw
        timeframe: timedelta = admitted[-1].timeframe
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            bars_per_year = _SECONDS_PER_YEAR / Decimal(int(timeframe.total_seconds()))
            annual = stdev * bars_per_year.sqrt()
            scale = min(_ONE, self.annual_target / annual)
            return +(raw * scale).quantize(Decimal("0.0001"))


# --- TB-006-D: P2a mean-reversion families (D-016) --------------------------


def _above_trend(admitted: tuple[Candle, ...], trend_period: int | None) -> bool:
    if trend_period is None:
        return True
    sma = sma_close(admitted, trend_period, as_of=admitted[-1].close_time).value
    return admitted[-1].close > sma


@dataclass(frozen=True, slots=True)
class RsiReversion:
    """Connors RSI(2): buy a short pullback, sell the bounce.

    Enter when RSI(rsi_period) < `entry` (and close > SMA(trend_period) if
    set); exit when RSI > `exit`. No stop: the rule as published.
    """

    entry: int
    exit: int
    rsi_period: int
    trend_period: int | None
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _period(self.rsi_period, "rsi_period", 2)
        for name in ("entry", "exit"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not 0 < value < 100:
                raise ValueError(f"{name} must be integer in (0, 100)")
        if self.entry >= self.exit:
            raise ValueError("entry level must be below exit level")
        if self.trend_period is not None:
            _period(self.trend_period, "trend_period", 2)
        _decimal(self.base_quantity, "base_quantity", positive=True)

    family = property(lambda self: "rsi_reversion")
    variant_id = property(lambda self: (
        f"rsi{self.rsi_period}_{self.entry}"
        + (f"_sma{self.trend_period}" if self.trend_period else "")
    ))
    params = property(lambda self: (
        ("rsi_period", str(self.rsi_period)), ("entry", str(self.entry)),
        ("exit", str(self.exit)), ("trend_period", str(self.trend_period)),
    ))
    warmup_bars = property(lambda self: max(self.rsi_period + 1, self.trend_period or 0))

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        rsi = rsi_wilder(admitted, self.rsi_period, as_of=admitted[-1].close_time).value
        if previous is not None and previous > 0:
            return _ZERO if rsi > self.exit else _ONE
        if rsi < self.entry and _above_trend(admitted, self.trend_period):
            return _ONE
        return _ZERO


@dataclass(frozen=True, slots=True)
class BollingerReversion:
    """Buy a close below the lower band (SMA - k * stdev), exit at the SMA."""

    period: int
    width: Decimal
    trend_period: int | None
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _period(self.period, "period", 2)
        _decimal(self.width, "width", positive=True)
        if self.trend_period is not None:
            _period(self.trend_period, "trend_period", 2)
        _decimal(self.base_quantity, "base_quantity", positive=True)

    family = property(lambda self: "bollinger_reversion")
    variant_id = property(lambda self: (
        f"boll{self.period}_{self.width.normalize()}"
        + (f"_sma{self.trend_period}" if self.trend_period else "")
    ))
    params = property(lambda self: (
        ("period", str(self.period)), ("width", str(self.width)),
        ("trend_period", str(self.trend_period)),
    ))
    warmup_bars = property(lambda self: max(self.period, self.trend_period or 0))

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        as_of = admitted[-1].close_time
        close = admitted[-1].close
        mid = sma_close(admitted, self.period, as_of=as_of).value
        if previous is not None and previous > 0:
            return _ZERO if close >= mid else _ONE
        sd = close_stdev(admitted, self.period, as_of=as_of).value
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            lower = mid - self.width * sd
        if close < lower and _above_trend(admitted, self.trend_period):
            return _ONE
        return _ZERO


# --- TB-006-E: book strategies, pre-registered in
# docs/research/TB-006-E-BOOK-STRATEGIES-PREREGISTRATION.md --------------------


def _band(bars: tuple[Candle, ...], period: int, width: Decimal) -> tuple[Decimal, Decimal, Decimal]:
    """(lower, mid, upper) Bollinger band including the last bar."""
    as_of = bars[-1].close_time
    mid = sma_close(bars, period, as_of=as_of).value
    sd = close_stdev(bars, period, as_of=as_of).value
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        return +(mid - width * sd), mid, +(mid + width * sd)


def _ema(bars: tuple[Candle, ...], period: int) -> Decimal:
    return ema_close(bars, period, as_of=bars[-1].close_time).value


def _rsi(bars: tuple[Candle, ...], period: int) -> Decimal:
    return rsi_wilder(bars, period, as_of=bars[-1].close_time).value


@dataclass(frozen=True, slots=True)
class _BookRule:
    base_quantity: Decimal

    def __post_init__(self) -> None:
        _decimal(self.base_quantity, "base_quantity", positive=True)

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        return (("preregistration", "TB-006-E"),)


@dataclass(frozen=True, slots=True)
class CarterBb50Rsi3(_BookRule):
    """F-04 Carter #8 (daily): re-entry into BB(50,2) with RSI(3) back above 20."""

    family = property(lambda self: "book_reversion")
    variant_id = property(lambda self: "carter_bb50_rsi3")
    warmup_bars = property(lambda self: 51)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        close = admitted[-1].close
        lower2, mid, _ = _band(admitted, 50, Decimal(2))
        if previous is not None and previous > 0:
            lower3, _, _ = _band(admitted, 50, Decimal(3))
            return _ZERO if close >= mid or close < lower3 else _ONE
        prior = admitted[:-1]
        prior_lower, _, _ = _band(prior, 50, Decimal(2))
        was_outside = prior[-1].close < prior_lower and _rsi(prior, 3) < 20
        back_inside = close > lower2 and _rsi(admitted, 3) > 20
        return _ONE if was_outside and back_inside else _ZERO


@dataclass(frozen=True, slots=True)
class SinghTrendBouncer(_BookRule):
    """F-03 Singh Strategy 8 (daily): touch upper BB(12,2), then touch SMA12."""

    family = property(lambda self: "book_reversion")
    variant_id = property(lambda self: "singh_bb12_bouncer")
    warmup_bars = property(lambda self: 12 + 10)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        bar = admitted[-1]
        _, mid, upper2 = _band(admitted, 12, Decimal(2))
        if previous is not None and previous > 0:
            lower4, _, _ = _band(admitted, 12, Decimal(4))
            return _ZERO if bar.close >= upper2 or bar.close < lower4 else _ONE
        def touched_upper(k: int) -> bool:
            _, m, up = _band(admitted[:k + 1], 12, Decimal(2))
            # A zero-width band (flat prices) is not a "touch of strength".
            return up > m and admitted[k].close >= up

        strong = any(touched_upper(k) for k in range(len(admitted) - 11, len(admitted) - 1))
        touch = bar.low <= mid <= bar.high
        return _ONE if strong and touch else _ZERO


@dataclass(frozen=True, slots=True)
class CarterBb20Slope(_BookRule):
    """F-05 Carter #4 (daily): rising SMA20, pullback from above touches it."""

    family = property(lambda self: "book_reversion")
    variant_id = property(lambda self: "carter_bb20_slope")
    warmup_bars = property(lambda self: 20 + 5)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        bar = admitted[-1]
        lower, mid, upper = _band(admitted, 20, Decimal(2))
        if previous is not None and previous > 0:
            return _ZERO if bar.close >= upper or bar.close < lower else _ONE
        prior = admitted[:-1]
        as_of5 = admitted[-6].close_time
        rising = mid > sma_close(admitted[:-5], 20, as_of=as_of5).value
        from_above = prior[-1].close > sma_close(prior, 20, as_of=prior[-1].close_time).value
        return _ONE if rising and from_above and bar.low <= mid else _ZERO


@dataclass(frozen=True, slots=True)
class ElderRay(_BookRule):
    """F-02 Elder-ray: rising EMA13, Bear Power negative then rising."""

    family = property(lambda self: "book_reversion")
    variant_id = property(lambda self: "elder_ray")
    warmup_bars = property(lambda self: 13 + 2)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        prior = admitted[:-1]
        ema_now, ema_prev = _ema(admitted, 13), _ema(prior, 13)
        rising = ema_now > ema_prev
        if previous is not None and previous > 0:
            return _ONE if rising else _ZERO
        bear_now = admitted[-1].low - ema_now
        bear_prev = prior[-1].low - ema_prev
        return _ONE if rising and bear_prev < 0 and bear_now > bear_prev else _ZERO


@dataclass(frozen=True, slots=True)
class ElderTripleScreenDaily(_BookRule):
    """F-01 Triple Screen on daily bars; weekly screen ~ EMA(65) (Elder's 5x)."""

    family = property(lambda self: "book_reversion")
    variant_id = property(lambda self: "elder_triple_screen_d")
    warmup_bars = property(lambda self: 66)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        prior = admitted[:-1]
        trend_up = _ema(admitted, 65) > _ema(prior, 65)
        if previous is not None and previous > 0:
            return _ONE if trend_up else _ZERO
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            force = [
                (b.close - a.close) * b.base_volume for a, b in zip(admitted, admitted[1:])
            ]
            ema2 = sum(force[:2], Decimal(0)) / 2
            alpha = Decimal(2) / Decimal(3)
            for value in force[2:]:
                ema2 = alpha * value + (_ONE - alpha) * ema2
        floor = lowest_low(prior, 20, as_of=prior[-1].close_time).value
        pullback = ema2 < 0 and admitted[-1].low > floor
        return _ONE if trend_up and pullback else _ZERO


@dataclass(frozen=True, slots=True)
class DidiRatioRotation(_BookRule):
    """F-10 Didi indexation on ETHBTC: hold ETH while SMA3 > SMA8 > SMA20."""

    family = property(lambda self: "ratio_rotation")
    variant_id = property(lambda self: "didi_ethbtc_3_8_20")
    warmup_bars = property(lambda self: 20)

    def target_exposure(self, admitted: tuple[Candle, ...], previous: Decimal | None) -> Decimal:
        as_of = admitted[-1].close_time
        s3, s8, s20 = (sma_close(admitted, n, as_of=as_of).value for n in (3, 8, 20))
        return _ONE if s3 > s8 > s20 else _ZERO
