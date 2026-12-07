"""Extra multiple-testing checks for a family of variants (D-046).

Statistics on per-period simple returns, numpy only, outside src/ (D-025).
Reimplemented from the formulas, not copied; reference implementation used to
check conventions: ml4t-diagnostic @ 0e5c383 (MIT, Stefan Jansen),
`evaluation/stats/reality_check.py`, `bootstrap.py` and
`rademacher_adjustment.py`.

- White's Reality Check (White 2000, "A Reality Check for Data Snooping",
  Econometrica 68(5)): H0 = no variant beats the benchmark in mean return.
  Statistic = max over variants of the mean excess return; null = max of the
  recentred means on stationary-bootstrap resamples (Politis & Romano 1994)
  with the same indices for every column, so the correlation between variants
  is kept.
- Rademacher Anti-Serum (Paleologo 2025, "The Elements of Quantitative
  Investing"): simultaneous lower bound on every variant's per-period Sharpe,
      SR_n - 2 R - 3 sqrt(2 ln(2/delta) / T) - sqrt(2 ln(2 N / delta) / T),
  with R the empirical Rademacher complexity of the standardized return
  matrix, estimated by Monte Carlo. Identical variants add no complexity. The
  bound assumes independent periods; daily returns with autocorrelation do not
  satisfy it exactly, so it is reported, not used as a gate (D-046).
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np


def _matrix(returns) -> np.ndarray:
    x = np.asarray(returns, dtype=float)
    if x.ndim == 1:
        x = x[:, None]
    if x.ndim != 2 or x.shape[0] < 3 or x.shape[1] < 1:
        raise ValueError("returns must be a (T >= 3, N >= 1) matrix")
    if not np.all(np.isfinite(x)):
        raise ValueError("returns must be finite")
    return x


def stationary_bootstrap_indices(n: int, mean_block: float,
                                 rng: np.random.Generator) -> np.ndarray:
    """Politis-Romano indices: blocks of geometric length (mean `mean_block`),
    random starts, wrapping around the end of the sample."""
    if n < 1 or not mean_block >= 1:
        raise ValueError("n >= 1 and mean_block >= 1 required")
    p = 1.0 / mean_block
    starts = rng.integers(0, n, size=n)
    new_block = rng.random(n) < p
    new_block[0] = True
    idx = np.empty(n, dtype=np.int64)
    cur = 0
    for t in range(n):
        cur = starts[t] if new_block[t] else (cur + 1) % n
        idx[t] = cur
    return idx


@dataclass(frozen=True)
class RealityCheckResult:
    statistic: float            # max mean excess return per period
    best_index: int
    p_value: float              # (count(null >= stat) + 1) / (draws + 1)
    null_p95: float
    draws: int
    mean_block: float
    periods: int
    variants: int


def whites_reality_check(returns, benchmark, draws: int = 2000,
                         mean_block: float | None = None,
                         seed: int = 0) -> RealityCheckResult:
    """`returns` (T, N) per-period simple returns of the N variants;
    `benchmark` a scalar per-period return or a (T,) series."""
    x = _matrix(returns)
    T, N = x.shape
    b = np.broadcast_to(np.asarray(benchmark, dtype=float), (T,))
    if not np.all(np.isfinite(b)):
        raise ValueError("benchmark must be finite")
    if draws < 1:
        raise ValueError("draws must be >= 1")
    block = float(mean_block) if mean_block is not None else float(max(1, int(T ** (1 / 3))))
    d = x - b[:, None]
    mean = d.mean(axis=0)
    stat = float(mean.max())
    rng = np.random.default_rng(seed)
    null = np.empty(draws)
    for i in range(draws):
        idx = stationary_bootstrap_indices(T, block, rng)
        null[i] = float((d[idx].mean(axis=0) - mean).max())
    p = float((np.sum(null >= stat) + 1) / (draws + 1))
    return RealityCheckResult(stat, int(np.argmax(mean)), p, float(np.quantile(null, 0.95)),
                              draws, block, T, N)


def rademacher_complexity(returns, draws: int = 10_000, seed: int = 0,
                          chunk: int = 500) -> float:
    """Monte Carlo E_sigma[max_n (1/T) sum_t sigma_t z_tn] on the matrix
    standardized column by column (z = x / std, ddof=1), i.e. in per-period
    Sharpe units. Constant columns contribute zero."""
    x = _matrix(returns)
    T, _ = x.shape
    sd = x.std(axis=0, ddof=1)
    z = np.divide(x, sd, out=np.zeros_like(x), where=sd > 0)
    rng = np.random.default_rng(seed)
    total, done = 0.0, 0
    while done < draws:
        k = min(chunk, draws - done)
        sigma = rng.choice(np.array([-1.0, 1.0]), size=(k, T))
        total += float((sigma @ z / T).max(axis=1).sum())
        done += k
    return total / draws


@dataclass(frozen=True)
class RasResult:
    sharpe: tuple[float, ...]           # per period
    lower_bound: tuple[float, ...]      # per period
    complexity: float
    snooping_penalty: float             # 2 R
    estimation_penalty: float           # 3 sqrt(2 ln(2/delta) / T)
    union_penalty: float                # sqrt(2 ln(2 N / delta) / T)
    massart_bound: float                # sqrt(2 ln N / T), deterministic ceiling of R
    delta: float
    periods: int
    variants: int

    def annualized(self, periods_per_year: float) -> dict:
        k = math.sqrt(periods_per_year)
        return {"sharpe": [s * k for s in self.sharpe],
                "lower_bound": [s * k for s in self.lower_bound],
                "snooping_penalty": self.snooping_penalty * k,
                "estimation_penalty": self.estimation_penalty * k,
                "union_penalty": self.union_penalty * k,
                "fixed_penalties": (self.estimation_penalty + self.union_penalty) * k}


def ras_sharpe(returns, delta: float = 0.05, draws: int = 10_000, seed: int = 0) -> RasResult:
    x = _matrix(returns)
    T, N = x.shape
    if not 0 < delta < 1:
        raise ValueError("delta must be in (0, 1)")
    sd = x.std(axis=0, ddof=1)
    sr = np.divide(x.mean(axis=0), sd, out=np.zeros(N), where=sd > 0)
    r = rademacher_complexity(x, draws, seed)
    snoop = 2.0 * r
    est = 3.0 * math.sqrt(2.0 * math.log(2.0 / delta) / T)
    union = math.sqrt(2.0 * math.log(2.0 * N / delta) / T)
    lb = sr - snoop - est - union
    massart = math.sqrt(2.0 * math.log(N) / T) if N > 1 else 0.0
    return RasResult(tuple(float(v) for v in sr), tuple(float(v) for v in lb), r, snoop, est,
                     union, massart, delta, T, N)
