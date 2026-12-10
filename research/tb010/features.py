"""TB-010-B: causal features and forward targets on the hourly panel.

Point-in-time rule: a decision at hour t (taken at ``grid_ms[t] + 1 h``)
uses only rows ``<= t`` of the panel and funding records whose
``available_ms <= grid_ms[t] + 1 h``. Entry is at the OPEN of hour t+1 and
exit at the OPEN of hour t+1+h. The leakage test changes every value after
t and checks that the features at t do not move.

TB-010-F fixes (D-035), no parameter changed:
- a 1 h return exists only between two OBSERVED consecutive closes; a hole
  is missing data, not zero returns followed by a multi-hour jump counted as
  one hour; ``ret_k`` needs an observed close at t-k;
- the decision set (``eligible``) uses only information known at t; whether
  the next hour has a price (``executable``) is an execution fact: a pick
  without an entry price stays in cash and never enters the training target;
- a candle whose close stamp is after the hour (``Panel.late``, from
  ``available_ms``) is not known at the decision taken at that hour's end.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .panel import HOUR_MS, Panel

ELIGIBILITY_WINDOW = 720   # hours of history for liquidity and coverage
MIN_COVERAGE = 0.9
DELIST_PENALTY = 0.02      # exit at last close minus 2% when the exit price is missing

SYMBOL_FEATURES = (
    "ret_1h", "ret_4h", "ret_24h", "ret_72h", "ret_168h",
    "vol_24h", "vol_168h", "vol_ratio", "qv_z", "taker_24h", "taker_168h",
    "funding_last", "funding_7d", "dist_high_168h",
)
MARKET_FEATURES = ("btc_ret_24h", "btc_ret_168h", "btc_vol_168h", "hour_sin", "hour_cos")


@dataclass(frozen=True)
class Dataset:
    times: np.ndarray        # decision hour indexes t (into panel.grid_ms)
    eligible: np.ndarray     # bool (D, S): decision set, known at t
    X: np.ndarray            # float (D, S, F): ranked symbol features + raw market features
    entry: np.ndarray        # float (D, S): open of t+1
    gross: np.ndarray        # float (D, S): simple return entry -> exit (NaN if not eligible)
    feature_names: tuple[str, ...]
    horizon: int
    executable: np.ndarray | None = None  # bool (D, S): entry price exists at t+1


def _ffill(a: np.ndarray) -> np.ndarray:
    """Forward fill NaN along axis 0 (past values only); leading NaN stay NaN."""
    idx = np.where(~np.isnan(a), np.arange(a.shape[0])[:, None], 0)
    np.maximum.accumulate(idx, axis=0, out=idx)
    return a[idx, np.arange(a.shape[1])[None, :]]


def hourly_log_returns(close: np.ndarray) -> np.ndarray:
    """1 h log returns; NaN unless both closes t-1 and t were observed."""
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.diff(np.log(close), axis=0, prepend=np.nan)


def _rolling_sum(a: np.ndarray, w: int) -> np.ndarray:
    """Trailing sum over w rows (NaN treated as 0); rows < w-1 use what exists."""
    c = np.cumsum(np.nan_to_num(a), axis=0)
    out = c.copy()
    out[w:] = c[w:] - c[:-w]
    return out


def _rolling_count(a: np.ndarray, w: int) -> np.ndarray:
    return _rolling_sum((~np.isnan(a)).astype(float), w)


def _rolling_std(a: np.ndarray, w: int) -> np.ndarray:
    n = _rolling_count(a, w)
    s1 = _rolling_sum(a, w)
    s2 = _rolling_sum(np.where(np.isnan(a), 0.0, a * a), w)
    with np.errstate(invalid="ignore", divide="ignore"):
        var = (s2 - s1 * s1 / n) / (n - 1)
    var[n < max(3, w // 2)] = np.nan
    return np.sqrt(np.maximum(var, 0.0))


def _rolling_max(a: np.ndarray, w: int) -> np.ndarray:
    out = np.full_like(a, np.nan)
    from numpy.lib.stride_tricks import sliding_window_view
    if a.shape[0] >= w:
        win = sliding_window_view(np.nan_to_num(a, nan=-np.inf), w, axis=0)
        out[w - 1:] = win.max(axis=-1)
    out[np.isinf(out)] = np.nan
    return out


def _rank(x: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Cross-sectional rank in [-0.5, 0.5] among masked symbols; NaN -> 0."""
    out = np.zeros_like(x)
    for d in range(x.shape[0]):
        m = mask[d] & ~np.isnan(x[d])
        k = int(m.sum())
        if k >= 2:
            r = np.argsort(np.argsort(x[d, m], kind="stable"), kind="stable")
            out[d, m] = r / (k - 1) - 0.5
    return out


def _funding_at(panel: Panel, times: np.ndarray, window_ms: int) -> tuple[np.ndarray, np.ndarray]:
    cutoff = panel.grid_ms[times] + HOUR_MS
    last = np.full((times.size, len(panel.symbols)), np.nan)
    mean = np.full_like(last, np.nan)
    for j in range(len(panel.symbols)):
        fm, fr = panel.funding_ms[j], panel.funding_rate[j]
        if fm.size == 0:
            continue
        hi = np.searchsorted(fm, cutoff, side="right")
        lo = np.searchsorted(fm, cutoff - window_ms, side="right")
        csum = np.concatenate([[0.0], np.cumsum(fr)])
        ok = hi > 0
        last[ok, j] = fr[hi[ok] - 1]
        cnt = hi - lo
        has = cnt > 0
        mean[has, j] = (csum[hi[has]] - csum[lo[has]]) / cnt[has]
    return last, mean


def build_dataset(panel: Panel, horizon: int, *, step: int | None = None,
                  top_n: int = 30, btc: str = "BTCUSDT") -> Dataset:
    """Decision hours every ``step`` (default = horizon) hours, UTC-aligned.

    Eligible at t: >= 90% of the last 720 hours present, among the top-N by
    trailing 720 h quote volume, and a close at t. Executable: an entry price
    at t+1 (checked at execution, never used for the decision).
    """
    step = step or horizon
    d = panel.data
    close = d["close"]
    T, S = close.shape
    logc = np.log(_ffill(close))
    present = ~np.isnan(close)
    r1 = hourly_log_returns(close)  # NaN across holes
    cover = _rolling_sum(present.astype(float), ELIGIBILITY_WINDOW) / ELIGIBILITY_WINDOW
    qv = np.nan_to_num(d["quote_volume"])
    qv720 = _rolling_sum(qv, ELIGIBILITY_WINDOW)
    qv24 = _rolling_sum(qv, 24)
    tb24 = _rolling_sum(np.nan_to_num(d["taker_buy_quote"]), 24)
    tb168 = _rolling_sum(np.nan_to_num(d["taker_buy_quote"]), 168)
    qv168 = _rolling_sum(qv, 168)
    vol24, vol168 = _rolling_std(r1, 24), _rolling_std(r1, 168)
    high168 = _rolling_max(d["high"], 168)

    hours = (panel.grid_ms // HOUR_MS) % 24
    first = ELIGIBILITY_WINDOW
    times = np.arange(first, T - 1 - horizon)
    times = times[((panel.grid_ms[times] // HOUR_MS) + 1) % step == 0]
    t = times

    def lag(a, k):
        out = np.full((t.size, S), np.nan)
        ok = t - k >= 0
        out[ok] = np.where(present[t[ok] - k], a[t[ok]] - a[t[ok] - k], np.nan)
        return out

    with np.errstate(invalid="ignore", divide="ignore"):
        raw = {
            "ret_1h": lag(logc, 1), "ret_4h": lag(logc, 4), "ret_24h": lag(logc, 24),
            "ret_72h": lag(logc, 72), "ret_168h": lag(logc, 168),
            "vol_24h": vol24[t], "vol_168h": vol168[t], "vol_ratio": vol24[t] / vol168[t],
            "qv_z": np.log(qv24[t] * 30 + 1) - np.log(qv720[t] + 1),
            "taker_24h": np.where(qv24[t] > 0, tb24[t] / qv24[t], np.nan) - 0.5,
            "taker_168h": np.where(qv168[t] > 0, tb168[t] / qv168[t], np.nan) - 0.5,
            "dist_high_168h": logc[t] - np.log(high168[t]),
        }
    raw["funding_last"], raw["funding_7d"] = _funding_at(panel, t, 7 * 24 * HOUR_MS)

    entry = d["open"][t + 1]
    liquid_rank = np.argsort(np.argsort(-np.where(cover[t] >= MIN_COVERAGE, qv720[t], -1.0),
                                        axis=1, kind="stable"), axis=1, kind="stable")
    eligible = (cover[t] >= MIN_COVERAGE) & (liquid_rank < top_n) & ~np.isnan(close[t])
    if panel.late is not None:  # close stamped after the decision instant
        eligible &= ~panel.late[t]
    executable = eligible & ~np.isnan(entry)

    X = np.zeros((t.size, S, len(SYMBOL_FEATURES) + len(MARKET_FEATURES)))
    for k, name in enumerate(SYMBOL_FEATURES):
        X[:, :, k] = _rank(raw[name], eligible)
    b = panel.col(btc) if btc in panel.symbols else None
    if b is not None:
        X[:, :, len(SYMBOL_FEATURES)] = np.nan_to_num(lag(logc, 24)[:, b])[:, None]
        X[:, :, len(SYMBOL_FEATURES) + 1] = np.nan_to_num(lag(logc, 168)[:, b])[:, None]
        X[:, :, len(SYMBOL_FEATURES) + 2] = np.nan_to_num(vol168[t, b])[:, None]
    hour = 2 * np.pi * ((hours[t] + 1) % 24) / 24
    X[:, :, len(SYMBOL_FEATURES) + 3] = np.sin(hour)[:, None]
    X[:, :, len(SYMBOL_FEATURES) + 4] = np.cos(hour)[:, None]

    # Forward return: open t+1 -> open t+1+h; if that open is missing, the close
    # of hour t+h; if both are missing (halt/delisting), the last close in the
    # holding window minus the delisting penalty.
    exit_open = d["open"][t + 1 + horizon]
    gross = np.full((t.size, S), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        normal = exit_open / entry - 1.0
        last_close = np.full_like(entry, np.nan)
        for k in range(horizon, -1, -1):
            c = close[t + 1 + k] if k < horizon else np.full_like(entry, np.nan)
            last_close = np.where(np.isnan(last_close) & ~np.isnan(c), c, last_close)
        forced = last_close / entry * (1 - DELIST_PENALTY) - 1.0
        at_close = close[t + horizon] / entry - 1.0
    gross = np.where(~np.isnan(exit_open), normal,
                     np.where(~np.isnan(at_close), at_close, forced))
    gross[~executable] = np.nan
    return Dataset(t, eligible, X, entry, gross, SYMBOL_FEATURES + MARKET_FEATURES, horizon,
                   executable)
