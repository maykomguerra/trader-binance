"""TB-009: event study of a setup against a random-entry null (offline).

TB-ARCH-002 section 4.1, layer C2: before a setup may enter the confluence,
its trigger ALONE must beat chance. For each signal (non-overlapping), enter
at the NEXT open (+ slippage + fee); exit at the first of: invalidation
(stop; a gap below exits at that open), target, or `max_hold_bars` (close).
If stop and target fall in the same bar, the stop is assumed (conservative).
Each outcome is measured in R = net PnL / initial risk, after costs.

Null: the same number of entries at uniformly random bars, each copying the
stop distance (as a fraction of entry) and target multiple of a real event,
same holding limit and costs. Percentile of the real mean R in `draws` null
means (seeded, deterministic). Verdict per the pre-registered gate:
INCONCLUSIVE below `min_events`, PASS if percentile >= 0.90 and mean R > 0.

Floats are used only for summary statistics; prices stay Decimal. Research
only: not an edge claim, no network, no orders.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum

from .confluence import Setup
from .offline_backtest import CostAssumptions

_PRECISION = 34
_ONE = Decimal(1)
_BPS = Decimal(10_000)


class ExitReason(str, Enum):
    STOP = "STOP"
    TARGET = "TARGET"
    TIME = "TIME"
    END_OF_DATA = "END_OF_DATA"


@dataclass(frozen=True, slots=True)
class EventOutcome:
    signal_at: datetime
    entry_index: int
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    exit_index: int
    exit_price: Decimal
    exit_reason: ExitReason
    r_multiple: Decimal


class EventVerdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"


@dataclass(frozen=True, slots=True)
class EventStudyResult:
    setup_id: str
    events: tuple[EventOutcome, ...]
    mean_r: float | None
    win_rate: float | None
    null_mean_r: float | None
    percentile: float | None
    verdict: EventVerdict
    draws: int
    seed: int


def _simulate(bars, entry_i: int, stop_frac: Decimal, target_mult: Decimal,
              max_hold: int, costs: CostAssumptions):
    """Trade opened at bars[entry_i].open; returns (exit_i, exit_px, reason, R)."""
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        slip, fee = costs.slippage_bps / _BPS, costs.taker_fee_bps / _BPS
        entry = bars[entry_i].open * (_ONE + slip)
        stop = entry * (_ONE - stop_frac)
        target = entry + target_mult * (entry - stop)
        exit_i, exit_px, reason = len(bars) - 1, bars[-1].close, ExitReason.END_OF_DATA
        for j in range(entry_i, len(bars)):
            bar = bars[j]
            if j > entry_i and bar.open <= stop:
                exit_i, exit_px, reason = j, bar.open, ExitReason.STOP
                break
            if bar.low <= stop:
                exit_i, exit_px, reason = j, stop, ExitReason.STOP
                break
            if bar.high >= target:
                px = bar.open if (j > entry_i and bar.open >= target) else target
                exit_i, exit_px, reason = j, px, ExitReason.TARGET
                break
            if j - entry_i + 1 >= max_hold:
                exit_i, exit_px, reason = j, bar.close, ExitReason.TIME
                break
        out_px = exit_px * (_ONE - slip)
        pnl = out_px * (_ONE - fee) - entry * (_ONE + fee)
        r = +(pnl / (entry - stop))
    return exit_i, exit_px, reason, entry, stop, target, r


def _null_r(o, h, lo, c, entry_i: int, stop_frac: float, target_mult: float,
            max_hold: int, slip: float, fee: float) -> float:
    """Float mirror of `_simulate` for the null distribution (statistics only)."""
    entry = o[entry_i] * (1 + slip)
    stop = entry * (1 - stop_frac)
    target = entry + target_mult * (entry - stop)
    n = len(o)
    exit_px = c[-1]
    for j in range(entry_i, n):
        if j > entry_i and o[j] <= stop:
            exit_px = o[j]
            break
        if lo[j] <= stop:
            exit_px = stop
            break
        if h[j] >= target:
            exit_px = o[j] if (j > entry_i and o[j] >= target) else target
            break
        if j - entry_i + 1 >= max_hold:
            exit_px = c[j]
            break
    pnl = exit_px * (1 - slip) * (1 - fee) - entry * (1 + fee)
    return pnl / (entry - stop)


def study_setup_events(
    bars: tuple, setup: Setup, *, costs: CostAssumptions, max_hold_bars: int,
    lookback_bars: int = 300, draws: int = 1000, seed: int = 20261206,
    min_events: int = 100,
) -> EventStudyResult:
    """Run the setup causally over `bars` (oldest first, contiguous, closed)."""
    return study_setup_events_runs(
        (tuple(bars),), setup, costs=costs, max_hold_bars=max_hold_bars,
        lookback_bars=lookback_bars, draws=draws, seed=seed, min_events=min_events)


def study_setup_events_runs(
    runs: tuple[tuple, ...], setup: Setup, *, costs: CostAssumptions, max_hold_bars: int,
    lookback_bars: int = 300, draws: int = 1000, seed: int = 20261206,
    min_events: int = 100, min_signal_at: datetime | None = None,
) -> EventStudyResult:
    """Same study over several CONTIGUOUS runs (history split at exchange gaps).

    No signal window and no trade ever spans a gap: each run is studied on its
    own, and null entries are drawn uniformly over all eligible bars of all
    runs. `entry_index`/`exit_index` of an event are positions in its run.
    """
    if not isinstance(setup, Setup):
        raise ValueError("setup must implement Setup")
    if not isinstance(costs, CostAssumptions):
        raise ValueError("costs must be CostAssumptions")
    for name, value, low in (("max_hold_bars", max_hold_bars, 1),
                             ("lookback_bars", lookback_bars, setup.warmup_bars),
                             ("draws", draws, 10), ("min_events", min_events, 1)):
        if isinstance(value, bool) or not isinstance(value, int) or value < low:
            raise ValueError(f"{name} must be integer >= {low}")
    if not isinstance(runs, tuple) or not all(isinstance(r, tuple) for r in runs):
        raise ValueError("runs must be a tuple of candle tuples")
    events: list[EventOutcome] = []
    shapes: list[tuple[Decimal, Decimal]] = []
    for bars in runs:
        i = lookback_bars - 1
        n = len(bars)
        while i < n - 1:
            sig = setup.signal(tuple(bars[max(0, i + 1 - lookback_bars):i + 1]))
            if (sig is None or sig.invalidation_price >= bars[i + 1].open
                    or (min_signal_at is not None and sig.as_of < min_signal_at)):
                i += 1
                continue
            with localcontext() as ctx:
                ctx.prec = _PRECISION
                ref = bars[i + 1].open * (_ONE + costs.slippage_bps / _BPS)
                stop_frac = +(_ONE - sig.invalidation_price / ref)
                target_mult = +((sig.target_price - ref) / (ref - sig.invalidation_price))
            if target_mult <= 0:
                i += 1
                continue
            ex_i, ex_px, reason, entry, stop, target, r = _simulate(
                bars, i + 1, stop_frac, target_mult, max_hold_bars, costs)
            events.append(EventOutcome(sig.as_of, i + 1, entry, stop, target, ex_i, ex_px,
                                       reason, r))
            shapes.append((stop_frac, target_mult))
            i = ex_i + 1  # non-overlapping: next signal only after the exit bar
    if not events:
        return EventStudyResult(setup.setup_id, (), None, None, None, None,
                                EventVerdict.INCONCLUSIVE, draws, seed)
    mean_r = sum(float(e.r_multiple) for e in events) / len(events)
    win = sum(1 for e in events if e.r_multiple > 0) / len(events)
    rng = random.Random(seed)
    arrays = [tuple([float(getattr(b, f)) for b in bars] for f in ("open", "high", "low", "close"))
              for bars in runs]
    eligible = [(k, i) for k, bars in enumerate(runs) for i in range(lookback_bars, len(bars))
                if min_signal_at is None or bars[i - 1].close_time >= min_signal_at]
    if not eligible:
        raise ValueError("no run is longer than lookback_bars")
    fshapes = [(float(a), float(b)) for a, b in shapes]
    slip, fee = float(costs.slippage_bps / _BPS), float(costs.taker_fee_bps / _BPS)
    null_means = []
    for _ in range(draws):
        total = 0.0
        for _k in range(len(events)):
            stop_frac, target_mult = fshapes[rng.randrange(len(fshapes))]
            k, entry_i = eligible[rng.randrange(len(eligible))]
            o, h, lo, c = arrays[k]
            total += _null_r(o, h, lo, c, entry_i, stop_frac, target_mult,
                             max_hold_bars, slip, fee)
        null_means.append(total / len(events))
    percentile = sum(1 for m in null_means if m < mean_r) / draws
    if len(events) < min_events:
        verdict = EventVerdict.INCONCLUSIVE
    elif percentile >= 0.90 and mean_r > 0:
        verdict = EventVerdict.PASS
    else:
        verdict = EventVerdict.FAIL
    return EventStudyResult(setup.setup_id, tuple(events), mean_r, win,
                            sum(null_means) / draws, percentile, verdict, draws, seed)
