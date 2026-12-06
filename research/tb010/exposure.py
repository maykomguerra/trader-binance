"""TB-010-F: family D4, exposure manager on BTC/ETH/cash (offline, numpy).

Daily decision at 00:00 UTC from closes up to that moment; the fill is the
same price (idealized next-open fill). Per asset sleeve (1/A of capital):

- trend filter: hold only while the price is above its simple moving average
  of the last ``sma_days`` daily prices (including today's);
- optional volatility target: sleeve exposure = min(1, target / realized vol
  of the last ``vol_lookback`` completed daily log returns, annualized);
- a sleeve is rebalanced only when its target moves by ``min_trade`` or more,
  or when the target is zero and something is still held (full exit).

Nothing is fitted, so there is no walk-forward: the parameters are fixed in
the pre-registration. Only 2019–2024 data may reach this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

from .evaluate import Result, sharpe
from .panel import Panel

DAY_MS = 86_400_000
PERIODS_PER_YEAR = 365.0


@dataclass(frozen=True)
class ExposureConfig:
    sma_days: int = 200
    vol_target: float = 0.0       # annualized; 0 = off
    vol_lookback: int = 30
    assets: tuple[str, ...] = ("BTCUSDT",)
    min_trade: float = 0.05
    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    null_draws: int = 1000
    seed: int = 20261206


def daily_prices(panel: Panel, symbols: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Hour index of each 00:00 UTC and the last known close before it (D, A)."""
    cols = [panel.col(s) for s in symbols]
    close = panel.data["close"][:, cols].copy()
    for j in range(close.shape[1]):  # forward fill isolated missing hours
        c = close[:, j]
        idx = np.where(np.isnan(c), 0, np.arange(c.size))
        np.maximum.accumulate(idx, out=idx)
        close[:, j] = c[idx]
    t = np.flatnonzero(panel.grid_ms % DAY_MS == 0)
    t = t[t >= 1]
    return t, close[t - 1]


def target_weights(prices: np.ndarray, cfg: ExposureConfig) -> np.ndarray:
    """Target weight per day and asset using prices up to that day only."""
    D, A = prices.shape
    n = cfg.sma_days
    w = np.zeros((D, A))
    logp = np.log(prices)
    r = np.vstack([np.full((1, A), np.nan), np.diff(logp, axis=0)])
    for a in range(A):
        p = prices[:, a]
        csum = np.concatenate([[0.0], np.cumsum(np.nan_to_num(p))])
        for d in range(n - 1, D):
            window = p[d - n + 1:d + 1]
            if np.isnan(window).any():
                continue
            if p[d] <= (csum[d + 1] - csum[d + 1 - n]) / n:
                continue
            scale = 1.0
            if cfg.vol_target:
                past = r[max(1, d - cfg.vol_lookback + 1):d + 1, a]
                past = past[~np.isnan(past)]
                if past.size < 10:
                    continue
                vol = past.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)
                scale = min(1.0, cfg.vol_target / vol) if vol > 0 else 1.0
            w[d, a] = scale / A
    return w


def simulate(target: np.ndarray, rets: np.ndarray, cost: float, min_trade: float
             ) -> tuple[np.ndarray, np.ndarray, int, np.ndarray]:
    """Net return, turnover, number of sleeve trades and held weights."""
    D, A = target.shape
    held = np.zeros(A)
    net = np.zeros(D)
    turnover = np.zeros(D)
    weights = np.zeros((D, A))
    trades = 0
    for d in range(D):
        w = held.copy()
        for a in range(A):
            gap = target[d, a] - held[a]
            if abs(gap) >= min_trade or (target[d, a] == 0 and held[a] > 0):
                w[a] = target[d, a]
                trades += 1
        turnover[d] = np.abs(w - held).sum()
        r = np.nan_to_num(rets[d])
        period = float(w @ r)
        net[d] = period - cost * turnover[d]
        weights[d] = w
        held = w * (1 + r) / (1 + period) if period > -1 else np.zeros(A)
    return net, turnover, trades, weights


def evaluate_exposure(panel: Panel, cfg: ExposureConfig, test_from_ms: int
                      ) -> tuple[Result, int]:
    """Run one configuration on the test days; returns the Result and trades."""
    every = tuple(dict.fromkeys(cfg.assets + ("BTCUSDT", "ETHUSDT")))
    t, prices = daily_prices(panel, every)
    rets = prices[1:] / prices[:-1] - 1
    t, prices = t[:-1], prices[:-1]
    cols = [every.index(s) for s in cfg.assets]
    target = target_weights(prices[:, cols], cfg)
    live = panel.grid_ms[t] >= test_from_ms
    cost = (cfg.fee_bps + cfg.slippage_bps) / 10_000
    net, turnover, trades, held = simulate(target[live], rets[live][:, cols], cost,
                                           cfg.min_trade)
    gross, _, _, _ = simulate(target[live], rets[live][:, cols], 0.0, cfg.min_trade)
    bi, ei = every.index("BTCUSDT"), every.index("ETHUSDT")
    ones = np.ones((int(live.sum()), 1))
    btc, _, _, _ = simulate(ones, rets[live][:, [bi]], cost, cfg.min_trade)
    both, _, _, _ = simulate(ones.repeat(2, 1) / 2, rets[live][:, [bi, ei]], cost, cfg.min_trade)
    # Null: same exposure path, timing moved by a random circular shift.
    rng = np.random.default_rng(cfg.seed)
    D = int(live.sum())
    null = np.zeros(cfg.null_draws)
    for i in range(cfg.null_draws):
        k = int(rng.integers(30, D - 30))
        null[i] = sharpe(simulate(np.roll(target[live], k, axis=0), rets[live][:, cols],
                                  0.0, cfg.min_trade)[0], PERIODS_PER_YEAR)
    res = Result(t[live], net, btc, both, turnover, held.sum(axis=1), null, PERIODS_PER_YEAR,
                 {"gross_sharpe": sharpe(gross, PERIODS_PER_YEAR)})
    return res, trades
