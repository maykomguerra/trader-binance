"""TB-012-H1: run the pre-registered multi-coin trend study (single run).

Rules, gates and window are fixed in
docs/research/TB-012-H1-MULTI-COIN-TREND-PREREGISTRATION.md (D-041).
Reads the P4 1d public archives already collected (2025+ refused by the
reader), reproduces D4 first (gate 7 stop rule), then evaluates the main
configuration and the BTC-only control (gates WITHOUT the D-018 RiskEngine;
the same targets through D-018 are reported apart, Owner decision 2026-12-06), writes a JSON report and appends
both trials to the research ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb012_h1.py `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb012-h1.json
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
import time

import numpy as np

from research.tb010.exposure import ExposureConfig
from research.tb010.exposure import target_weights as d4_targets
from research.tb012.h1 import (
    DailyPanel, SimConfig, membership, panel_from_series, shifted_null,
    signal_and_vol, simulate, simulate_d018, summary, target_weights,
)
from trader_binance.overfitting import deflated_sharpe, sharpe_stats
from trader_binance.paper_broker import load_declared_filters
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)
from trader_binance.xs_data import load_universe, read_universe_manifest

FAMILY = "tb012_h1_trend"
STUDY = "TB-012-H1"
START, END = date(2020, 1, 1), date(2024, 12, 31)
VOL_TARGET = 0.50
COSTS = {"base": (10.0, 5.0), "adverse": (20.0, 15.0), "severe": (40.0, 35.0)}
N_FLOOR = 87                  # pre-registration section 4
C1_RESERVED = 12              # D-039: C1 grid reserved in N, not yet in the ledger
D4_ARCHIVED = {"sharpe": 1.4932099459247288, "max_drawdown": 0.4873998558061384}
D4_TOL = {"sharpe": 0.05, "max_drawdown": 0.02}
D4_REPORT = Path("docs/research/data/TB-010-F-D4-report.json")
FILTERS = Path("config/binance_spot_filters_declared.json")
SEED = 20261206
VARIANTS = {
    "h1_top20_vol50": (("universe", "top20_median_qvol_monthly"),
                       ("horizons", "5,10,20,30,60,90,150,250,360"),
                       ("vol_target", "0.5"), ("vol_days", "90"),
                       ("rebalance", "rel_20pct"), ("role", "main")),
    "h1_btc_control_vol50": (("universe", "BTCUSDT"),
                             ("horizons", "5,10,20,30,60,90,150,250,360"),
                             ("vol_target", "0.5"), ("vol_days", "90"),
                             ("rebalance", "rel_20pct"), ("role", "control")),
}


def cost_cfg(name: str, **kw) -> SimConfig:
    fee, slip = COSTS[name]
    return SimConfig(cost=(fee + slip) / 10_000, **kw)


def steps_for(panel: DailyPanel) -> np.ndarray:
    """Declared LOT_SIZE step for BTC/ETH (TB-011-C file); 0.00001 otherwise
    (TB-011-A default). Minimum notional 5 USDT for every symbol."""
    declared = load_declared_filters(FILTERS)
    steps = np.full(len(panel.symbols), 1e-5)
    for s in ("BTCUSDT", "ETHUSDT"):
        if s in panel.symbols:
            steps[panel.col(s)] = float(declared.symbols[s].lot.step_size)
    return steps


def d4_target_matrix(panel: DailyPanel) -> np.ndarray:
    """D4 'BTC+ETH, SMA 50, vol 50%' targets per row (decision at that close)."""
    cols = [panel.col("BTCUSDT"), panel.col("ETHUSDT")]
    close = panel.close[:, cols].copy()
    for j in range(2):  # forward fill isolated missing days, as D4 did for hours
        c = close[:, j]
        idx = np.where(np.isnan(c), 0, np.arange(c.size))
        np.maximum.accumulate(idx, out=idx)
        close[:, j] = c[idx]
    w = d4_targets(close, ExposureConfig(sma_days=50, vol_target=0.5,
                                         assets=("BTCUSDT", "ETHUSDT")))
    out = np.zeros(panel.close.shape)
    out[:, cols] = w
    return out


def correlations(a: np.ndarray, b: np.ndarray, btc: np.ndarray) -> dict:
    worst = btc <= np.quantile(btc, 0.10)
    return {"all_days": float(np.corrcoef(a, b)[0, 1]),
            "btc_worst_10pct_days": float(np.corrcoef(a[worst], b[worst])[0, 1])}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--universe-manifest", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--null-draws", type=int, default=1000)
    p.add_argument("--no-ledger", action="store_true", help="dry run: do not append trials")
    args = p.parse_args()
    t0 = time.time()

    anomalies: dict = {}
    series, dataset = load_universe(args.data_dir, read_universe_manifest(args.universe_manifest),
                                    anomalies)
    panel = panel_from_series(series, dataset)
    if panel.days[-1] >= date(2025, 1, 1):
        raise SystemExit("BLOCKED: 2025+ data reached the panel (judge is sealed, D-036)")
    first, last = panel.row(START), panel.row(END)
    steps = steps_for(panel)
    btc = panel.col("BTCUSDT")
    print(f"{STUDY}: {len(panel.symbols)} symbols, {len(panel.days)} days "
          f"({panel.days[0]}..{panel.days[-1]}), dataset {dataset[:12]}")

    # Benchmarks first; D4 reproduction is a stop rule (gate 7).
    d4 = simulate(panel, d4_target_matrix(panel), first, last, cost_cfg("base", rule="d4"), steps)
    d4s = summary(d4)
    diverged = {k: abs(d4s[k] - D4_ARCHIVED[k]) for k in D4_TOL}
    d4_ok = all(diverged[k] <= D4_TOL[k] for k in D4_TOL)
    print(f"  D4 reproduced: sharpe={d4s['sharpe']:.3f} dd={d4s['max_drawdown']:.3f} "
          f"(archived 1.493 / 0.487) -> {'OK' if d4_ok else 'DIVERGENT'}")
    report = {"study": STUDY, "family": FAMILY, "dataset_sha256": dataset,
              "window": [START.isoformat(), END.isoformat()], "vol_target": VOL_TARGET,
              "dropped_candles_files": len(anomalies),
              "d4_reproduction": {"summary": d4s, "archived": D4_ARCHIVED,
                                  "abs_diff": diverged, "within_tolerance": d4_ok}}
    if not d4_ok:
        report["verdict"] = "STOPPED_D4_REPRODUCTION_DIVERGENT"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("STOPPED: D4 reproduction outside tolerance; H1 was NOT evaluated, no ledger entry")
        return 2

    member, chosen = membership(panel)
    live_cols = np.flatnonzero(member[first - 1:last + 1].any(axis=0) | (np.arange(
        len(panel.symbols)) == btc))
    sig, vol = signal_and_vol(panel, live_cols.tolist())
    targets = {
        "h1_top20_vol50": target_weights(sig, vol, member, panel.close, VOL_TARGET, 20),
    }
    only_btc = np.zeros_like(member)
    only_btc[:, btc] = True
    targets["h1_btc_control_vol50"] = target_weights(sig, vol, only_btc, panel.close,
                                                     VOL_TARGET, 1)
    bh = np.zeros(panel.close.shape)
    bh[:, btc] = 1.0
    btc_hold = simulate(panel, bh, first, last, cost_cfg("base"), steps)
    ew = simulate(panel, member.astype(float) / 20, first, last,
                  cost_cfg("base", rule="monthly"), steps)
    hs, es = summary(btc_hold), summary(ew)
    report["benchmarks"] = {"btc_hold": hs, "equal_weight_top20_monthly": es, "d4": d4s}
    report["universe_by_month"] = {m: list(v) for m, v in chosen.items()
                                   if START.isoformat()[:7] <= m <= END.isoformat()[:7]}

    prior = read_trials(args.ledger)
    known = {r.variant_key for r in prior}
    new = sum(1 for v in VARIANTS if (FAMILY, v) not in known)
    c1_in_ledger = any(r.family.startswith("tb_res_003") or r.study == "TB-RES-003" for r in prior)
    n_total = max(N_FLOOR, count_variants(prior) + new + (0 if c1_in_ledger else C1_RESERVED))
    d4_archive = json.loads(D4_REPORT.read_text(encoding="utf-8"))
    d4_trial_sharpes = [v["base"]["strategy"]["sharpe"] / math.sqrt(365)
                        for v in d4_archive["variants"]]

    rows = {}
    for vid, tg in targets.items():
        row = {"variant_id": vid, "params": dict(VARIANTS[vid])}
        runs = {name: simulate(panel, tg, first, last, cost_cfg(name), steps) for name in COSTS}
        for name, res in runs.items():
            row[name] = summary(res)
        base = runs["base"]
        row["pnl_by_symbol_base"] = dict(sorted(base.pnl_by_symbol.items(),
                                                key=lambda kv: -kv[1]))
        gross, null = shifted_null(panel, tg, first, last, cost_cfg("base"), args.null_draws,
                                   SEED, steps)
        row["null"] = {"gross_sharpe": gross, "draws": int(null.size),
                       "p_value": float((np.sum(null >= gross) + 1) / (null.size + 1)),
                       "null_sharpe_p95": float(np.quantile(null, 0.95))}
        v200 = simulate(panel, tg, first, last, cost_cfg("base", capital=200.0), steps)
        row["verification_200_usdt"] = summary(v200)
        # Owner decision 2026-12-06: the D-018 RiskEngine run is informative only.
        r18, verdicts18 = simulate_d018(panel, tg, first, last, cost_cfg("base"), steps)
        row["d018_informative_base"] = {"summary": summary(r18), "risk_decisions": verdicts18,
                                        "used_by_gates": False}
        row["correlation"] = {
            "btc_hold": correlations(base.returns, btc_hold.returns, btc_hold.returns),
            "d4": correlations(base.returns, d4.returns, btc_hold.returns)}
        row["_stats"] = sharpe_stats(np.log1p(base.returns).tolist())
        rows[vid] = row
        b = row["base"]
        print(f"  {vid:22} sharpe={b['sharpe']:.2f} ret={b['total_return']:+.2f} "
              f"dd={b['max_drawdown']:.2f} trades={b['trades']} p={row['null']['p_value']:.3f}")

    trial_sharpes = d4_trial_sharpes + [r["_stats"].sharpe for r in rows.values()]
    at = datetime.now(timezone.utc)
    report["n_total"] = n_total
    report["dsr_trial_sharpes"] = "D4 archived 12 (annual/sqrt(365)) + H1 main + control"
    report["variants"] = []
    for vid, r in rows.items():
        st = r.pop("_stats")
        b, adv, sev = r["base"], r["adverse"], r["severe"]
        dsr = deflated_sharpe(st, trial_sharpes, n_total)
        profit = b["total_return"] * 10_000.0
        top_share = (max(r["pnl_by_symbol_base"].values()) / profit) if profit > 0 else math.inf
        down = [y for y, v in hs["by_year"].items() if v < 0]
        sem = b["by_semester"]
        gates = {
            "1_positive_all_costs_and_severe_sharpe": b["total_return"] > 0
            and adv["total_return"] > 0 and sev["total_return"] > 0 and sev["sharpe"] > 0,
            "2_dd_le_60pct_btc_and_return_ge_50pct_btc":
                b["max_drawdown"] <= 0.6 * hs["max_drawdown"]
                and b["total_return"] >= 0.5 * hs["total_return"],
            "3_dsr_095": dsr >= 0.95,
            "4_beats_shifted_null": r["null"]["p_value"] < 0.05,
            "5_positive_6_of_10_semesters": sum(1 for x in sem.values() if x > 0) >= 6,
            "6_no_coin_over_30pct_and_down_years_not_worse_than_btc":
                top_share <= 0.30 and all(b["by_year"][y] >= hs["by_year"][y] for y in down),
            "7_beats_d4_drawdown_and_sharpe": b["max_drawdown"] < d4s["max_drawdown"]
            and b["sharpe"] > d4s["sharpe"],
            "8_min_100_trades": b["trades"] >= 100,
        }
        role = dict(VARIANTS[vid])["role"]
        if role == "main":
            verdict = "PASSED_GATES" if all(gates.values()) else "REJECTED"
            outcome = TrialOutcome.PASSED_GATES if verdict == "PASSED_GATES" else TrialOutcome.REJECTED
        else:
            verdict, outcome = "CONTROL_NOT_A_CANDIDATE", TrialOutcome.ARCHIVED
        r.update({"deflated_sharpe": dsr, "top_coin_profit_share": top_share,
                  "btc_down_years": down, "gates": gates, "verdict": verdict})
        report["variants"].append(r)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, vid, VARIANTS[vid], dataset, STUDY, outcome,
                f"TB-012-H1 single pre-registered run; {verdict}"))
    report["runtime_seconds"] = round(time.time() - t0, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"N = {n_total}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r["gates"].items() if not ok]
        print(f"  {r['variant_id']:22} DSR={r['deflated_sharpe']:.2f} {r['verdict']} {failed}")
    print("NO ORDERS, NO KEYS, 2025+ SEALED; PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
