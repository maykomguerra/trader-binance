"""TB-006-B: multiple-testing and overfitting statistics (D-014 gates 5 and 6).

Statistics, not money: computed in binary floating point on per-bar simple
returns already produced by the Decimal simulator. Pure stdlib.

- Probabilistic Sharpe Ratio (PSR): Bailey & Lopez de Prado (2012),
  "The Sharpe Ratio Efficient Frontier".
- Deflated Sharpe Ratio (DSR): Bailey & Lopez de Prado (2014), "The Deflated
  Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and
  Non-Normality". The benchmark SR0 is the expected maximum Sharpe of N
  unskilled trials, given the variance of the trials' Sharpe estimates.
- Probability of Backtest Overfitting (PBO) via Combinatorially Symmetric
  Cross-Validation (CSCV): Bailey, Borwein, Lopez de Prado & Zhu (2017).
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
import math
from statistics import NormalDist

_N = NormalDist()
_EULER_GAMMA = 0.5772156649015329


def _clean(returns: tuple[float, ...] | list[float], name: str = "returns") -> tuple[float, ...]:
    values = tuple(float(x) for x in returns)
    if any(not math.isfinite(x) for x in values):
        raise ValueError(f"{name} must be finite")
    return values


@dataclass(frozen=True, slots=True)
class SharpeStats:
    observations: int
    mean: float
    stdev: float
    sharpe: float          # per bar, not annualized
    skewness: float
    kurtosis: float        # non-excess (normal = 3)


def sharpe_stats(returns: tuple[float, ...] | list[float]) -> SharpeStats:
    values = _clean(returns)
    n = len(values)
    if n < 3:
        raise ValueError("need at least 3 returns")
    mean = sum(values) / n
    m2 = sum((x - mean) ** 2 for x in values) / n
    if m2 == 0:
        return SharpeStats(n, mean, 0.0, 0.0, 0.0, 3.0)
    m3 = sum((x - mean) ** 3 for x in values) / n
    m4 = sum((x - mean) ** 4 for x in values) / n
    stdev = math.sqrt(m2 * n / (n - 1))
    return SharpeStats(n, mean, stdev, mean / stdev, m3 / m2 ** 1.5, m4 / m2 ** 2)


def annualized_sharpe(stats: SharpeStats, bars_per_year: float) -> float:
    return stats.sharpe * math.sqrt(bars_per_year)


def probabilistic_sharpe(stats: SharpeStats, benchmark_sharpe: float = 0.0) -> float:
    """P(true per-bar Sharpe > benchmark) given non-normal sample moments."""
    if stats.stdev == 0:
        return 0.0
    sr = stats.sharpe
    denom = 1.0 - stats.skewness * sr + (stats.kurtosis - 1.0) / 4.0 * sr * sr
    if denom <= 0:
        raise ValueError("non-normality correction undefined for these moments")
    z = (sr - benchmark_sharpe) * math.sqrt(stats.observations - 1) / math.sqrt(denom)
    return _N.cdf(z)


def expected_max_sharpe(trial_sharpes: tuple[float, ...] | list[float], trials: int) -> float:
    """SR0: expected max per-bar Sharpe among `trials` unskilled strategies.

    `trials` is the TOTAL number of distinct variants ever tried (ledger N,
    including rejected/archived ones), which may exceed len(trial_sharpes);
    the variance is estimated from the Sharpe values available.
    """
    if isinstance(trials, bool) or not isinstance(trials, int) or trials < 1:
        raise ValueError("trials must be integer >= 1")
    values = _clean(trial_sharpes, "trial_sharpes")
    if trials == 1 or len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    var = sum((x - mean) ** 2 for x in values) / (len(values) - 1)
    a = _N.inv_cdf(1.0 - 1.0 / trials)
    b = _N.inv_cdf(1.0 - 1.0 / (trials * math.e))
    return math.sqrt(var) * ((1.0 - _EULER_GAMMA) * a + _EULER_GAMMA * b)


def deflated_sharpe(
    stats: SharpeStats, trial_sharpes: tuple[float, ...] | list[float], trials: int,
) -> float:
    """DSR = PSR against SR0; D-014 gate 5 requires >= 0.95."""
    return probabilistic_sharpe(stats, expected_max_sharpe(trial_sharpes, trials))


@dataclass(frozen=True, slots=True)
class PboResult:
    pbo: float
    combinations: int
    blocks: int
    logits: tuple[float, ...]


def probability_of_backtest_overfitting(
    matrix: tuple[tuple[float, ...], ...], blocks: int = 16,
) -> PboResult:
    """CSCV over a T x N matrix of per-bar returns (rows=time, cols=variants).

    Rows are split into `blocks` contiguous equal groups (trailing rows that
    do not fill a block are dropped and reported via `blocks`). For every
    half/half split, pick the in-sample best Sharpe; its out-of-sample rank
    gives logit = ln(w / (1 - w)). PBO = share of logits <= 0, i.e. how often
    the in-sample winner is at or below the out-of-sample median. D-014 gate
    6 requires PBO < 0.25.
    """
    if isinstance(blocks, bool) or not isinstance(blocks, int) or blocks < 2 or blocks % 2:
        raise ValueError("blocks must be an even integer >= 2")
    rows = [_clean(r, "matrix row") for r in matrix]
    if not rows or len({len(r) for r in rows}) != 1:
        raise ValueError("matrix must be rectangular and nonempty")
    variants = len(rows[0])
    if variants < 2:
        raise ValueError("PBO needs at least 2 variants")
    size = len(rows) // blocks
    if size < 2:
        raise ValueError("too few rows for the number of blocks")
    # Per block, per variant: count, sum, sum of squares -> fast combination.
    agg = []
    for b in range(blocks):
        chunk = rows[b * size:(b + 1) * size]
        agg.append([
            (sum(r[j] for r in chunk), sum(r[j] * r[j] for r in chunk))
            for j in range(variants)
        ])

    def sharpe(selected: tuple[int, ...], j: int) -> float:
        n = size * len(selected)
        s = sum(agg[b][j][0] for b in selected)
        q = sum(agg[b][j][1] for b in selected)
        var = (q - s * s / n) / (n - 1)
        if var <= 0:
            return 0.0
        return (s / n) / math.sqrt(var)

    logits: list[float] = []
    every = tuple(range(blocks))
    for in_sample in combinations(every, blocks // 2):
        out_sample = tuple(b for b in every if b not in in_sample)
        is_scores = [sharpe(in_sample, j) for j in range(variants)]
        best = max(range(variants), key=lambda j: (is_scores[j], -j))
        oos_scores = [sharpe(out_sample, j) for j in range(variants)]
        below = sum(1 for x in oos_scores if x < oos_scores[best])
        ties = sum(1 for x in oos_scores if x == oos_scores[best]) - 1
        rank = below + 1 + ties / 2.0
        w = rank / (variants + 1)
        logits.append(math.log(w / (1.0 - w)))
    pbo = sum(1 for x in logits if x <= 0) / len(logits)
    return PboResult(pbo, len(logits), blocks, tuple(logits))
