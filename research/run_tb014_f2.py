"""TB-014-F2: run the pre-registered funding-brake study (single run).

Rules, gates and window are fixed in
docs/research/TB-014-F2-FUNDING-BRAKE-PREREGISTRATION.md (D-050).
Reads the P4 1d public archives (BTCUSDT Spot candles) and the TB-010-A
USD-M BTCUSDT funding archives already collected (2025+ refused by both
readers), evaluates the main (BTC hold x brake) and the control (D4 sma50 BTC
x brake) against BTC buy-and-hold and D4 without brake, runs White's Reality
Check (gate 4), the shifted-episodes null (gate 5), the 200 USDT verification
(gate 7), the informative D-018 run, RAS and correlations, writes a JSON
report and appends the trials to the research ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb014_f2.py `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d `
    --funding-dir C:\\TraderBinanceData `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb014-f2.json

``--funding-dir`` is the folder that holds ``um_funding/BTCUSDT/*.zip``.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
import math
from pathlib import Path
import time

import numpy as np

from research.multiplicity import ras_sharpe, whites_reality_check
from research.run_tb012_h1 import correlations, steps_for
from research.tb010.exposure import ExposureConfig
from research.tb010.exposure import target_weights as d4_targets
from research.tb010.panel import _load_funding
from research.tb012.h1 import (
    DailyPanel, SimConfig, panel_from_series, simulate, simulate_d018, summary,
)
from research.tb014.f2 import (
    GateInputs, braked, brake_states, episode_table, episodes, evaluate_gates, f7_signal,
    half_sharpes, main_targets, rolling_threshold, shifted_null, window_states,
)
from trader_binance.overfitting import deflated_sharpe, sharpe_stats
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)
from trader_binance.xs_data import load_universe, read_universe_manifest

FAMILY = "tb014_f2_funding_brake"
STUDY = "TB-014-F2"
START, END = date(2020, 1, 1), date(2024, 12, 31)
COSTS = {"base": (10.0, 5.0), "adverse": (20.0, 15.0), "severe": (40.0, 35.0)}
N_FLOOR = 91                  # pre-registration section 4
NULL_SEED = 20261209          # gate 5
RC_SEED = 20261210            # gate 4
RC_DRAWS = 2000
RC_BLOCK = 20.0
D4_REPORT = Path("docs/research/data/TB-010-F-D4-report.json")
H1_REPORT = Path("docs/research/data/TB-012-H1-report.json")
F1_REPORT = Path("docs/research/data/TB-013-F1-report-summary.json")
VARIANTS = {
    "f2_btc_hold_brake_p90": (("base", "btc_hold"), ("signal", "funding_7d_annualized"),
                              ("threshold", "p90_prior_365_min_90"), ("role", "main"),
                              ("null_seed", str(NULL_SEED)), ("rc_seed", str(RC_SEED))),
    "f2_d4_sma50_brake_p90_control": (("base", "d4_btc_sma50_novol"),
                                      ("signal", "funding_7d_annualized"),
                                      ("threshold", "p90_prior_365_min_90"),
                                      ("role", "control")),
}


def cost_cfg(name: str, **kw) -> SimConfig:
    fee, slip = COSTS[name]
    return SimConfig(cost=(fee + slip) / 10_000, **kw)


def d4_btc_targets(panel: DailyPanel) -> np.ndarray:
    """D4 'BTC, SMA 50, no vol target' targets per row (decision at that close)."""
    bc = panel.col("BTCUSDT")
    c = panel.close[:, [bc]].copy()
    idx = np.where(np.isnan(c[:, 0]), 0, np.arange(c.shape[0]))
    np.maximum.accumulate(idx, out=idx)
    c[:, 0] = c[idx, 0]
    w = np.zeros(panel.close.shape)
    w[:, [bc]] = d4_targets(c, ExposureConfig(sma_days=50, vol_target=0.0,
                                              assets=("BTCUSDT",)))
    return w


def _short(s: dict) -> dict:
    return {k: v for k, v in s.items()
            if k in ("total_return", "sharpe", "max_drawdown", "mean_exposure", "trades",
                     "refused_min_notional")}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--universe-manifest", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--funding-dir", type=Path, required=True)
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
    fm, fr, fdigest = _load_funding(args.funding_dir, "BTCUSDT")
    if not fm.size:
        raise SystemExit("BLOCKED: no BTCUSDT funding archives under --funding-dir/um_funding")
    first, last = panel.row(START), panel.row(END)
    steps = steps_for(panel)
    bc = panel.col("BTCUSDT")

    f7 = f7_signal(panel.days, fm, fr)
    p90 = rolling_threshold(f7)
    brake = brake_states(f7, p90)
    seg = window_states(brake, first, last)
    eps = episodes(seg)
    print(f"{STUDY}: {len(panel.days)} days ({panel.days[0]}..{panel.days[-1]}), dataset "
          f"{dataset[:12]}, funding {fm.size} records, digest {fdigest[:12]}; "
          f"brake on {int(seg.sum())}/{seg.size} days, {len(eps)} episodes")

    bh = np.zeros(panel.close.shape)
    bh[:, bc] = 1.0
    btc_hold = simulate(panel, bh, first, last, cost_cfg("base"), steps)
    d4w = d4_btc_targets(panel)
    d4 = simulate(panel, d4w, first, last, cost_cfg("base", rule="d4"), steps)
    hs, d4s = summary(btc_hold), summary(d4)
    targets = {"f2_btc_hold_brake_p90": (main_targets(panel, brake), "h1"),
               "f2_d4_sma50_brake_p90_control": (braked(d4w, brake), "d4")}

    report = {"study": STUDY, "family": FAMILY, "dataset_sha256": dataset,
              "funding_digest": fdigest, "funding_records": int(fm.size),
              "window": [START.isoformat(), END.isoformat()],
              "dropped_candles_files": len(anomalies),
              "brake": {"days_on": int(seg.sum()), "days": int(seg.size),
                        "threshold_defined_from": next(
                            (panel.days[i].isoformat() for i in range(len(p90))
                             if not np.isnan(p90[i])), None),
                        "episodes": episode_table(panel, brake, first, last)},
              "benchmarks": {"btc_hold": hs, "d4_btc_sma50_no_brake": d4s}}

    prior = read_trials(args.ledger)
    known = {r.variant_key for r in prior}
    new = sum(1 for v in VARIANTS if (FAMILY, v) not in known)
    n_total = max(N_FLOOR, count_variants(prior) + new)
    d4_archive = json.loads(D4_REPORT.read_text(encoding="utf-8"))
    h1_archive = json.loads(H1_REPORT.read_text(encoding="utf-8"))
    f1_archive = json.loads(F1_REPORT.read_text(encoding="utf-8"))
    archived_sharpes = ([v["base"]["strategy"]["sharpe"] / math.sqrt(365)
                         for v in d4_archive["variants"]]
                        + [v["base"]["sharpe"] / math.sqrt(365) for v in h1_archive["variants"]]
                        + [v["base"]["sharpe"] / math.sqrt(365)
                           for v in f1_archive["variants"].values()])

    rows, runs = {}, {}
    for vid, (tg, rule) in targets.items():
        res = {c: simulate(panel, tg, first, last, cost_cfg(c, rule=rule), steps) for c in COSTS}
        runs[vid] = res
        row = {"variant_id": vid, "params": dict(VARIANTS[vid])}
        for name, r in res.items():
            row[name] = summary(r)
        b = res["base"]
        row["half_sharpe_base"] = half_sharpes(b.days, b.returns)
        v200 = summary(simulate(panel, tg, first, last, cost_cfg("base", rule=rule,
                                                                 capital=200.0), steps))
        row["verification_200_usdt"] = v200
        r18, verdicts18 = simulate_d018(panel, tg, first, last, cost_cfg("base"), steps)
        row["d018_informative_base"] = {"summary": _short(summary(r18)),
                                        "risk_decisions": verdicts18, "used_by_gates": False}
        row["correlation"] = {"btc_hold": correlations(b.returns, btc_hold.returns,
                                                       btc_hold.returns),
                              "d4_btc_sma50": correlations(b.returns, d4.returns,
                                                           btc_hold.returns)}
        row["_stats"] = sharpe_stats(np.log1p(b.returns).tolist())
        rows[vid] = row
        print(f"  {vid:32} sharpe={row['base']['sharpe']:.2f} "
              f"ret={row['base']['total_return']:+.2f} dd={row['base']['max_drawdown']:.2f} "
              f"trades={row['base']['trades']}")

    main_id, ctrl_id = list(VARIANTS)
    mret = runs[main_id]["base"].returns
    cret = runs[ctrl_id]["base"].returns
    rc = whites_reality_check(np.column_stack([mret, cret]), btc_hold.returns, draws=RC_DRAWS,
                              mean_block=RC_BLOCK, seed=RC_SEED)
    report["reality_check"] = {"variants": [main_id, ctrl_id], "benchmark": "btc_hold",
                               "statistic": rc.statistic, "best_index": rc.best_index,
                               "p_value": rc.p_value, "null_p95": rc.null_p95,
                               "draws": rc.draws, "mean_block": rc.mean_block, "seed": RC_SEED}
    ras = ras_sharpe(np.column_stack([mret, cret]))
    report["ras_informative"] = {k: (v.tolist() if isinstance(v, np.ndarray) else v)
                                 for k, v in vars(ras).items()}
    actual, null = shifted_null(panel, brake, first, last, cost_cfg("base"), args.null_draws,
                                NULL_SEED, steps)
    null_p = float(np.mean(null >= actual))
    report["null_shifted_episodes"] = {"draws": int(null.size), "seed": NULL_SEED,
                                       "sharpe_main": actual, "p_value": null_p,
                                       "null_sharpe_p95": float(np.quantile(null, 0.95))}
    report["control_vs_d4_no_brake"] = {"control": _short(rows[ctrl_id]["base"]),
                                        "d4_no_brake": _short(d4s)}
    report["btc_return_on_brake_days"] = float(np.prod(
        1 + btc_hold.returns[seg]) - 1) if seg.any() else 0.0

    trial_sharpes = archived_sharpes + [r["_stats"].sharpe for r in rows.values()]
    at = datetime.now(timezone.utc)
    report["n_total"] = n_total
    report["dsr_trial_sharpes"] = ("D4 archived 12 + H1 archived 2 + F1 archived 2 "
                                   "(annual/sqrt(365)) + F2 variants run here")
    report["variants"] = []
    for vid, r in rows.items():
        st = r.pop("_stats")
        dsr = deflated_sharpe(st, trial_sharpes, n_total)
        role = dict(VARIANTS[vid])["role"]
        r["deflated_sharpe"] = dsr
        if role == "main":
            gates = evaluate_gates(GateInputs(
                r["base"], r["severe"], hs, dsr, rc.p_value, rc.best_index, null_p,
                len(eps), r["half_sharpe_base"], half_sharpes(btc_hold.days, btc_hold.returns),
                r["verification_200_usdt"]["refused_min_notional"]))
            verdict = "PASSED_GATES" if all(gates.values()) else "REJECTED"
            outcome = (TrialOutcome.PASSED_GATES if verdict == "PASSED_GATES"
                       else TrialOutcome.REJECTED)
            r["gates"] = gates
        else:
            verdict, outcome = "CONTROL_NOT_A_CANDIDATE", TrialOutcome.ARCHIVED
        r["verdict"] = verdict
        report["variants"].append(r)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, vid, VARIANTS[vid], dataset, STUDY, outcome,
                f"TB-014-F2 single pre-registered run; {verdict}"))
    report["runtime_seconds"] = round(time.time() - t0, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True, default=str) + "\n",
                        encoding="utf-8")
    print(f"N = {n_total}; RC p={rc.p_value:.3f} best={rc.best_index}; "
          f"shifted null p={null_p:.3f}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r.get("gates", {}).items() if not ok]
        print(f"  {r['variant_id']:32} DSR={r['deflated_sharpe']:.2f} {r['verdict']} {failed}")
    print("NO ORDERS, NO KEYS, 2025+ SEALED; PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
