"""TB-009-E: P5 pre-registered checks of layers C1 (regime) and C2 (setups).

Pure offline functions over candles already loaded from checksum-verified
public archives (`kline_archive`). Implements gates 1-3 of the approved
pre-registration TB-009-D (D-023):

1. Each setup ALONE (event study, BTC + ETH pooled) beats a random-entry
   null: mean R > 0, percentile >= 0.90, >= 100 events (else INCONCLUSIVE).
2. Fibonacci levels beat the placebo levels (0.45/0.55) in mean R, per
   timeframe; otherwise Fibonacci may only be used to size targets.
3. The daily regime separates behaviour: mean forward 20-day return in UP
   above that in DOWN in >= 2 of 3 sub-periods (2020-21, 2022, 2023-24)
   and median regime duration >= 5 bars.

Operational details fixed here BEFORE reading any data (addendum to
TB-009-D section 6): signals only from 2020-01-01 (older bars are read-only
warmup), maximum holding of 10 calendar days in every timeframe, lookback
300 bars, costs 10 + 5 bps per side, null of 1,000 draws with seed
20261206, regime thresholds = medians of 2018-2019, forward horizon of 20
daily bars for gate 3. Bars closing after 2024-12-31 are refused (sealed).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from statistics import median

from .confluence import BreakoutSetup, FIB_PLACEBO_RATIOS, FibPullbackSetup, Setup
from .event_study import EventStudyResult, EventVerdict, study_setup_events_runs
from .kline_archive import contiguous_runs
from .market import Candle
from .offline_backtest import CostAssumptions
from .regime import (
    Direction, RegimeLabel, RegimeThresholds, SEALED_FROM, build_regime_series,
    calibrate_tharp_thresholds,
)

UTC = timezone.utc
TEST_START = datetime(2020, 1, 1, tzinfo=UTC)
CALIBRATION_END = TEST_START
COSTS = CostAssumptions(Decimal("10"), Decimal("5"))
HOLD = timedelta(days=10)
LOOKBACK = 300
DRAWS = 1000
SEED = 20261206
FORWARD_DAYS = 20
SUBPERIODS = (
    ("2020-2021", datetime(2020, 1, 1, tzinfo=UTC), datetime(2022, 1, 1, tzinfo=UTC)),
    ("2022", datetime(2022, 1, 1, tzinfo=UTC), datetime(2023, 1, 1, tzinfo=UTC)),
    ("2023-2024", datetime(2023, 1, 1, tzinfo=UTC), datetime(2025, 1, 1, tzinfo=UTC)),
)


def p5_setups() -> tuple[Setup, ...]:
    """The two pre-registered setups and the mandatory Fibonacci placebo."""
    return (FibPullbackSetup(), BreakoutSetup(),
            FibPullbackSetup(ratios=FIB_PLACEBO_RATIOS, label="fib_placebo"))


def _refuse_sealed(candles: tuple[Candle, ...]) -> None:
    if any(c.close_time > SEALED_FROM for c in candles):
        raise ValueError("bars closing after 2024-12-31 are sealed (D-014/D-023)")


def hold_bars(timeframe: timedelta) -> int:
    return max(1, HOLD // timeframe)


@dataclass(frozen=True, slots=True)
class SetupCheck:
    setup_id: str
    interval: str
    result: EventStudyResult
    exits: dict[str, int]


def event_check(
    histories: tuple[tuple[Candle, ...], ...], setup: Setup, interval: str, *,
    draws: int = DRAWS, min_events: int = 100,
) -> SetupCheck:
    """Gate 1 for one setup and timeframe, symbols pooled (one history each)."""
    runs: list[tuple[Candle, ...]] = []
    timeframe = None
    for candles in histories:
        _refuse_sealed(candles)
        runs.extend(contiguous_runs(candles))
        if candles:
            timeframe = candles[0].timeframe
    if timeframe is None:
        raise ValueError("no candles")
    result = study_setup_events_runs(
        tuple(runs), setup, costs=COSTS, max_hold_bars=hold_bars(timeframe),
        lookback_bars=LOOKBACK, draws=draws, seed=SEED, min_events=min_events,
        min_signal_at=TEST_START,
    )
    exits: dict[str, int] = {}
    for e in result.events:
        exits[e.exit_reason.value] = exits.get(e.exit_reason.value, 0) + 1
    return SetupCheck(setup.setup_id, interval, result, exits)


def fibonacci_beats_placebo(fib: SetupCheck, placebo: SetupCheck) -> bool:
    """Gate 2: strictly higher mean R than the placebo levels."""
    if fib.result.mean_r is None or placebo.result.mean_r is None:
        return False
    return fib.result.mean_r > placebo.result.mean_r


@dataclass(frozen=True, slots=True)
class RegimeCheck:
    thresholds: RegimeThresholds
    labels: tuple[RegimeLabel, ...]
    by_period: tuple[tuple[str, float | None, float | None, int, int], ...]
    median_duration: float | None
    passed: bool


def regime_check(daily: tuple[Candle, ...]) -> RegimeCheck:
    """Gate 3 on one symbol's daily history (calibrate 2018-19, test 2020-24)."""
    _refuse_sealed(daily)
    calib = tuple(c for c in daily if c.close_time <= CALIBRATION_END)
    runs = contiguous_runs(calib)
    longest = max(runs, key=len)
    thresholds = calibrate_tharp_thresholds(longest)
    labels: list[RegimeLabel] = []
    closes: dict[datetime, float] = {}
    for run in contiguous_runs(daily):
        if len(run) > thresholds.warmup_bars:
            labels.extend(build_regime_series(run, thresholds))
        for c in run:
            closes[c.close_time] = float(c.close)
    test = [x for x in labels if x.as_of > TEST_START]
    rows = []
    wins = 0
    for name, lo, hi in SUBPERIODS:
        up, down = [], []
        for x in test:
            if not lo < x.as_of <= hi:
                continue
            fwd = closes.get(x.as_of + timedelta(days=FORWARD_DAYS))
            if fwd is None:
                continue
            ret = fwd / closes[x.as_of] - 1
            if x.direction is Direction.UP:
                up.append(ret)
            elif x.direction is Direction.DOWN:
                down.append(ret)
        mu = sum(up) / len(up) if up else None
        md = sum(down) / len(down) if down else None
        if mu is not None and (md is None or mu > md):
            wins += 1
        rows.append((name, mu, md, len(up), len(down)))
    durations: list[int] = []
    previous = None
    for x in test:
        if previous is not None and x.direction is previous.direction \
                and x.as_of - previous.as_of == timedelta(days=1):
            durations[-1] += 1
        else:
            durations.append(1)
        previous = x
    med = float(median(durations)) if durations else None
    passed = wins >= 2 and med is not None and med >= 5
    return RegimeCheck(thresholds, tuple(labels), tuple(rows), med, passed)


def verdict_text(check: SetupCheck) -> str:
    r = check.result
    return (f"{check.setup_id}@{check.interval}: events={len(r.events)} "
            f"mean_r={'-' if r.mean_r is None else f'{r.mean_r:.3f}'} "
            f"null={'-' if r.null_mean_r is None else f'{r.null_mean_r:.3f}'} "
            f"pct={'-' if r.percentile is None else f'{r.percentile:.3f}'} "
            f"{r.verdict.value}")


__all__ = [
    "EventVerdict", "SetupCheck", "RegimeCheck", "event_check", "fibonacci_beats_placebo",
    "regime_check", "p5_setups", "hold_bars", "verdict_text",
]
