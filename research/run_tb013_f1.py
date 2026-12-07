"""TB-013-F1: run the pre-registered constant-mix study (single run).

Rules, gates and window are fixed in
docs/research/TB-013-F1-CONSTANT-MIX-PREREGISTRATION.md (D-043).
Reads the P4 1d public archives already collected (2025+ refused by the
reader), evaluates the main band rule and the monthly control against the
parked mix, BTC buy-and-hold and D4 sma50 BTC, runs the random-dates null
(gate 6), the 200 USDT verification (gate 7), the informative shuffled-path
null, the informative D-018 run and the correlations with BTC, D4 and the
archived H1, writes a JSON report and appends the trials to the research ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb013_f1.py `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb013-f1.json
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
import time

import numpy as np

from research.run_tb012_h1 import correlations, steps_for
from research.tb010.exposure import ExposureConfig
from research.tb010.exposure import target_weights as d4_targets
from research.tb012.h1 import SimConfig, membership, panel_from_series, signal_and_vol
from research.tb012.h1 import simulate as simulate_targets
from research.tb012.h1 import sharpe as h1_sharpe
from research.tb012.h1 import simulate_d018, target_weights
from research.tb012.h1 import summary as h1_summary
from research.tb013.f1 import (
    ASSETS, MixConfig, evaluate_gates, half_rr, random_dates_null, rebalancing_return,
    semester_rr, shuffled_paths_null, simulate_mix, summary,
)
from trader_binance.overfitting import deflated_sharpe, sharpe_stats
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)
from trader_binance.xs_data import load_universe, read_universe_manifest

FAMILY = "tb013_f1_constant_mix"
STUDY = "TB-013-F1"
START, END = date(2020, 1, 1), date(2024, 12, 31)
COSTS = {"base": (10.0, 5.0), "adverse": (20.0, 15.0), "severe": (40.0, 35.0)}
N_FLOOR = 89                  # pre-registration section 4
C1_RESERVED = 12              # D-039: C1 grid reserved in N until it is in the ledger
SEED = 20261207               # random-dates null (gate 6); recorded in the ledger
SHUFFLE_SEED = 20261208       # informative shuffled-path null
D4_ARCHIVED = {"variant": "btc_sma50_novol", "sharpe": 1.521829359652933,
               "max_drawdown": 0.5847134577666555}
D4_REPORT = Path("docs/research/data/TB-010-F-D4-report.json")
H1_REPORT = Path("docs/research/data/TB-012-H1-report.json")
H1_ARCHIVED_SHARPE = 1.2226691583517741
THIRD = 1 / 3
VARIANTS = {
    "f1_band25_third": ((("weights", "btc=1/3,eth=1/3,usdt=1/3"), ("rule", "band"),
                         ("band", "0.25"), ("role", "main"), ("null_seed", str(SEED))),
                        MixConfig()),
    "f1_monthly_third_control": ((("weights", "btc=1/3,eth=1/3,usdt=1/3"), ("rule", "monthly"),
                                  ("role", "control")),
                                 MixConfig(rule="monthly")),
}
SENSITIVITIES = {
    "f1_band15_third_sens": ((("weights", "btc=1/3,eth=1/3,usdt=1/3"), ("rule", "band"),
                              ("band", "0.15"), ("role", "sensitivity")),
                             MixConfig(band=0.15)),
    "f1_band40_third_sens": ((("weights", "btc=1/3,eth=1/3,usdt=1/3"), ("rule", "band"),
                              ("band", "0.40"), ("role", "sensitivity")),
                             MixConfig(band=0.40)),
    "f1_band25_404020_sens": ((("weights", "btc=0.4,eth=0.4,usdt=0.2"), ("rule", "band"),
                               ("band", "0.25"), ("role", "sensitivity")),
                              MixConfig(weights=(0.4, 0.4))),
}


def with_cost(cfg: MixConfig, name: str, **kw) -> MixConfig:
    fee, slip = COSTS[name]
    return replace(cfg, cost=(fee + slip) / 10_000, **kw)


def h1_main_returns(panel, first: int, last: int, steps) -> np.ndarray:
    """Archived H1 main (D-041/D-042) re-run on the same panel, for correlation only."""
    member, _ = membership(panel)
    btc = panel.col("BTCUSDT")
    live = np.flatnonzero(member[first - 1:last + 1].any(axis=0)
                          | (np.arange(len(panel.symbols)) == btc))
    sig, vol = signal_and_vol(panel, live.tolist())
    tg = target_weights(sig, vol, member, panel.close, 0.50, 20)
    return simulate_targets(panel, tg, first, last, SimConfig(), steps).returns


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--universe-manifest", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--null-draws", type=int, default=1000)
    p.add_argument("--sensitivities", action="store_true",
                   help="also run the 3 sensitivities (count in N, never chosen)")
    p.add_argument("--skip-h1-correlation", action="store_true",
                   help="do not re-run the archived H1 (correlation reported as missing)")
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
    cols = [panel.col(s) for s in ASSETS]
    opens, closes = panel.open[:, cols], panel.close[:, cols]
    days = panel.days
    mix_steps = (float(steps[cols[0]]), float(steps[cols[1]]))
    base_mix = MixConfig(steps=mix_steps)
    missing = int(np.isnan(closes[first:last + 1]).any(axis=1).sum())
    print(f"{STUDY}: {len(days)} days ({days[0]}..{days[-1]}), dataset {dataset[:12]}, "
          f"days without both candles in the window: {missing}")

    def run(cfg: MixConfig, cost: str, **kw):
        return simulate_mix(days, opens, closes, first, last, with_cost(cfg, cost, **kw))

    parked = {c: run(replace(base_mix, rule="none"), c) for c in COSTS}
    btc_hold = run(replace(base_mix, weights=(1.0, 0.0), rule="none"), "base")
    hs = summary(btc_hold)

    # D4 sma50 BTC on the same daily evaluator (benchmark; reported, not a stop rule).
    d4w = np.zeros(panel.close.shape)
    bc = panel.col("BTCUSDT")
    c = panel.close[:, [bc]].copy()
    idx = np.where(np.isnan(c[:, 0]), 0, np.arange(c.shape[0]))
    np.maximum.accumulate(idx, out=idx)
    c[:, 0] = c[idx, 0]
    d4w[:, [bc]] = d4_targets(c, ExposureConfig(sma_days=50, vol_target=0.0,
                                                assets=("BTCUSDT",)))
    d4 = simulate_targets(panel, d4w, first, last, SimConfig(rule="d4"), steps)
    d4s = {k: v for k, v in h1_summary(d4).items()
           if k in ("total_return", "sharpe", "max_drawdown", "trades")}
    print(f"  D4 sma50 BTC (daily evaluator): sharpe={d4s['sharpe']:.3f} "
          f"dd={d4s['max_drawdown']:.3f} (archived 1h {D4_ARCHIVED['sharpe']:.3f}/"
          f"{D4_ARCHIVED['max_drawdown']:.3f}; informative)")

    h1_ret = None
    if not args.skip_h1_correlation:
        h1_ret = h1_main_returns(panel, first, last, steps)
        print(f"  H1 main re-run: sharpe={h1_sharpe(h1_ret):.3f} (archived {H1_ARCHIVED_SHARPE:.3f})")

    report = {"study": STUDY, "family": FAMILY, "dataset_sha256": dataset,
              "window": [START.isoformat(), END.isoformat()], "assets": list(ASSETS),
              "dropped_candles_files": len(anomalies), "window_days_missing_a_candle": missing,
              "steps": dict(zip(ASSETS, mix_steps)),
              "benchmarks": {"parked_mix": {c: summary(r) for c, r in parked.items()},
                             "btc_hold": hs,
                             "d4_btc_sma50_daily": {"summary": d4s, "archived_1h": D4_ARCHIVED}}}

    todo = dict(VARIANTS)
    if args.sensitivities:
        todo.update(SENSITIVITIES)
    prior = read_trials(args.ledger)
    known = {r.variant_key for r in prior}
    new = sum(1 for v in todo if (FAMILY, v) not in known)
    c1_in_ledger = any(r.family.startswith("tb_res_003") or r.study == "TB-RES-003" for r in prior)
    n_total = max(N_FLOOR, count_variants(prior) + new + (0 if c1_in_ledger else C1_RESERVED))
    d4_archive = json.loads(D4_REPORT.read_text(encoding="utf-8"))
    h1_archive = json.loads(H1_REPORT.read_text(encoding="utf-8"))
    archived_sharpes = ([v["base"]["strategy"]["sharpe"] / math.sqrt(365)
                         for v in d4_archive["variants"]]
                        + [v["base"]["sharpe"] / math.sqrt(365) for v in h1_archive["variants"]])

    rows = {}
    for vid, (params, cfg) in todo.items():
        cfg = replace(cfg, steps=mix_steps)
        res = {c: run(cfg, c) for c in COSTS}
        pk = {c: parked[c] if cfg.weights == base_mix.weights
              else run(replace(cfg, rule="none"), c) for c in COSTS}
        row = {"variant_id": vid, "params": dict(params)}
        for name, r in res.items():
            row[name] = summary(r)
            row[name]["rebalancing_return"] = rebalancing_return(r, pk[name])
        b = res["base"]
        row["semester_rr_base"] = semester_rr(b, pk["base"])
        row["half_rr_base"] = half_rr(b, pk["base"])
        null = random_dates_null(days, opens, closes, first, last, with_cost(cfg, "base"),
                                 b.rebalances, args.null_draws, SEED)
        rr = row["base"]["rebalancing_return"]
        row["null_random_dates"] = {"rebalances": b.rebalances, "draws": int(null.size),
                                    "seed": SEED, "rr_main": rr,
                                    "p_value": float(np.mean(null >= rr)),
                                    "null_rr_p95": float(np.quantile(null, 0.95))}
        shuf = shuffled_paths_null(days, opens, closes, first, last, with_cost(cfg, "base"),
                                   args.null_draws, SHUFFLE_SEED)
        row["null_shuffled_paths_informative"] = {
            "draws": int(shuf.size), "seed": SHUFFLE_SEED, "mean_rr": float(shuf.mean()),
            "rr_p05_p50_p95": [float(x) for x in np.quantile(shuf, [0.05, 0.5, 0.95])],
            "share_ge_main": float(np.mean(shuf >= rr)), "used_by_gates": False}
        v200 = summary(run(cfg, "base", capital=200.0))
        row["verification_200_usdt"] = v200
        const = np.zeros(panel.close.shape)
        const[:, cols[0]], const[:, cols[1]] = cfg.weights
        r18, verdicts18 = simulate_d018(panel, const, first, last, SimConfig(), steps)
        row["d018_informative_base"] = {
            "summary": {k: v for k, v in h1_summary(r18).items()
                        if k in ("total_return", "sharpe", "max_drawdown", "mean_exposure",
                                 "trades")},
            "risk_decisions": verdicts18, "used_by_gates": False,
            "note": "D-018 platform semantics: entry from zero, no resize, so no rebalancing"}
        excess = b.returns - pk["base"].returns
        corr = {"btc_hold": correlations(b.returns, btc_hold.returns, btc_hold.returns),
                "d4_btc_sma50": correlations(b.returns, d4.returns, btc_hold.returns),
                "excess_vs_btc_hold": correlations(excess, btc_hold.returns, btc_hold.returns),
                "excess_vs_d4_btc_sma50": correlations(excess, d4.returns, btc_hold.returns)}
        if h1_ret is not None:
            corr["h1_archived"] = correlations(b.returns, h1_ret, btc_hold.returns)
            corr["excess_vs_h1_archived"] = correlations(excess, h1_ret, btc_hold.returns)
        else:
            corr["h1_archived"] = "not computed (--skip-h1-correlation)"
        row["correlation"] = corr
        row["_res"], row["_pk"], row["_v200"] = res, pk, v200
        row["_stats"] = sharpe_stats(np.log1p(b.returns).tolist())
        rows[vid] = row
        print(f"  {vid:26} sharpe={row['base']['sharpe']:.2f} "
              f"ret={row['base']['total_return']:+.2f} dd={row['base']['max_drawdown']:.2f} "
              f"RR={rr:+.3f} rebal={b.rebalances} p={row['null_random_dates']['p_value']:.3f}")

    trial_sharpes = archived_sharpes + [r["_stats"].sharpe for r in rows.values()]
    at = datetime.now(timezone.utc)
    report["n_total"] = n_total
    report["dsr_trial_sharpes"] = ("D4 archived 12 + H1 archived 2 (annual/sqrt(365)) "
                                   "+ F1 variants run here")
    report["variants"] = []
    for vid, r in rows.items():
        st = r.pop("_stats")
        res, pk, v200 = r.pop("_res"), r.pop("_pk"), r.pop("_v200")
        dsr = deflated_sharpe(st, trial_sharpes, n_total)
        gates = evaluate_gates(res, pk, hs, dsr, r["null_random_dates"]["p_value"], v200)
        role = dict(todo[vid][0])["role"]
        if role == "main":
            verdict = "PASSED_GATES" if all(gates.values()) else "REJECTED"
            outcome = (TrialOutcome.PASSED_GATES if verdict == "PASSED_GATES"
                       else TrialOutcome.REJECTED)
        else:
            verdict, outcome = f"{role.upper()}_NOT_A_CANDIDATE", TrialOutcome.ARCHIVED
        r.update({"deflated_sharpe": dsr, "gates": gates, "verdict": verdict})
        report["variants"].append(r)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, vid, todo[vid][0], dataset, STUDY, outcome,
                f"TB-013-F1 single pre-registered run; {verdict}"))
    report["runtime_seconds"] = round(time.time() - t0, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"N = {n_total}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r["gates"].items() if not ok]
        print(f"  {r['variant_id']:26} DSR={r['deflated_sharpe']:.2f} {r['verdict']} {failed}")
    print("NO ORDERS, NO KEYS, 2025+ SEALED; PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
