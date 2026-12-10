"""TB-012-H1: multi-coin time-series trend with volatility target and cash.

Implements the rules pre-registered in
docs/research/TB-012-H1-MULTI-COIN-TREND-PREREGISTRATION.md (D-041), section 3.
Dates are UTC days; "day t" is the daily candle that closes at 00:00 of t+1.

- Listing epochs (same rule as P4): a gap of >= 7 missing days ends an epoch;
  every window (channel, volatility, eligibility) lives inside one epoch.
- Universe: on the last day of each month, eligible pairs (bar that day, >= 365
  days in the current epoch, the last 30 days all present) ranked by the
  MEDIAN daily quote volume of those 30 days; the top 20 are the universe of
  the next month.
- Signal per horizon L in HORIZONS: Donchian channel of the L closes BEFORE t;
  entry when close(t) > channel high; while long, stop = max(previous stop,
  channel middle at t) and exit when close(t) < stop. The stop never falls.
  s_i(t) = fraction of the 9 horizons that are long.
- Volatility: sample std (ddof=1) of the valid daily log returns of the 90
  days up to t, annualized by sqrt(365); fewer than 90 valid returns in the
  epoch means weight zero.
- Target: w = s * min(1, vol_target / vol) / n_div, scaled down if the sum
  exceeds 1; the rest is USDT.
- Execution: decision at the close of t, market fill at the OPEN of t+1 with
  cost per side; a coin trades only when its target goes 0 <-> positive or
  differs from the held weight by more than 20% (relative). Quantities are
  floored to the declared step; an order below the declared minimum notional
  is refused and counted. A held coin whose epoch ends (delisting or a gap of
  7+ days) is sold at its last close with the adverse cost (or the scenario
  cost if higher).

Offline research only; 2025+ never reaches this module (readers refuse it).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import math
import warnings

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

HORIZONS = (5, 10, 20, 30, 60, 90, 150, 250, 360)
VOL_DAYS = 90
UNIVERSE_SIZE = 20
MIN_EPOCH_DAYS = 365
VOLUME_DAYS = 30
EPOCH_GAP_DAYS = 7
PERIODS_PER_YEAR = 365.0
ADVERSE_COST = (20 + 15) / 10_000


@dataclass
class DailyPanel:
    days: tuple[date, ...]          # one per row, consecutive UTC days
    symbols: tuple[str, ...]
    open: np.ndarray                # (D, S) NaN when the day has no candle
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    qvol: np.ndarray
    ep_start: np.ndarray            # (D, S) first row of the epoch covering the day, -1 outside
    ep_end: np.ndarray              # (D, S) last row (last candle) of that epoch, -1 outside
    dataset_sha256: str = ""

    def col(self, symbol: str) -> int:
        return self.symbols.index(symbol)

    def row(self, day: date) -> int:
        return (day - self.days[0]).days


def panel_from_series(series: dict, dataset_sha256: str = "") -> DailyPanel:
    """Build the (D, S) panel from {symbol: (DailyBar, ...)} (xs_data.load_universe)."""
    symbols = tuple(sorted(s for s, b in series.items() if b))
    first = min(series[s][0].day for s in symbols)
    last = max(series[s][-1].day for s in symbols)
    D, S = (last - first).days + 1, len(symbols)
    arr = {k: np.full((D, S), np.nan) for k in ("open", "high", "low", "close", "qvol")}
    ep_start = np.full((D, S), -1, dtype=np.int64)
    ep_end = np.full((D, S), -1, dtype=np.int64)
    for j, s in enumerate(symbols):
        rows = []
        for b in series[s]:
            i = (b.day - first).days
            rows.append(i)
            arr["open"][i, j] = float(b.open)
            arr["high"][i, j] = float(b.high)
            arr["low"][i, j] = float(b.low)
            arr["close"][i, j] = float(b.close)
            arr["qvol"][i, j] = float(b.quote_volume)
        start = rows[0]
        for k in range(1, len(rows) + 1):
            if k == len(rows) or rows[k] - rows[k - 1] - 1 >= EPOCH_GAP_DAYS:
                end = rows[k - 1]
                ep_start[start:end + 1, j] = start
                ep_end[start:end + 1, j] = end
                if k < len(rows):
                    start = rows[k]
    days = tuple(date.fromordinal(first.toordinal() + i) for i in range(D))
    return DailyPanel(days, symbols, arr["open"], arr["high"], arr["low"], arr["close"],
                      arr["qvol"], ep_start, ep_end, dataset_sha256)


def _epochs(panel: DailyPanel, j: int):
    """(start, end) row spans of the epochs of column j."""
    es = panel.ep_start[:, j]
    out, d = [], 0
    while d < es.size:
        if es[d] >= 0:
            end = int(panel.ep_end[d, j])
            out.append((d, end))
            d = end + 1
        else:
            d += 1
    return out


def donchian_long(close: np.ndarray, L: int) -> np.ndarray:
    """Long state per row for ONE epoch segment of closes (NaN = no candle).

    Channel at i = closes of rows i-L .. i-1 (NaN ignored); needs i >= L.
    A row without a close keeps the previous state.
    """
    n = close.size
    state = np.zeros(n, dtype=bool)
    if n <= L:
        return state
    win = sliding_window_view(close, L)[: n - L]      # win[k] = close[k : k+L] -> row k+L
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)   # all-NaN window -> NaN
        hi = np.nanmax(win, axis=1)
        lo = np.nanmin(win, axis=1)
    long, stop = False, -math.inf
    for k in range(n - L):
        i = k + L
        c = close[i]
        if not (c == c) or not (hi[k] == hi[k]):
            state[i] = long
            continue
        mid = (hi[k] + lo[k]) / 2.0
        if long:
            stop = max(stop, mid)
            if c < stop:
                long = False
        elif c > hi[k]:
            long, stop = True, mid
        state[i] = long
    return state


def signal_and_vol(panel: DailyPanel, cols=None) -> tuple[np.ndarray, np.ndarray]:
    """(s, sigma), both (D, S); sigma NaN when fewer than 90 valid returns in the epoch."""
    D, S = panel.close.shape
    sig = np.zeros((D, S))
    vol = np.full((D, S), np.nan)
    for j in (range(S) if cols is None else cols):
        for a, b in _epochs(panel, j):
            c = panel.close[a:b + 1, j]
            longs = sum(donchian_long(c, L).astype(float) for L in HORIZONS)
            sig[a:b + 1, j] = longs / len(HORIZONS)
            r = np.full(c.size, np.nan)
            with np.errstate(all="ignore"):
                r[1:] = np.log(c[1:] / c[:-1])   # NaN unless both days have a candle
            valid = ~np.isnan(r)
            count = np.cumsum(valid)
            for i in range(c.size):
                if count[i] < VOL_DAYS or np.isnan(c[i]):
                    continue
                w = r[max(0, i - VOL_DAYS + 1):i + 1]
                w = w[~np.isnan(w)]
                if w.size >= 2:
                    vol[a + i, j] = float(w.std(ddof=1)) * math.sqrt(PERIODS_PER_YEAR)
    return sig, vol


def month_ends(panel: DailyPanel) -> list[int]:
    """Rows that are the last calendar day of a month."""
    return [i for i, d in enumerate(panel.days)
            if date.fromordinal(d.toordinal() + 1).day == 1]


def universe_at(panel: DailyPanel, e: int, size: int = UNIVERSE_SIZE) -> tuple[str, ...]:
    """Top-`size` eligible symbols at month-end row e, by 30-day median quote volume."""
    out = []
    for j, s in enumerate(panel.symbols):
        st = panel.ep_start[e, j]
        if st < 0 or np.isnan(panel.close[e, j]) or e - st + 1 < MIN_EPOCH_DAYS:
            continue
        v = panel.qvol[e - VOLUME_DAYS + 1:e + 1, j]
        if e - VOLUME_DAYS + 1 < st or np.isnan(v).any():
            continue
        out.append((-float(np.median(v)), s))
    out.sort()
    return tuple(s for _, s in out[:size])


def membership(panel: DailyPanel, size: int = UNIVERSE_SIZE) -> tuple[np.ndarray, dict]:
    """(D, S) bool: member of the universe chosen at the previous month end."""
    D, S = panel.close.shape
    m = np.zeros((D, S), dtype=bool)
    chosen = {}
    for e in month_ends(panel):
        names = universe_at(panel, e, size)
        nxt = e + 1
        if nxt >= D:
            continue
        end = nxt
        while end + 1 < D and panel.days[end + 1].day != 1:
            end += 1
        chosen[panel.days[nxt].isoformat()[:7]] = names
        for s in names:
            m[nxt:end + 1, panel.col(s)] = True
    return m, chosen


def target_weights(sig: np.ndarray, vol: np.ndarray, member: np.ndarray, close: np.ndarray,
                   vol_target: float, n_div: int) -> np.ndarray:
    """Pre-registered target per row (decision at that row's close).

    NaN = no decision (member without a candle that day: hold what is held).
    """
    with np.errstate(all="ignore"):
        scale = np.minimum(1.0, vol_target / vol)
    w = np.where(member & ~np.isnan(vol), sig * scale / n_div, 0.0)
    w = np.where(member & np.isnan(close), np.nan, w)
    tot = np.nansum(w, axis=1)
    over = tot > 1.0
    w[over] = w[over] / tot[over, None]
    return w


# --- Simulator ---------------------------------------------------------------

@dataclass(frozen=True)
class SimConfig:
    capital: float = 10_000.0
    cost: float = (10 + 5) / 10_000      # per side, on traded notional
    rule: str = "h1"                      # h1 | d4 | monthly
    rel_threshold: float = 0.20
    abs_threshold: float = 0.05
    min_notional: float = 5.0
    forced_cost: float = ADVERSE_COST


@dataclass
class SimResult:
    days: tuple[date, ...]
    equity: np.ndarray        # (n+1,) close marks; [0] = capital before the window
    returns: np.ndarray       # (n,)
    exposure: np.ndarray      # (n,) invested / equity at the close
    turnover: np.ndarray      # (n,) traded notional / equity
    trades: int = 0
    buys: int = 0
    sells: int = 0
    refused_min_notional: int = 0
    no_open_bar: int = 0
    forced_exits: int = 0
    pnl_by_symbol: dict = field(default_factory=dict)
    held_count: np.ndarray | None = None


def _floor(x: np.ndarray, step: np.ndarray) -> np.ndarray:
    return np.floor(x / step + 1e-9) * step


def simulate(panel: DailyPanel, targets: np.ndarray, first: int, last: int,
             cfg: SimConfig, steps: np.ndarray | None = None) -> SimResult:
    """Run rows first..last (inclusive). Orders decided at the close of row t-1
    (targets[t-1]) fill at the open of row t."""
    S = len(panel.symbols)
    steps = np.full(S, 1e-5) if steps is None else steps
    window = targets[first - 1:last]
    cols = np.flatnonzero(np.nan_to_num(window).any(axis=0))
    o = panel.open[first:last + 1][:, cols]
    c = panel.close[first:last + 1][:, cols]
    tg = window[:, cols]
    ep_end = panel.ep_end[:, cols]
    step = steps[cols]
    n, k = o.shape
    qty = np.zeros(k)
    last_close = panel.close[first - 1, cols].copy()
    last_row = np.full(k, first - 1)
    cash = cfg.capital
    pnl = np.zeros(k)
    equity = np.zeros(n + 1)
    equity[0] = cfg.capital
    exposure, turnover, held = np.zeros(n), np.zeros(n), np.zeros(n, dtype=int)
    res = SimResult(panel.days[first:last + 1], equity, np.zeros(n), exposure, turnover)
    for i in range(n):
        t = first + i
        # 1. Forced exit of a held coin whose epoch ended at its last candle.
        for j in np.flatnonzero(qty > 0):
            lr = last_row[j]
            if t > ep_end[lr, j] >= 0:
                proceeds = qty[j] * last_close[j] * (1 - max(cfg.cost, cfg.forced_cost))
                cash += proceeds
                pnl[j] += proceeds
                turnover[i] += qty[j] * last_close[j]
                qty[j] = 0.0
                res.trades += 1
                res.sells += 1
                res.forced_exits += 1
        # 2. Orders at the open.
        trade_day = cfg.rule != "monthly" or panel.days[t].day == 1
        w = tg[i]
        if trade_day:
            px = np.where(np.isnan(o[i]), last_close, o[i])
            eq = cash + float(np.nansum(qty * px))
            cw = np.where(qty > 0, qty * np.nan_to_num(px) / eq, 0.0)
            has_t = ~np.isnan(w)
            wt = np.nan_to_num(w)
            if cfg.rule == "h1":
                want = has_t & (((wt > 0) & (cw == 0)) | ((wt == 0) & (cw > 0))
                                | ((cw > 0) & (np.abs(wt - cw) > cfg.rel_threshold * cw)))
            elif cfg.rule == "d4":
                want = has_t & ((np.abs(wt - cw) >= cfg.abs_threshold) | ((wt == 0) & (cw > 0)))
            else:
                want = has_t & (np.abs(wt - cw) > 1e-12)
            no_bar = want & np.isnan(o[i])
            res.no_open_bar += int(no_bar.sum())
            want &= ~no_bar
            desired = np.where(want, wt * eq / np.where(np.isnan(o[i]), 1.0, o[i]), qty)
            delta = desired - qty
            # Sells first.
            for j in np.flatnonzero(want & (delta < 0)):
                q = qty[j] if wt[j] == 0 else min(qty[j], float(_floor(-delta[j], step[j])))
                notional = q * o[i, j]
                if q <= 0 or notional < cfg.min_notional:
                    res.refused_min_notional += 1
                    continue
                cash += notional * (1 - cfg.cost)
                pnl[j] += notional * (1 - cfg.cost)
                qty[j] -= q
                if qty[j] < step[j] * 0.5:
                    qty[j] = 0.0
                turnover[i] += notional
                res.trades += 1
                res.sells += 1
            buys = np.flatnonzero(want & (delta > 0))
            if buys.size:
                need = delta[buys] * o[i, buys] * (1 + cfg.cost)
                scale = min(1.0, cash / need.sum()) if need.sum() > 0 else 1.0
                for j, d in zip(buys, delta[buys] * scale):
                    q = float(_floor(d, step[j]))
                    notional = q * o[i, j]
                    if q <= 0 or notional < cfg.min_notional:
                        res.refused_min_notional += 1
                        continue
                    cost = notional * (1 + cfg.cost)
                    if cost > cash:
                        continue
                    cash -= cost
                    pnl[j] -= cost
                    qty[j] += q
                    turnover[i] += notional
                    res.trades += 1
                    res.buys += 1
        # 3. Mark at the close.
        seen = ~np.isnan(c[i])
        last_close = np.where(seen, c[i], last_close)
        last_row = np.where(seen, t, last_row)
        value = float(np.nansum(qty * last_close))
        equity[i + 1] = cash + value
        exposure[i] = value / equity[i + 1] if equity[i + 1] > 0 else 0.0
        turnover[i] /= equity[i] if equity[i] > 0 else 1.0
        held[i] = int((qty > 0).sum())
    res.returns = equity[1:] / equity[:-1] - 1
    final = pnl + qty * np.nan_to_num(last_close)
    res.pnl_by_symbol = {panel.symbols[cols[j]]: float(final[j]) for j in range(k)
                         if final[j] != 0}
    res.held_count = held
    return res


# --- Metrics -----------------------------------------------------------------

def sharpe(r: np.ndarray) -> float:
    r = r[~np.isnan(r)]
    if r.size < 3 or r.std(ddof=1) == 0:
        return 0.0
    return float(r.mean() / r.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR))


def max_drawdown(equity: np.ndarray) -> float:
    peak = np.maximum.accumulate(equity)
    return float(np.max(1 - equity / peak))


def period_returns(days: tuple[date, ...], r: np.ndarray, key) -> dict[str, float]:
    out: dict[str, float] = {}
    for d, x in zip(days, r):
        k = key(d)
        out[k] = (1 + out.get(k, 0.0)) * (1 + x) - 1
    return out


def by_year(days, r):
    return period_returns(days, r, lambda d: str(d.year))


def by_semester(days, r):
    return period_returns(days, r, lambda d: f"{d.year}H{1 if d.month <= 6 else 2}")


def summary(res: SimResult) -> dict:
    return {
        "total_return": float(res.equity[-1] / res.equity[0] - 1),
        "sharpe": sharpe(res.returns),
        "max_drawdown": max_drawdown(res.equity),
        "mean_exposure": float(res.exposure.mean()),
        "mean_turnover": float(res.turnover.mean()),
        "trades": res.trades,
        "buys": res.buys,
        "sells": res.sells,
        "refused_min_notional": res.refused_min_notional,
        "no_open_bar": res.no_open_bar,
        "forced_exits": res.forced_exits,
        "mean_coins_held": float(res.held_count.mean()) if res.held_count is not None else 0.0,
        "by_year": by_year(res.days, res.returns),
        "by_semester": by_semester(res.days, res.returns),
    }


def shifted_null(panel: DailyPanel, targets: np.ndarray, first: int, last: int,
                 cfg: SimConfig, draws: int, seed: int, steps=None) -> tuple[float, np.ndarray]:
    """(actual gross Sharpe, null Sharpes): the whole target path of the window
    is moved by ONE common circular shift k in [30, n-30) per draw, cost 0."""
    gross = SimConfig(cfg.capital, 0.0, cfg.rule, cfg.rel_threshold, cfg.abs_threshold,
                      cfg.min_notional, 0.0)
    actual = sharpe(simulate(panel, targets, first, last, gross, steps).returns)
    rng = np.random.default_rng(seed)
    n = last - first + 1
    out = np.zeros(draws)
    for i in range(draws):
        k = int(rng.integers(30, n - 30))
        t2 = targets.copy()
        t2[first - 1:last] = np.roll(targets[first - 1:last], k, axis=0)
        out[i] = sharpe(simulate(panel, t2, first, last, gross, steps).returns)
    return actual, out


# --- D-018 informative overlay (Owner decision 2026-12-06: not used by gates) --

def mean_true_range(panel: DailyPanel, t: int, j: int, bars: int) -> float | None:
    """Simple mean true range of the ``bars`` daily candles ending at row t,
    all inside one epoch and present; None otherwise (TB-011-A convention)."""
    lo = t - bars
    if lo < 0 or panel.ep_start[t, j] < 0 or lo < panel.ep_start[t, j]:
        return None
    h, low, c = panel.high[lo:t + 1, j], panel.low[lo:t + 1, j], panel.close[lo:t + 1, j]
    if np.isnan(h).any() or np.isnan(low).any() or np.isnan(c).any():
        return None
    tr = np.maximum(h[1:] - low[1:], np.maximum(abs(h[1:] - c[:-1]), abs(low[1:] - c[:-1])))
    return float(tr.mean())


def simulate_d018(panel: DailyPanel, targets: np.ndarray, first: int, last: int,
                  cfg: SimConfig, steps: np.ndarray | None = None, policy=None) -> tuple[
                      SimResult, dict]:
    """The same targets through the D-018 RiskEngine (TB-007-A, unchanged).

    Platform semantics (TB-011-A/D): entry only from zero (no pyramiding or
    resize), sized by the engine (2% risk to a 2xATR(20) stop, 6% monthly
    lock, drawdown cut, BTC+ETH <= 50%), floored to the step and refused below
    the minimum; exit when the target goes to zero or the stop is hit on a
    daily close; every fill at the next open. Informative only.
    """
    from datetime import datetime, timezone
    from decimal import Decimal

    from trader_binance.risk_engine import (
        AccountSnapshot, EntryRequest, OpenPosition, RiskEngine, RiskPolicy, RiskVerdict,
        SymbolRules,
    )

    policy = policy or RiskPolicy()
    S = len(panel.symbols)
    steps = np.full(S, 1e-5) if steps is None else steps
    window = targets[first - 1:last]
    cols = np.flatnonzero(np.nan_to_num(window).any(axis=0)).tolist()
    engines = {j: RiskEngine(policy, SymbolRules(panel.symbols[j], Decimal(repr(float(steps[j]))),
                                                 Decimal(0), Decimal(repr(float(cfg.min_notional)))))
               for j in cols}
    dec = lambda x: Decimal(repr(float(x)))  # noqa: E731
    n = last - first + 1
    cash = cfg.capital
    book: dict[int, list] = {}     # j -> [qty, entry, stop]
    last_close = {j: panel.close[first - 1, j] for j in cols}
    last_row = {j: first - 1 for j in cols}
    pending_stop: set[int] = set()
    pnl = {j: 0.0 for j in cols}
    equity = np.zeros(n + 1)
    equity[0] = cfg.capital
    exposure, turnover, held = np.zeros(n), np.zeros(n), np.zeros(n, dtype=int)
    res = SimResult(panel.days[first:last + 1], equity, np.zeros(n), exposure, turnover)
    verdicts: dict[str, int] = {}
    peak = cfg.capital
    month_key, month_start = None, cfg.capital

    def value() -> float:
        return sum(q * last_close[j] for j, (q, _, _) in book.items())

    def sell(j: int, px: float, i: int, cost: float, stop: bool) -> None:
        nonlocal cash
        q = book.pop(j)[0]
        cash += q * px * (1 - cost)
        pnl[j] += q * px * (1 - cost)
        turnover[i] += q * px
        res.trades += 1
        res.sells += 1
        key = "STOP_EXIT" if stop else "STRATEGY_EXIT"
        verdicts[key] = verdicts.get(key, 0) + 1

    for i in range(n):
        t = first + i
        for j in list(book):
            if t > panel.ep_end[last_row[j], j] >= 0:
                sell(j, last_close[j], i, max(cfg.cost, cfg.forced_cost), False)
                res.forced_exits += 1
                pending_stop.discard(j)
        eq_prev = cash + value()
        when = datetime.combine(panel.days[t], datetime.min.time(), tzinfo=timezone.utc)
        key = (when.year, when.month)
        if key != month_key:
            month_key, month_start = key, max(eq_prev, 0.01)
        peak = max(peak, eq_prev)
        tg = np.nan_to_num(targets[t - 1])
        for j in list(book):
            if (j in pending_stop or tg[j] == 0) and not np.isnan(panel.open[t, j]):
                sell(j, panel.open[t, j], i, cfg.cost, j in pending_stop)
                pending_stop.discard(j)
        order = sorted((j for j in cols if tg[j] > 0 and j not in book), key=lambda j: -tg[j])
        for j in order:
            ref = panel.close[t - 1, j]
            if np.isnan(ref):
                continue
            eq_now = cash + value()
            budget = min(tg[j] * eq_now, cash / (1 + cfg.cost))
            if budget <= 0:
                continue
            atr = mean_true_range(panel, t - 1, j, policy.atr_period)
            acct = AccountSnapshot(dec(max(eq_now, 0)), dec(max(peak, eq_now)), dec(month_start),
                                   tuple(OpenPosition(panel.symbols[k], dec(q), dec(e),
                                                      dec(last_close[k]), dec(s))
                                         for k, (q, e, s) in book.items()))
            d = engines[j].evaluate_entry(EntryRequest(
                panel.symbols[j], f"d{t}", when, dec(ref),
                None if atr is None else dec(atr), dec(budget / ref), acct))
            k = f"ENTRY:{d.verdict.value}:{'+'.join(r.value for r in d.reasons)}"
            verdicts[k] = verdicts.get(k, 0) + 1
            if d.verdict is RiskVerdict.REJECTED:
                continue
            px = panel.open[t, j]
            if np.isnan(px):
                res.no_open_bar += 1
                continue
            q = float(d.approved_quantity)
            if q * px * (1 + cfg.cost) > cash:
                q = float(_floor(np.array(cash / (px * (1 + cfg.cost))), steps[j]))
            if q <= 0 or q * px < cfg.min_notional:
                res.refused_min_notional += 1
                continue
            cash -= q * px * (1 + cfg.cost)
            pnl[j] -= q * px * (1 + cfg.cost)
            turnover[i] += q * px
            book[j] = [q, px, float(d.stop_price)]
            res.trades += 1
            res.buys += 1
        for j in cols:
            c = panel.close[t, j]
            if not np.isnan(c):
                last_close[j], last_row[j] = c, t
                if j in book and c <= book[j][2]:
                    pending_stop.add(j)
        v = value()
        equity[i + 1] = cash + v
        exposure[i] = v / equity[i + 1] if equity[i + 1] > 0 else 0.0
        turnover[i] /= equity[i] if equity[i] > 0 else 1.0
        held[i] = len(book)
    res.returns = equity[1:] / equity[:-1] - 1
    for j, (q, _, _) in book.items():
        pnl[j] += q * last_close[j]
    res.pnl_by_symbol = {panel.symbols[j]: v for j, v in pnl.items() if v}
    res.held_count = held
    return res, dict(sorted(verdicts.items()))
