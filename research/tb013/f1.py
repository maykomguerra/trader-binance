"""TB-013-F1: constant mix BTC/ETH/USDT rebalanced by bands.

Implements the rules pre-registered in
docs/research/TB-013-F1-CONSTANT-MIX-PREREGISTRATION.md (D-043), section 3.
Dates are UTC days; "day t" is the daily candle that closes at 00:00 of t+1.

- Start: 100% USDT before the window; the target mix is bought at the OPEN of
  the first window day (same purchase for every rule, including the buy-and-hold
  "parked mix" benchmark).
- Decision at the close of day t, only when BOTH assets have a candle that day.
  Rules: ``band`` (any of the three weights, cash included, outside
  target * [1 - band, 1 + band]), ``monthly`` (t is the last day of a month),
  ``none`` (parked mix: never rebalances), ``dates`` (given decision rows; the
  random-dates null of gate 6).
- Order: quantities that bring every asset to its target with the equity at the
  close of t; executed at the OPEN of t+1, sells first, buys limited to the cash
  available. If t+1 lacks the candle of either asset the order is dropped (no
  second attempt). Quantities are floored to the declared step; an order below
  the minimum notional is refused and counted; never rounded up.
- Cash (USDT) earns nothing.

Offline research only; 2025+ never reaches this module (readers refuse it).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
import math

import numpy as np

from research.tb012.h1 import by_semester, by_year, max_drawdown, sharpe

ASSETS = ("BTCUSDT", "ETHUSDT")
BAND = 0.25
HALVES = ((date(2020, 1, 1), date(2022, 12, 31)), (date(2023, 1, 1), date(2024, 12, 31)))


@dataclass(frozen=True)
class MixConfig:
    weights: tuple[float, float] = (1 / 3, 1 / 3)   # BTC, ETH; cash = 1 - sum
    rule: str = "band"                               # band | monthly | none | dates
    band: float = BAND
    capital: float = 10_000.0
    cost: float = (10 + 5) / 10_000                  # per side, on traded notional
    min_notional: float = 5.0
    steps: tuple[float, float] = (1e-5, 1e-4)
    dates: frozenset[int] = frozenset()              # decision rows for rule "dates"

    def targets(self) -> np.ndarray:
        """(BTC, ETH, cash) target weights."""
        return np.array([self.weights[0], self.weights[1], 1.0 - sum(self.weights)])


@dataclass
class MixResult:
    days: tuple[date, ...]
    equity: np.ndarray          # (n+1,) close marks; [0] = capital before the window
    returns: np.ndarray         # (n,)
    weights: np.ndarray         # (n, 3) BTC, ETH, cash at the close
    turnover: np.ndarray        # (n,) traded notional / previous equity
    rebalances: int = 0         # executed rebalance events (initial purchase excluded)
    decisions: int = 0          # rebalance decisions taken
    dropped: int = 0            # decisions whose execution day lacked a candle
    orders: int = 0             # order legs generated (initial purchase included)
    refused_min_notional: int = 0
    trades: int = 0
    fees: float = 0.0
    initial_orders: int = 0     # legs of the initial purchase (inside `orders`)
    initial_refused: int = 0    # refusals of the initial purchase (inside the total)
    decision_rows: list = field(default_factory=list)


def band_breached(w: np.ndarray, targets: np.ndarray, band: float) -> bool:
    """True when any weight lies outside target * [1 - band, 1 + band]."""
    for x, t in zip(w, targets):
        if t <= 0:
            if x > 1e-12:
                return True
            continue
        if x < t * (1 - band) - 1e-12 or x > t * (1 + band) + 1e-12:
            return True
    return False


def _floor(x: float, step: float) -> float:
    return math.floor(x / step + 1e-9) * step


def simulate_mix(days: tuple[date, ...], opens: np.ndarray, closes: np.ndarray,
                 first: int, last: int, cfg: MixConfig) -> MixResult:
    """Run rows first..last (inclusive) of (D, 2) BTC/ETH opens and closes (NaN = no candle)."""
    tw = cfg.targets()
    steps = np.array(cfg.steps, dtype=float)
    n = last - first + 1
    equity = np.zeros(n + 1)
    equity[0] = cfg.capital
    weights = np.zeros((n, 3))
    turnover = np.zeros(n)
    res = MixResult(tuple(days[first:last + 1]), equity, np.zeros(n), weights, turnover)
    cash = cfg.capital
    qty = np.zeros(2)
    last_close = np.array(closes[first - 1], dtype=float) if first > 0 else np.full(2, np.nan)

    def full(row: int) -> bool:
        return not (np.isnan(opens[row]).any() or np.isnan(closes[row]).any())

    def execute(delta: np.ndarray, px: np.ndarray, i: int) -> int:
        nonlocal cash
        filled = 0
        for j in np.flatnonzero(delta < 0):            # sells first
            res.orders += 1
            q = min(qty[j], _floor(-delta[j], steps[j]))
            notional = q * px[j]
            if q <= 0 or notional < cfg.min_notional:
                res.refused_min_notional += 1
                continue
            cash += notional * (1 - cfg.cost)
            res.fees += notional * cfg.cost
            qty[j] -= q
            turnover[i] += notional
            res.trades += 1
            filled += 1
        for j in np.flatnonzero(delta > 0):
            res.orders += 1
            q = _floor(delta[j], steps[j])
            if q * px[j] * (1 + cfg.cost) > cash:
                q = _floor(cash / (px[j] * (1 + cfg.cost)), steps[j])
            notional = q * px[j]
            if q <= 0 or notional < cfg.min_notional:
                res.refused_min_notional += 1
                continue
            cash -= notional * (1 + cfg.cost)
            res.fees += notional * cfg.cost
            qty[j] += q
            turnover[i] += notional
            res.trades += 1
            filled += 1
        return filled

    if not full(first):
        raise ValueError("the first window day must have both candles (initial purchase)")
    pending: np.ndarray | None = None
    for i in range(n):
        t = first + i
        if i == 0:
            px = opens[t]
            execute(cfg.capital * tw[:2] / (px * (1 + cfg.cost)), px, i)
            res.initial_orders, res.initial_refused = res.orders, res.refused_min_notional
        elif pending is not None:
            if full(t):
                if execute(pending, opens[t], i):
                    res.rebalances += 1
            else:
                res.dropped += 1
            pending = None
        seen = ~np.isnan(closes[t])
        last_close = np.where(seen, closes[t], last_close)
        value = qty * last_close
        eq = cash + float(value.sum())
        equity[i + 1] = eq
        weights[i] = [value[0] / eq, value[1] / eq, cash / eq] if eq > 0 else [0, 0, 0]
        turnover[i] /= equity[i] if equity[i] > 0 else 1.0
        if t == last or not seen.all():
            continue
        if cfg.rule == "band":
            go = band_breached(weights[i], tw, cfg.band)
        elif cfg.rule == "monthly":
            go = days[t + 1].day == 1
        elif cfg.rule == "dates":
            go = t in cfg.dates
        elif cfg.rule == "none":
            go = False
        else:
            raise ValueError(f"unknown rule {cfg.rule!r}")
        if go:
            pending = eq * tw[:2] / closes[t] - qty
            res.decisions += 1
            res.decision_rows.append(t)
    res.returns = equity[1:] / equity[:-1] - 1
    return res


# --- Metrics -----------------------------------------------------------------

def _compound(days, r, lo: date, hi: date) -> float:
    out = 1.0
    for d, x in zip(days, r):
        if lo <= d <= hi:
            out *= 1 + x
    return out - 1


def summary(res: MixResult) -> dict:
    return {
        "total_return": float(res.equity[-1] / res.equity[0] - 1),
        "sharpe": sharpe(res.returns),
        "max_drawdown": max_drawdown(res.equity),
        "mean_weights_btc_eth_cash": [float(x) for x in res.weights.mean(axis=0)],
        "annual_turnover": float(res.turnover.sum() / max(len(res.days), 1) * 365.0),
        "rebalances": res.rebalances,
        "decisions": res.decisions,
        "dropped_missing_candle": res.dropped,
        "orders": res.orders,
        "trades": res.trades,
        "refused_min_notional": res.refused_min_notional,
        "rebalance_orders": res.orders - res.initial_orders,
        "rebalance_refused_min_notional": res.refused_min_notional - res.initial_refused,
        "fees_paid": float(res.fees),
        "by_year": by_year(res.days, res.returns),
        "by_semester": by_semester(res.days, res.returns),
    }


def rebalancing_return(main: MixResult, parked: MixResult) -> float:
    """RR = final equity of the main rule / final equity of the parked mix - 1."""
    return float(main.equity[-1] / parked.equity[-1] - 1)


def semester_rr(main: MixResult, parked: MixResult) -> dict[str, float]:
    """Main semester return minus parked-mix semester return (gate 5)."""
    a, b = by_semester(main.days, main.returns), by_semester(parked.days, parked.returns)
    return {k: a[k] - b[k] for k in a}


def half_rr(main: MixResult, parked: MixResult) -> dict[str, float]:
    out = {}
    for lo, hi in HALVES:
        m = _compound(main.days, main.returns, lo, hi)
        p = _compound(parked.days, parked.returns, lo, hi)
        out[f"{lo.year}-{hi.year}"] = float((1 + m) / (1 + p) - 1)
    return out


# --- Nulls -------------------------------------------------------------------

def random_dates_null(days, opens, closes, first: int, last: int, cfg: MixConfig,
                      count: int, draws: int, seed: int) -> np.ndarray:
    """Gate 6: RR of `count` rebalance decisions on days drawn uniformly without
    replacement among the window days where a decision is possible (both
    candles present, not the last day), same execution rule and cost."""
    parked = simulate_mix(days, opens, closes, first, last, replace(cfg, rule="none"))
    pool = np.array([t for t in range(first, last)
                     if not np.isnan(closes[t]).any()], dtype=np.int64)
    rng = np.random.default_rng(seed)
    out = np.zeros(draws)
    for k in range(draws):
        rows = frozenset(int(x) for x in rng.choice(pool, size=min(count, pool.size),
                                                     replace=False))
        r = simulate_mix(days, opens, closes, first, last, replace(cfg, rule="dates", dates=rows))
        out[k] = rebalancing_return(r, parked)
    return out


def shuffled_paths_null(days, opens, closes, first: int, last: int, cfg: MixConfig,
                        draws: int, seed: int) -> np.ndarray:
    """Informative only: daily close-to-close returns of BTC and ETH permuted
    jointly (keeps volatility and correlation, destroys reversal); open of each
    day = previous close. Returns the RR of the main rule on each path."""
    c = closes[first - 1:last + 1]
    ok = ~np.isnan(c).any(axis=1)
    cc = c[ok]
    r = np.log(cc[1:] / cc[:-1])
    rng = np.random.default_rng(seed)
    m = r.shape[0]
    syn_days = tuple(days[first - 1:first - 1 + m + 1])
    out = np.zeros(draws)
    for k in range(draws):
        path = cc[0] * np.exp(np.vstack([np.zeros(2), np.cumsum(r[rng.permutation(m)], axis=0)]))
        o = np.vstack([path[:1], path[:-1]])
        main = simulate_mix(syn_days, o, path, 1, m, cfg)
        parked = simulate_mix(syn_days, o, path, 1, m, replace(cfg, rule="none"))
        out[k] = rebalancing_return(main, parked)
    return out


# --- Gates (pre-registration section 6) ---------------------------------------

def evaluate_gates(main: dict, parked: dict, btc_base: dict, dsr: float, null_p: float,
                   v200: dict) -> dict[str, bool]:
    """main/parked: {"base": MixResult, "severe": MixResult}; btc_base: summary of
    BTC buy-and-hold with base cost; v200: summary of the main rule on 200 USDT."""
    mb, ms = summary(main["base"]), summary(main["severe"])
    sem = semester_rr(main["base"], parked["base"])
    halves = half_rr(main["base"], parked["base"])
    orders = v200["rebalance_orders"]
    refused = v200["rebalance_refused_min_notional"]
    return {
        "1_severe_return_and_sharpe_positive": ms["total_return"] > 0 and ms["sharpe"] > 0,
        "2_rr_positive_base_and_severe":
            rebalancing_return(main["base"], parked["base"]) > 0
            and rebalancing_return(main["severe"], parked["severe"]) > 0,
        "3_dd_le_60pct_btc": mb["max_drawdown"] <= 0.6 * btc_base["max_drawdown"],
        "4_dsr_095": dsr >= 0.95,
        "5_rr_6_of_10_semesters_and_both_halves":
            sum(1 for x in sem.values() if x > 0) >= 6 and all(x > 0 for x in halves.values()),
        "6_beats_random_dates_null": null_p <= 0.05,
        "7_refusals_le_5pct_at_200_usdt": refused <= 0.05 * orders,
    }
