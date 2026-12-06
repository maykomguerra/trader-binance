"""TB-010-C: run the pre-registered D1 study (ridge cross-sectional prediction).

Grid, gates and data are fixed in docs/research/TB-010-C-D1-PREREGISTRATION.md.
Reads only the collected public files (2025+ refused by the readers), writes
a JSON report and appends every variant to the research ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb010_d1.py --data-dir C:\\TraderBinanceData\\tb010 `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb010-d1.json
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from research.tb010.evaluate import Config, evaluate, sharpe, summary, walk_forward_predictions
from research.tb010.features import build_dataset
from research.tb010.panel import load_panel
from trader_binance.overfitting import (
    deflated_sharpe, probability_of_backtest_overfitting, sharpe_stats,
)
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)

FAMILY = "tb010_d1_ridge_xs"
STUDY = "TB-010-C"
START_MS = 1_546_300_800_000  # 2019-01-01T00:00Z
HORIZONS = (4, 24, 168)
TOP_K = (3, 5)
FILTERS = (False, True)
STRESS = {"adverse": (20.0, 15.0), "severe": (40.0, 35.0)}


def variants():
    """(variant_id, horizon, Config kwargs, ledger params) of the D1 grid."""
    for h in HORIZONS:
        for k in TOP_K:
            for f in FILTERS:
                yield (f"h{h}_k{k}_{'btcfilter' if f else 'nofilter'}", h,
                       {"top_k": k, "market_filter": f},
                       (("horizon_h", str(h)), ("top_k", str(k)),
                        ("btc_filter", str(f).lower()), ("model", "ridge_a10")))


def weekly(res, grid_ms) -> dict[int, float]:
    """Sum of log returns per UTC week (common rows for PBO across horizons)."""
    days = grid_ms[res.times] // (7 * 86_400_000)
    out: dict[int, float] = {}
    for d, r in zip(days.tolist(), np.log1p(res.strategy).tolist()):
        out[d] = out.get(d, 0.0) + r
    return out


def trial_sharpes_by_horizon(rows: list[dict]) -> dict[int, list[float]]:
    """Per-period Sharpes are comparable only at the same frequency
    (TB-010-F C3): the DSR benchmark of a variant uses its horizon's trials."""
    out: dict[int, list[float]] = {}
    for r in rows:
        out.setdefault(r["_horizon"], []).append(r["_stats"].sharpe)
    return out


def top_contributor(res, ds) -> int:
    """Column with the largest sum of held weight x gross return."""
    live = np.isin(ds.times, res.times)
    return int(np.argmax((res.extra["weights"] * np.nan_to_num(ds.gross[live])).sum(axis=0)))


def main() -> int:
    return run_study(FAMILY, STUDY, list(variants()), __doc__)


def run_study(family: str, study: str, grid: list, doc: str) -> int:
    p = argparse.ArgumentParser(description=doc.splitlines()[0])
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-ledger", action="store_true", help="dry run: do not append trials")
    args = p.parse_args()

    panel = load_panel(args.data_dir, start_ms=START_MS)
    if panel.grid_ms[-1] >= 1_735_689_600_000:  # 2025-01-01
        raise SystemExit("BLOCKED: 2025+ data reached the panel (judge is sealed)")
    btc = panel.col("BTCUSDT")
    prior = read_trials(args.ledger)
    names = [v[0] for v in grid]
    n_total = count_variants(prior) + sum(
        1 for v in names if (family, v) not in {r.variant_key for r in prior})
    print(f"{study} {family}: {len(panel.symbols)} symbols, {panel.grid_ms.size} hours, "
          f"dataset {panel.dataset_sha256[:12]}, N = {n_total}")

    rows, per_day, datasets = [], {}, {}
    preds = {}
    for vid, h, kwargs, params in grid:
        if h not in datasets:
            datasets[h] = build_dataset(panel, h, top_n=30)
        ds = datasets[h]
        cfg = Config(**kwargs)
        if h not in preds:  # the model does not depend on portfolio construction
            preds[h] = walk_forward_predictions(ds, panel.grid_ms, cfg)
        pred = preds[h]
        base = evaluate(ds, panel.grid_ms, cfg, btc, pred)
        row = {"variant_id": vid, "horizon_h": h, "params": dict(params),
               "_params": params, "base": summary(base, panel.grid_ms)}
        for name, (fee, slip) in STRESS.items():
            res = evaluate(ds, panel.grid_ms, replace(cfg, fee_bps=fee, slippage_bps=slip,
                                                      null_draws=1), btc, pred)
            row[name] = {"total_return": float(np.prod(1 + res.strategy) - 1),
                         "sharpe": sharpe(res.strategy, res.periods_per_year)}
        # Gate 7: without the symbol that contributed most, measured on the
        # weights actually held (band, filter, vol target), TB-010-F C4.
        top_sym = top_contributor(base, ds)
        pred_wo = pred.copy()
        pred_wo[:, top_sym] = np.nan
        wo = evaluate(ds, panel.grid_ms, replace(cfg, null_draws=1), btc, pred_wo)
        row["without_top_symbol"] = {"symbol": panel.symbols[top_sym],
                                     "total_return": float(np.prod(1 + wo.strategy) - 1)}
        row["_stats"] = sharpe_stats(np.log1p(base.strategy).tolist())
        row["_horizon"] = h
        row["_trades"] = int((base.turnover > 0).sum())
        per_day[vid] = weekly(base, panel.grid_ms)
        rows.append(row)
        print(f"  {vid:26} sharpe={row['base']['strategy']['sharpe']:.2f} "
              f"btc={row['base']['btc_hold']['sharpe']:.2f} p={row['base']['null_p_value']:.3f}")

    common = sorted(set.intersection(*(set(d) for d in per_day.values())))
    matrix = tuple(tuple(per_day[v][d] for v in names) for d in common)
    pbo = probability_of_backtest_overfitting(matrix, 16).pbo
    trial_sharpes = trial_sharpes_by_horizon(rows)
    report = {"study": study, "family": family, "dataset_sha256": panel.dataset_sha256,
              "symbols": len(panel.symbols), "n_total": n_total, "pbo": pbo, "variants": []}
    at = datetime.now(timezone.utc)
    for r in rows:
        st = r.pop("_stats")
        trades = r.pop("_trades")
        params = r.pop("_params")
        horizon = r.pop("_horizon")
        b = r["base"]
        dsr = deflated_sharpe(st, trial_sharpes[horizon], n_total)
        years = b["by_year"]
        down = [y for y, v in years.items() if v["btc"] < 0]
        gates = {
            "1_positive_base_and_adverse": b["strategy"]["total_return"] > 0
            and r["adverse"]["total_return"] > 0,
            "2_sharpe_above_btc": b["strategy"]["sharpe"] > b["btc_hold"]["sharpe"],
            "3_dsr_095": dsr >= 0.95,
            "4_pbo_below_025": pbo < 0.25,
            "5_beats_random_null": b["null_p_value"] < 0.05,
            "6a_min_100_trades": trades >= 100,
            "6b_down_years_no_worse_than_btc": all(years[y]["strategy"] >= years[y]["btc"]
                                                   for y in down),
            "7_without_top_symbol_positive": r["without_top_symbol"]["total_return"] > 0,
        }
        verdict = "FINALIST_CANDIDATE" if all(gates.values()) else "REJECTED"
        r.update({"deflated_sharpe": dsr, "trades": trades, "gates": gates, "verdict": verdict})
        report["variants"].append(r)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, family, r["variant_id"], params, panel.dataset_sha256, study,
                TrialOutcome.PASSED_GATES if verdict != "REJECTED" else TrialOutcome.REJECTED,
                f"TB-010 finalist gates; {verdict}"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"PBO = {pbo:.2f}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r["gates"].items() if not ok]
        print(f"  {r['variant_id']:22} DSR={r['deflated_sharpe']:.2f} {r['verdict']} {failed}")
    print("NO ORDERS, NO KEYS, 2025+ SEALED; PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
