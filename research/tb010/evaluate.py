"""TB-010-B: purged walk-forward evaluator for prediction models (family D1).

- Train on decision times whose holding window ENDS before the test block
  starts (purge = horizon) plus an embargo; refit every ``refit_days``.
- Model predicts each eligible symbol's forward return demeaned across the
  eligible set (cross-sectional), from ranked features.
- Portfolio: long-only, equal weight in the top-K predictions, rebalanced at
  every decision time; stays in cash when fewer than K are eligible or the
  optional market filter is off. Costs on turnover: fee + slippage per side.
- Benchmarks on the same periods and costs: BTC buy-and-hold and the
  equal-weight eligible universe. Random null: K random eligible symbols per
  period, same rebalancing, ``null_draws`` seeds.

Only 2019–2024 data may reach this module (the readers refuse 2025+).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np

from .features import Dataset

HOURS_PER_YEAR = 8760


@dataclass(frozen=True)
class Config:
    top_k: int = 5
    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    ridge_alpha: float = 10.0
    min_train_days: int = 365
    refit_days: int = 90
    embargo_hours: int = 24
    market_filter: bool = False  # invest only when BTC 168 h return > 0
    null_draws: int = 1000
    seed: int = 20261206


@dataclass
class Result:
    times: np.ndarray
    strategy: np.ndarray          # net simple return per period
    btc: np.ndarray
    universe: np.ndarray
    turnover: np.ndarray
    exposure: np.ndarray
    null_sharpes: np.ndarray
    periods_per_year: float
    extra: dict = field(default_factory=dict)


class Ridge:
    def __init__(self, alpha: float):
        self.alpha = alpha
        self.coef: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "Ridge":
        Xb = np.hstack([X, np.ones((X.shape[0], 1))])
        reg = self.alpha * np.eye(Xb.shape[1])
        reg[-1, -1] = 0.0
        self.coef = np.linalg.solve(Xb.T @ Xb + reg, Xb.T @ y)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return np.hstack([X, np.ones((X.shape[0], 1))]) @ self.coef


def _xs_target(ds: Dataset) -> np.ndarray:
    y = np.log1p(np.clip(ds.gross, -0.99, None))
    mean = np.nanmean(np.where(ds.eligible, y, np.nan), axis=1, keepdims=True)
    return y - mean


def walk_forward_predictions(ds: Dataset, grid_ms: np.ndarray, cfg: Config,
                             model_factory=None) -> np.ndarray:
    """Out-of-sample predictions (D, S); NaN before the first test block."""
    model_factory = model_factory or (lambda: Ridge(cfg.ridge_alpha))
    hour_ms = 3_600_000
    t_ms = grid_ms[ds.times]
    y = _xs_target(ds)
    pred = np.full(ds.eligible.shape, np.nan)
    start = t_ms[0] + cfg.min_train_days * 24 * hour_ms
    block = cfg.refit_days * 24 * hour_ms
    purge = (ds.horizon + 1 + cfg.embargo_hours) * hour_ms
    test_start = start
    while test_start <= t_ms[-1]:
        test = (t_ms >= test_start) & (t_ms < test_start + block)
        train = t_ms + purge <= test_start
        mask = ds.eligible[train] & ~np.isnan(y[train])
        if mask.sum() >= 100 and test.any():
            model = model_factory().fit(ds.X[train][mask], y[train][mask])
            Xt = ds.X[test]
            p = model.predict(Xt.reshape(-1, Xt.shape[-1])).reshape(Xt.shape[:2])
            pred[test] = np.where(ds.eligible[test], p, np.nan)
        test_start += block
    return pred


def _portfolio(weights: np.ndarray, gross: np.ndarray, cost: float
               ) -> tuple[np.ndarray, np.ndarray]:
    """Net return and turnover per period for target weights (D, S).

    Between rebalances the weights drift with returns (cash earns 0), so the
    turnover at d is |w_d - drifted w_{d-1}|.
    """
    r = np.nan_to_num(gross)
    period = np.einsum("ds,ds->d", weights, r)
    with np.errstate(invalid="ignore", divide="ignore"):
        drifted = weights * (1 + r) / (1 + period)[:, None]
    drifted = np.nan_to_num(drifted)
    held = np.vstack([np.zeros((1, weights.shape[1])), drifted[:-1]])
    turnover = np.abs(weights - held).sum(axis=1)
    return period - cost * turnover, turnover


def _topk_weights(pred: np.ndarray, eligible: np.ndarray, k: int, invest: np.ndarray
                  ) -> np.ndarray:
    ok = eligible & ~np.isnan(pred)
    score = np.where(ok, pred, -np.inf)
    best = np.argsort(-score, axis=1, kind="stable")[:, :k]
    w = np.zeros(pred.shape)
    rows = np.arange(pred.shape[0])[:, None]
    w[rows, best] = 1.0 / k
    w[~(invest & (ok.sum(axis=1) >= k))] = 0.0
    return w


def sharpe(r: np.ndarray, periods_per_year: float) -> float:
    r = r[~np.isnan(r)]
    if r.size < 3 or r.std(ddof=1) == 0:
        return 0.0
    return float(r.mean() / r.std(ddof=1) * math.sqrt(periods_per_year))


def evaluate(ds: Dataset, grid_ms: np.ndarray, cfg: Config, btc_col: int | None,
             pred: np.ndarray | None = None) -> Result:
    pred = walk_forward_predictions(ds, grid_ms, cfg) if pred is None else pred
    live = ~np.all(np.isnan(pred), axis=1)          # test periods only
    cost = (cfg.fee_bps + cfg.slippage_bps) / 10_000
    invest = np.ones(ds.times.size, dtype=bool)
    if cfg.market_filter and btc_col is not None:
        k = ds.feature_names.index("btc_ret_168h")
        invest = ds.X[:, btc_col, k] > 0
    w = _topk_weights(pred, ds.eligible, cfg.top_k, invest)[live]
    gross = ds.gross[live]
    eligible = ds.eligible[live]
    strat, turnover = _portfolio(w, gross, cost)
    ppy = HOURS_PER_YEAR / ds.horizon
    if btc_col is not None:
        bw = np.zeros_like(w)
        bw[:, btc_col] = np.where(eligible[:, btc_col], 1.0, 0.0)
        btc, _ = _portfolio(bw, gross, cost)
    else:
        btc = np.full(w.shape[0], np.nan)
    uw = eligible / np.maximum(eligible.sum(axis=1, keepdims=True), 1)
    universe, _ = _portfolio(uw, gross, cost)
    # The null tests SELECTION skill, so both sides are compared before costs:
    # random picks rotate more than a model and would otherwise lose on costs
    # alone. Costs are judged by the other gates.
    rng = np.random.default_rng(cfg.seed)
    null = np.zeros(cfg.null_draws)
    for i in range(cfg.null_draws):
        noise = np.where(eligible, rng.random(eligible.shape), np.nan)
        nw = _topk_weights(noise, eligible, cfg.top_k, invest[live])
        null[i] = sharpe(_portfolio(nw, gross, 0.0)[0], ppy)
    gross_sharpe = sharpe(_portfolio(w, gross, 0.0)[0], ppy)
    return Result(ds.times[live], strat, btc, universe, turnover, w.sum(axis=1), null, ppy,
                  {"gross_sharpe": gross_sharpe})


def summary(res: Result, grid_ms: np.ndarray) -> dict:
    def stats(r):
        eq = np.cumprod(1 + np.nan_to_num(r))
        dd = float((1 - eq / np.maximum.accumulate(eq)).max()) if eq.size else 0.0
        return {"total_return": float(eq[-1] - 1) if eq.size else 0.0,
                "sharpe": sharpe(r, res.periods_per_year), "max_drawdown": dd}
    years = (grid_ms[res.times] // 3_600_000 // 24 // 365.2425 + 1970).astype(int)
    by_year = {}
    for y in np.unique(years):
        m = years == y
        by_year[int(y)] = {"strategy": float(np.prod(1 + res.strategy[m]) - 1),
                           "btc": float(np.prod(1 + np.nan_to_num(res.btc[m])) - 1)}
    s = res.extra.get("gross_sharpe", sharpe(res.strategy, res.periods_per_year))
    return {
        "periods": int(res.strategy.size),
        "strategy": stats(res.strategy),
        "btc_hold": stats(res.btc),
        "universe_equal_weight": stats(res.universe),
        "mean_turnover": float(res.turnover.mean()),
        "mean_exposure": float(res.exposure.mean()),
        "gross_sharpe": float(s),
        "null_p_value": float((np.sum(res.null_sharpes >= s) + 1) / (res.null_sharpes.size + 1)),
        "null_sharpe_p95": float(np.quantile(res.null_sharpes, 0.95)),
        "by_year": by_year,
    }
