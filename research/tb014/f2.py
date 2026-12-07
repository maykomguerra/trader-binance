"""TB-014-F2: brake on BTC Spot exposure when the perpetual funding is high.

Implements the rules pre-registered in
docs/research/TB-014-F2-FUNDING-BRAKE-PREREGISTRATION.md (D-050), sections 3-6.
Dates are UTC days; "day t" is the daily candle that closes at 00:00 of t+1,
and T(t) = 00:00 of t+1 is the decision instant.

- Signal f7(t): sum of the funding rates with fundingTime in [T(t) - 7 d, T(t)),
  x 365/7; undefined (NaN) when the window has no record. Computed by the C1
  function ``research.tb_res003.carry.funding_signal`` (reused, not copied).
- Threshold p90(t): 90th percentile (numpy linear interpolation) of the defined
  f7 values of the days BEFORE t, at most the last 365 of them (operational
  detail: the last 365 defined values); needs at least 90 values, otherwise
  undefined.
- Brake(t): off while p90(t) is undefined (operational detail of the
  pre-registration); otherwise on if f7(t) >= p90(t), off if f7(t) < p90(t),
  and the previous state is kept when f7(t) is undefined.
- Targets: main = 100% BTC with the brake off, 0% with it on; control = D4
  sma50 BTC target x (brake off). Execution, filters and costs are the TB-011-C
  daily simulator of H1 (``research.tb012.h1.simulate``): decision at the close
  of t, market order at the OPEN of t+1, only when the target changes (rule
  "h1" for 0/1 targets, rule "d4" for the control), floored to the step,
  refused below 5 USDT, never rounded up.

Offline research only; 2025+ never reaches this module (readers refuse it).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from types import SimpleNamespace

import numpy as np

from research.tb012.h1 import DailyPanel, SimConfig, simulate, sharpe
from research.tb_res003.carry import SEALED_MS, funding_signal

SIGNAL_DAYS = 7
PERCENTILE = 90.0
HISTORY_MAX = 365
HISTORY_MIN = 90
MIN_EPISODES = 8
HALVES = ((date(2020, 1, 1), date(2022, 12, 31)), (date(2023, 1, 1), date(2024, 12, 31)))


def decision_ms(days: tuple[date, ...]) -> np.ndarray:
    """T(t) in epoch ms: 00:00 UTC of the day after each panel day."""
    out = [int(datetime.combine(d, time(), tzinfo=timezone.utc).timestamp() * 1000) + 86_400_000
           for d in days]
    return np.asarray(out, dtype=np.int64)


def f7_signal(days: tuple[date, ...], funding_ms: np.ndarray, funding_rate: np.ndarray
              ) -> np.ndarray:
    """(D,) f7 per panel day, via the C1 ``funding_signal`` (same formula)."""
    fm = np.asarray(funding_ms, dtype=np.int64)
    if fm.size and fm.max() >= SEALED_MS:
        raise ValueError("BLOCKED: funding from 2025+ reached TB-014 (judge sealed, D-036)")
    if fm.size and np.any(np.diff(fm) <= 0):
        raise ValueError("funding times must be strictly increasing")
    grid = decision_ms(days)
    market = SimpleNamespace(grid_ms=grid, funding_ms=(fm,),
                             funding_rate=(np.asarray(funding_rate, dtype=float),),
                             symbols=("BTCUSDT",))
    return funding_signal(market, np.arange(grid.size), SIGNAL_DAYS)[:, 0]


def rolling_threshold(f7: np.ndarray, q: float = PERCENTILE, history: int = HISTORY_MAX,
                      minimum: int = HISTORY_MIN) -> np.ndarray:
    """(D,) p90(t) from the defined f7 of days < t (last `history`, >= `minimum`)."""
    out = np.full(f7.shape, np.nan)
    past: list[float] = []
    for t in range(f7.size):
        if len(past) >= minimum:
            out[t] = float(np.percentile(past[-history:], q))
        if not np.isnan(f7[t]):
            past.append(float(f7[t]))
    return out


def brake_states(f7: np.ndarray, p90: np.ndarray) -> np.ndarray:
    """(D,) bool: brake on at the close of each day."""
    out = np.zeros(f7.shape, dtype=bool)
    cur = False
    for t in range(f7.size):
        if np.isnan(p90[t]):
            cur = False
        elif not np.isnan(f7[t]):
            cur = bool(f7[t] >= p90[t])
        out[t] = cur
    return out


def episodes(states: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) index pairs of maximal runs of True."""
    out = []
    start = None
    for i, s in enumerate(states):
        if s and start is None:
            start = i
        elif not s and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(states) - 1))
    return out


def main_targets(panel: DailyPanel, brake: np.ndarray) -> np.ndarray:
    """(D, S) targets: 100% BTC with the brake off, 0% with it on."""
    w = np.zeros(panel.close.shape)
    w[:, panel.col("BTCUSDT")] = np.where(brake, 0.0, 1.0)
    return w


def braked(targets: np.ndarray, brake: np.ndarray) -> np.ndarray:
    """Control: any target matrix x (1 if brake off, 0 if on)."""
    return targets * np.where(brake, 0.0, 1.0)[:, None]


def window_states(brake: np.ndarray, first: int, last: int) -> np.ndarray:
    """Brake states that drive the trading days first..last (decided one day before)."""
    return brake[first - 1:last]


def shifted_null(panel: DailyPanel, brake: np.ndarray, first: int, last: int,
                 cfg: SimConfig, draws: int, seed: int, steps=None) -> tuple[float, np.ndarray]:
    """Gate 5: (Sharpe of the main, null Sharpes). Each draw moves the window's
    brake-state series by ONE circular shift k in [30, n - 30) (same number and
    duration of episodes, up to the wrap point) and re-runs the main with the
    same cost (base, pre-registration)."""
    actual = sharpe(simulate(panel, main_targets(panel, brake), first, last, cfg, steps).returns)
    seg = window_states(brake, first, last)
    n = seg.size
    rng = np.random.default_rng(seed)
    out = np.zeros(draws)
    for i in range(draws):
        k = int(rng.integers(30, n - 30))
        b2 = brake.copy()
        b2[first - 1:last] = np.roll(seg, k)
        out[i] = sharpe(simulate(panel, main_targets(panel, b2), first, last, cfg,
                                 steps).returns)
    return actual, out


def half_sharpes(days: tuple[date, ...], r: np.ndarray) -> dict[str, float]:
    out = {}
    d = np.array([x.toordinal() for x in days])
    for lo, hi in HALVES:
        m = (d >= lo.toordinal()) & (d <= hi.toordinal())
        out[f"{lo.year}-{hi.year}"] = sharpe(r[m])
    return out


def episode_table(panel: DailyPanel, brake: np.ndarray, first: int, last: int) -> list[dict]:
    """Report: each episode as the trading days held out of BTC, with the BTC
    close-to-close return over those days (what the brake avoided or lost)."""
    c = panel.close[:, panel.col("BTCUSDT")]
    out = []
    for s, e in episodes(window_states(brake, first, last)):
        a, b = first + s, first + e          # trading rows flat because of the brake
        out.append({"first_day_out": panel.days[a].isoformat(),
                    "last_day_out": panel.days[b].isoformat(), "days": b - a + 1,
                    "btc_return": float(c[b] / c[a - 1] - 1)})
    return out


@dataclass(frozen=True)
class GateInputs:
    main_base: dict          # h1.summary of the main, base cost
    main_severe: dict
    btc_base: dict           # h1.summary of BTC buy-and-hold, base cost
    dsr: float
    rc_p: float              # White's Reality Check p-value
    rc_best: int             # index of the best variant (0 = main, 1 = control)
    null_p: float            # gate 5
    n_episodes: int
    halves_main: dict
    halves_btc: dict
    refused_200: int         # gate 7, main on 200 USDT


def evaluate_gates(g: GateInputs) -> dict[str, bool]:
    return {
        "1_severe_return_and_sharpe_positive":
            g.main_severe["total_return"] > 0 and g.main_severe["sharpe"] > 0,
        "2_sharpe_gt_btc_and_dd_le_80pct_btc":
            g.main_base["sharpe"] > g.btc_base["sharpe"]
            and g.main_base["max_drawdown"] <= 0.8 * g.btc_base["max_drawdown"],
        "3_dsr_095": g.dsr >= 0.95,
        "4_reality_check_p_lt_005_and_main_best": g.rc_p < 0.05 and g.rc_best == 0,
        "5_shifted_episodes_null_p_le_005": g.null_p <= 0.05,
        "6_ge_8_episodes_and_beats_btc_both_halves":
            g.n_episodes >= MIN_EPISODES
            and all(g.halves_main[k] > g.halves_btc[k] for k in g.halves_btc),
        "7_zero_min_refusals_at_200_usdt": g.refused_200 == 0,
    }
