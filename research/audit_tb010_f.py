"""TB-010-F: methodological audit of the TB-010 research engine (diagnosis only).

Read-only over the collected 2019-2024 public files (2025+ refused by the
readers). Writes ONE JSON report. Never writes the research ledger, never
changes a pre-registered parameter, never creates a strategy: the D1/D1b
grids are re-run exactly as registered, then re-run once more with each
methodological correction switched on, to measure how much each defect moved
the published numbers. Corrected runs are DIAGNOSTICS, not candidates.

Ran once at commit dad8ce8 (report in docs/validation/TB-010-F-AUDIT-
METHODOLOGY-RESULT.md). Since D-035 fixed features.py, the original
``build_dataset`` equals this copy with BOTH switches on, not off.

  $env:PYTHONPATH = "src;."
  python research/audit_tb010_f.py --data-dir C:\\TraderBinanceData\\tb010 `
    --symbol-months C:\\TraderBinanceData\\tb010\\hourly-symbol-months.json `
    --out C:\\TraderBinanceData\\reports\\tb010-f-audit.json
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import time

import numpy as np

from research.run_tb010_d1 import START_MS
from research.run_tb010_d1 import variants as d1_variants
from research.run_tb010_d1b import variants as d1b_variants
from research.tb010 import features as F
from research.tb010.evaluate import (
    Config, _buffered_weights, _topk_weights, evaluate, summary, walk_forward_predictions,
)
from research.tb010.panel import HOUR_MS, load_panel
from trader_binance.overfitting import deflated_sharpe, sharpe_stats

SEALED_MS = 1_735_689_600_000  # 2025-01-01


# ----------------------------------------------------------------- dataset

def build_dataset_audit(panel, horizon: int, *, gap_aware: bool = False,
                        causal_eligibility: bool = False, top_n: int = 30,
                        btc: str = "BTCUSDT"):
    """Copy of features.build_dataset with two switches (both False = identical).

    gap_aware: a 1 h return exists only between two observed consecutive
      closes (no zero returns inside holes, no multi-hour jump counted as 1 h);
      ret_k needs an observed close at t-k.
    causal_eligibility: the decision set uses only information at t (no
      ``open[t+1]`` test); a pick without an entry price stays in cash (gross 0
      in evaluation, excluded from training targets).
    """
    step = horizon
    d = panel.data
    close = d["close"]
    T, S = close.shape
    logc = np.log(F._ffill(close))
    if gap_aware:
        lc = np.log(close)
        r1 = np.diff(lc, axis=0, prepend=np.nan)      # NaN if either side missing
    else:
        r1 = np.diff(logc, axis=0, prepend=np.nan)
    present = ~np.isnan(close)
    cover = F._rolling_sum(present.astype(float), F.ELIGIBILITY_WINDOW) / F.ELIGIBILITY_WINDOW
    qv = np.nan_to_num(d["quote_volume"])
    qv720 = F._rolling_sum(qv, F.ELIGIBILITY_WINDOW)
    qv24 = F._rolling_sum(qv, 24)
    tb24 = F._rolling_sum(np.nan_to_num(d["taker_buy_quote"]), 24)
    tb168 = F._rolling_sum(np.nan_to_num(d["taker_buy_quote"]), 168)
    qv168 = F._rolling_sum(qv, 168)
    vol24, vol168 = F._rolling_std(r1, 24), F._rolling_std(r1, 168)
    high168 = F._rolling_max(d["high"], 168)
    hours = (panel.grid_ms // HOUR_MS) % 24
    times = np.arange(F.ELIGIBILITY_WINDOW, T - 1 - horizon)
    times = times[((panel.grid_ms[times] // HOUR_MS) + 1) % step == 0]
    t = times

    def lag(a, k):
        out = np.full((t.size, S), np.nan)
        ok = t - k >= 0
        out[ok] = a[t[ok]] - a[t[ok] - k]
        if gap_aware:
            out[ok] = np.where(present[t[ok] - k], out[ok], np.nan)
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
    raw["funding_last"], raw["funding_7d"] = F._funding_at(panel, t, 7 * 24 * HOUR_MS)
    entry = d["open"][t + 1]
    liquid_rank = np.argsort(np.argsort(-np.where(cover[t] >= F.MIN_COVERAGE, qv720[t], -1.0),
                                        axis=1, kind="stable"), axis=1, kind="stable")
    known = (cover[t] >= F.MIN_COVERAGE) & (liquid_rank < top_n) & ~np.isnan(close[t])
    executable = ~np.isnan(entry)
    eligible = known if causal_eligibility else known & executable
    X = np.zeros((t.size, S, len(F.SYMBOL_FEATURES) + len(F.MARKET_FEATURES)))
    for k, name in enumerate(F.SYMBOL_FEATURES):
        X[:, :, k] = F._rank(raw[name], eligible)
    b = panel.col(btc) if btc in panel.symbols else None
    ns = len(F.SYMBOL_FEATURES)
    if b is not None:
        X[:, :, ns] = np.nan_to_num(lag(logc, 24)[:, b])[:, None]
        X[:, :, ns + 1] = np.nan_to_num(lag(logc, 168)[:, b])[:, None]
        X[:, :, ns + 2] = np.nan_to_num(vol168[t, b])[:, None]
    hour = 2 * np.pi * ((hours[t] + 1) % 24) / 24
    X[:, :, ns + 3] = np.sin(hour)[:, None]
    X[:, :, ns + 4] = np.cos(hour)[:, None]
    exit_open = d["open"][t + 1 + horizon]
    with np.errstate(invalid="ignore", divide="ignore"):
        normal = exit_open / entry - 1.0
        last_close = np.full_like(entry, np.nan)
        for k in range(horizon, -1, -1):
            c = close[t + 1 + k] if k < horizon else np.full_like(entry, np.nan)
            last_close = np.where(np.isnan(last_close) & ~np.isnan(c), c, last_close)
        forced = last_close / entry * (1 - F.DELIST_PENALTY) - 1.0
        at_close = close[t + horizon] / entry - 1.0
    gross = np.where(~np.isnan(exit_open), normal,
                     np.where(~np.isnan(at_close), at_close, forced))
    gross[~eligible] = np.nan   # non-executable picks: NaN -> 0 (cash) in the evaluator
    ds = F.Dataset(t, eligible, X, entry, gross, F.SYMBOL_FEATURES + F.MARKET_FEATURES, horizon)
    aux = {"known": known, "executable": executable, "r1": r1, "present": present,
           "raw": raw, "close": close}
    return ds, aux


# ------------------------------------------------------------------ checks

def gap_census(panel) -> dict:
    close = panel.data["close"]
    present = ~np.isnan(close)
    out = {"symbols": len(panel.symbols), "hours": int(close.shape[0]),
           "interior_missing_hours": 0, "holes": 0, "hole_length_hist": {}}
    hist: dict[str, int] = {}
    for j in range(close.shape[1]):
        idx = np.flatnonzero(present[:, j])
        if idx.size < 2:
            continue
        gaps = np.diff(idx) - 1
        gaps = gaps[gaps > 0]
        out["interior_missing_hours"] += int(gaps.sum())
        out["holes"] += int(gaps.size)
        for g in gaps:
            key = ("1" if g == 1 else "2-6" if g <= 6 else "7-24" if g <= 24
                   else "25-72" if g <= 72 else "73-720" if g <= 720 else ">720")
            hist[key] = hist.get(key, 0) + 1
    out["hole_length_hist"] = hist
    return out


def feature_exposure(ds, aux, live: np.ndarray) -> dict:
    """Eligible (decision, symbol) pairs whose features are touched by holes."""
    t = ds.times
    present = aux["present"]
    miss = 1.0 - present.astype(float)
    m24 = F._rolling_sum(miss, 25)[t]     # hours t-24..t (24 returns need 25 closes)
    m169 = F._rolling_sum(miss, 169)[t]
    prev_missing = ~present[t - 1]
    e = ds.eligible & live[:, None]
    n = int(e.sum())

    def frac(mask):
        c = int((mask & e).sum())
        return {"pairs": c, "share": c / n if n else 0.0,
                "decisions": int((mask & e).any(axis=1).sum())}
    out = {"eligible_pairs_live": n, "live_decisions": int(live.sum()),
           "ret_1h_spans_more_than_1h": frac(prev_missing),
           "vol_24h_window_has_hole": frac(m24 > 0),
           "vol_168h_window_has_hole": frac(m169 > 0)}
    for k in (4, 24, 72, 168):
        out[f"ret_{k}h_start_missing"] = frac(~present[t - k])
    return out


def eligibility_leak(ds_cur, aux, panel, live: np.ndarray) -> dict:
    """Pairs known-eligible at t but dropped because open[t+1] is missing."""
    known, exe = aux["known"], aux["executable"]
    dropped = known & ~exe
    t = ds_cur.times
    present = aux["present"]
    res = {"known_pairs": int(known.sum()), "dropped_pairs": int(dropped.sum()),
           "dropped_pairs_live": int((dropped & live[:, None]).sum()),
           "decisions_with_drop": int(dropped.any(axis=1).sum()),
           "decisions_with_drop_live": int((dropped & live[:, None]).any(axis=1).sum()),
           "resume_after_hours": {}, "never_resume": 0, "examples": []}
    hist: dict[str, int] = {}
    T = present.shape[0]
    for d, j in zip(*np.nonzero(dropped)):
        nxt = np.flatnonzero(present[t[d] + 1:, j])
        if nxt.size == 0:
            res["never_resume"] += 1
            key = "never"
        else:
            g = int(nxt[0]) + 1
            key = ("1-6" if g <= 6 else "7-24" if g <= 24 else "25-168" if g <= 168 else ">168")
        hist[key] = hist.get(key, 0) + 1
        if len(res["examples"]) < 15:
            res["examples"].append({"utc_ms": int(panel.grid_ms[t[d]] + HOUR_MS),
                                    "symbol": panel.symbols[j], "resume": key})
    res["resume_after_hours"] = hist
    del T
    return res


def collection_dependency(sm_path: Path | None, panel, ds, live) -> dict:
    """Symbol-months collected only because of month M's own volume."""
    if sm_path is None or not sm_path.is_file():
        return {"status": "SYMBOL_MONTHS_FILE_NOT_GIVEN"}
    doc = json.loads(sm_path.read_text(encoding="utf-8"))
    chosen = {s: set(m) for s, m in doc["symbol_months"].items()}

    def prev(m):
        y, mo = map(int, m.split("-"))
        return f"{y - 1:04d}-12" if mo == 1 else f"{y:04d}-{mo - 1:02d}"
    future_only = {(s, m) for s, ms in chosen.items() for m in ms if prev(m) not in ms}
    months = np.array([np.datetime64(int(x), "ms").astype("datetime64[M]").astype(str)
                       for x in panel.grid_ms[ds.times] + HOUR_MS])
    hit = np.zeros(ds.eligible.shape, dtype=bool)
    for j, s in enumerate(panel.symbols):
        ms = {m for (sym, m) in future_only if sym == s}
        if ms:
            hit[:, j] = np.isin(months, list(ms))
    e = ds.eligible & live[:, None]
    return {"top_n": doc.get("top_n"), "symbol_months_total": sum(len(m) for m in chosen.values()),
            "symbol_months_justified_only_by_month_M": len(future_only),
            "eligible_live_pairs_in_those_months": int((hit & e).sum()),
            "eligible_live_pairs": int(e.sum())}


# ------------------------------------------------------------- evaluations

def run_grid(ds, grid_ms, btc, grid, pred=None, null_draws=1000):
    pred = walk_forward_predictions(ds, grid_ms, Config()) if pred is None else pred
    rows = {}
    for vid, _h, kwargs, _p in grid:
        cfg = Config(**kwargs, null_draws=null_draws)
        res = evaluate(ds, grid_ms, cfg, btc, pred)
        s = summary(res, grid_ms)
        adverse = evaluate(ds, grid_ms, replace(cfg, fee_bps=20.0, slippage_bps=15.0,
                                                 null_draws=1), btc, pred)
        rows[vid] = {
            "gross_sharpe": s["gross_sharpe"], "net_sharpe": s["strategy"]["sharpe"],
            "total_return": s["strategy"]["total_return"],
            "max_drawdown": s["strategy"]["max_drawdown"],
            "btc_sharpe": s["btc_hold"]["sharpe"], "mean_turnover": s["mean_turnover"],
            "mean_exposure": s["mean_exposure"], "null_p_value": s["null_p_value"],
            "adverse_total_return": float(np.prod(1 + adverse.strategy) - 1),
            "_log": np.log1p(res.strategy),
            "_cfg": cfg, "_res": res,
        }
    return pred, rows


def dsr_table(rows: dict, n_total: int, groups: dict[str, list[str]]) -> dict:
    stats = {v: sharpe_stats(r["_log"].tolist()) for v, r in rows.items()}
    out = {}
    pooled = [s.sharpe for s in stats.values()]
    for v, st in stats.items():
        g = next(k for k, vs in groups.items() if v in vs)
        same = [stats[x].sharpe for x in groups[g]]
        out[v] = {"per_period_sharpe": st.sharpe,
                  "dsr_as_published_pooled_trials": deflated_sharpe(st, pooled, n_total),
                  "dsr_same_frequency_trials": deflated_sharpe(st, same, n_total)}
    return out


def top_contributor_check(rows, ds, symbols) -> dict:
    """Gate 7 picks the 'top symbol' from plain top-K of pred, not from the
    weights actually held (buffer, filter, vol target)."""
    out = {}
    for v, r in rows.items():
        res, cfg = r["_res"], r["_cfg"]
        live = np.isin(ds.times, res.times)
        g = np.nan_to_num(ds.gross[live])
        pred = r["_pred"][live]
        inv = np.ones(live.sum(), dtype=bool)
        if cfg.market_filter:
            k = ds.feature_names.index("btc_ret_168h")
            inv = ds.X[live][:, symbols.index("BTCUSDT"), k] > 0
        w = (_buffered_weights(pred, ds.eligible[live], cfg.top_k, cfg.buffer, inv)
             if cfg.buffer else _topk_weights(pred, ds.eligible[live], cfg.top_k, inv))
        actual = (w * g).sum(axis=0)
        picks = np.argsort(-np.where(np.isnan(pred), -np.inf, pred), axis=1)[:, :cfg.top_k]
        approx = np.zeros(len(symbols))
        for d, cols in enumerate(picks):
            approx[cols] += g[d, cols] / cfg.top_k
        out[v] = {"gate7_symbol": symbols[int(np.argmax(approx))],
                  "actual_top_contributor": symbols[int(np.argmax(actual))]}
    return out


def strip(rows):
    return {v: {k: x for k, x in r.items() if not k.startswith("_")} for v, r in rows.items()}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--symbol-months", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--null-draws", type=int, default=1000)
    args = p.parse_args()
    t0 = time.time()
    panel = load_panel(args.data_dir, start_ms=START_MS)
    if panel.grid_ms[-1] >= SEALED_MS:
        raise SystemExit("BLOCKED: 2025+ data reached the panel (judge is sealed)")
    btc = panel.col("BTCUSDT")
    report: dict = {"study": "TB-010-F", "dataset_sha256": panel.dataset_sha256,
                    "symbols": len(panel.symbols), "hours": int(panel.grid_ms.size),
                    "writes_ledger": False, "gap_census": gap_census(panel)}
    print(f"panel {len(panel.symbols)} x {panel.grid_ms.size}, {time.time() - t0:.0f}s", flush=True)

    # Identity check: after D-035 the corrected build_dataset equals the copy
    # with both switches on.
    ref = F.build_dataset(panel, 24, top_n=30)
    fixed, _ = build_dataset_audit(panel, 24, gap_aware=True, causal_eligibility=True)
    report["fixed_build_equals_audit_both"] = bool(
        np.array_equal(ref.X, fixed.X) and np.array_equal(ref.eligible, fixed.eligible)
        and np.array_equal(ref.gross, fixed.gross, equal_nan=True))
    del ref, fixed
    cur, aux = build_dataset_audit(panel, 24)

    # D1b as registered (h24) + D1 h24 variants share the dataset and predictions.
    grid24 = list(d1b_variants())
    pred, base = run_grid(cur, panel.grid_ms, btc, grid24, null_draws=args.null_draws)
    for r in base.values():
        r["_pred"] = pred
    live = ~np.all(np.isnan(pred), axis=1)
    report["feature_exposure_h24"] = feature_exposure(cur, aux, live)
    report["eligibility_leak_h24"] = eligibility_leak(cur, aux, panel, live)
    report["collection_dependency_h24"] = collection_dependency(args.symbol_months, panel, cur, live)
    report["d1b_reproduction"] = strip(base)
    report["d1b_dsr"] = dsr_table(base, 60, {"h24": [v for v, *_ in grid24]})
    report["d1b_gate7"] = top_contributor_check(base, cur, panel.symbols)
    print(f"D1b reproduced, {time.time() - t0:.0f}s", flush=True)
    del aux

    sens = {}
    for name, kw in (("gap_aware", {"gap_aware": True}),
                     ("causal_eligibility", {"causal_eligibility": True}),
                     ("both", {"gap_aware": True, "causal_eligibility": True})):
        ds, _ = build_dataset_audit(panel, 24, **kw)
        _, rows = run_grid(ds, panel.grid_ms, btc, grid24, null_draws=min(200, args.null_draws))
        sens[name] = strip(rows)
        del ds
        print(f"sensitivity {name}, {time.time() - t0:.0f}s", flush=True)
    report["d1b_sensitivity_null_draws_200"] = sens
    del cur

    # D1 DSR: published DSR pooled per-period Sharpes of 4 h, 24 h and 168 h.
    d1rows, groups = {}, {}
    for h in (4, 24, 168):
        grid = [v for v in d1_variants() if v[1] == h]
        ds, aux = build_dataset_audit(panel, h)
        predh, rows = run_grid(ds, panel.grid_ms, btc, grid, null_draws=1)
        for r in rows.values():
            r["_pred"] = predh
        if h != 24:
            livh = ~np.all(np.isnan(predh), axis=1)
            report[f"feature_exposure_h{h}"] = feature_exposure(ds, aux, livh)
            lk = eligibility_leak(ds, aux, panel, livh)
            lk.pop("examples")
            report[f"eligibility_leak_h{h}"] = lk
        report.setdefault("d1_gate7", {}).update(top_contributor_check(rows, ds, panel.symbols))
        d1rows.update(rows)
        groups[f"h{h}"] = [v[0] for v in grid]
        del ds, aux
        print(f"D1 h{h}, {time.time() - t0:.0f}s", flush=True)
    report["d1_reproduction_null_draws_1"] = strip(d1rows)
    report["d1_dsr"] = dsr_table(d1rows, 52, groups)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True, default=float) + "\n",
                        encoding="utf-8")
    print(f"TB-010-F audit -> {args.out} ({time.time() - t0:.0f}s)")
    print("DIAGNOSIS ONLY: NO LEDGER, NO ORDERS, NO KEYS, 2025+ SEALED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
