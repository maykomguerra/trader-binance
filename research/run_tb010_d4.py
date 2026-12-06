"""TB-010-F: run the pre-registered D4 study (exposure manager BTC/ETH/cash).

Grid, gates and data are fixed in docs/research/TB-010-F-D4-PREREGISTRATION.md.
Reads only BTCUSDT and ETHUSDT from the collected public files (2025+ refused
by the readers), writes a JSON report and appends every variant to the ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb010_d4.py --data-dir C:\\TraderBinanceData\\tb010 `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb010-d4.json
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np

from research.run_tb010_d1 import START_MS, STRESS, weekly
from research.tb010.evaluate import sharpe, summary
from research.tb010.exposure import ExposureConfig, PERIODS_PER_YEAR, evaluate_exposure
from research.tb010.panel import load_panel
from trader_binance.overfitting import (
    deflated_sharpe, probability_of_backtest_overfitting, sharpe_stats,
)
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)

FAMILY = "tb010_d4_exposure"
STUDY = "TB-010-F"
TEST_FROM_MS = 1_577_836_800_000  # 2020-01-01T00:00Z (2019 = warm-up)
SMA_DAYS = (50, 100, 200)
VOL_TARGETS = (0.0, 0.5)
ASSETS = {"btc": ("BTCUSDT",), "btceth": ("BTCUSDT", "ETHUSDT")}


def variants():
    for name, assets in ASSETS.items():
        for n in SMA_DAYS:
            for v in VOL_TARGETS:
                vid = f"{name}_sma{n}_{'vol' + str(int(v * 100)) if v else 'novol'}"
                yield vid, ExposureConfig(sma_days=n, vol_target=v, assets=assets), (
                    ("assets", "+".join(assets)), ("sma_days", str(n)),
                    ("vol_target", str(v)), ("min_trade", "0.05"))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-ledger", action="store_true", help="dry run: do not append trials")
    args = p.parse_args()

    panel = load_panel(args.data_dir, symbols=["BTCUSDT", "ETHUSDT"], start_ms=START_MS)
    if panel.grid_ms[-1] >= 1_735_689_600_000:  # 2025-01-01
        raise SystemExit("BLOCKED: 2025+ data reached the panel (judge is sealed)")
    grid = list(variants())
    prior = read_trials(args.ledger)
    n_total = count_variants(prior) + sum(
        1 for v, _, _ in grid if (FAMILY, v) not in {r.variant_key for r in prior})
    print(f"{STUDY} {FAMILY}: {panel.grid_ms.size} hours, dataset "
          f"{panel.dataset_sha256[:12]}, N = {n_total}")

    rows, per_week = [], {}
    for vid, cfg, params in grid:
        base, trades = evaluate_exposure(panel, cfg, TEST_FROM_MS)
        row = {"variant_id": vid, "params": dict(params), "_params": params,
               "base": summary(base, panel.grid_ms), "trades": trades}
        for name, (fee, slip) in STRESS.items():
            res, _ = evaluate_exposure(panel, replace(cfg, fee_bps=fee, slippage_bps=slip,
                                                      null_draws=1), TEST_FROM_MS)
            row[name] = {"total_return": float(np.prod(1 + res.strategy) - 1),
                         "sharpe": sharpe(res.strategy, PERIODS_PER_YEAR)}
        # Gate 7: the same rule on the asset that is NOT the top contributor
        # (ETH for the BTC-only sleeve; the weaker sleeve for BTC+ETH).
        other = ("ETHUSDT",) if cfg.assets == ("BTCUSDT",) else None
        if other is None:
            alone = {a: evaluate_exposure(panel, replace(cfg, assets=(a,), null_draws=1),
                                          TEST_FROM_MS)[0] for a in cfg.assets}
            gains = {a: float(np.prod(1 + r.strategy) - 1) for a, r in alone.items()}
            other = (min(gains, key=gains.get),)
        wo, _ = evaluate_exposure(panel, replace(cfg, assets=other, null_draws=1), TEST_FROM_MS)
        row["without_top_symbol"] = {"symbol": other[0],
                                     "total_return": float(np.prod(1 + wo.strategy) - 1)}
        row["_stats"] = sharpe_stats(np.log1p(base.strategy).tolist())
        per_week[vid] = weekly(base, panel.grid_ms)
        rows.append(row)
        b = row["base"]
        print(f"  {vid:20} sharpe={b['strategy']['sharpe']:.2f} "
              f"ret={b['strategy']['total_return']:+.2f} dd={b['strategy']['max_drawdown']:.2f} "
              f"btc ret={b['btc_hold']['total_return']:+.2f} dd={b['btc_hold']['max_drawdown']:.2f} "
              f"p={b['null_p_value']:.3f} trades={trades}")

    names = [v for v, _, _ in grid]
    common = sorted(set.intersection(*(set(d) for d in per_week.values())))
    matrix = tuple(tuple(per_week[v][d] for v in names) for d in common)
    pbo = probability_of_backtest_overfitting(matrix, 16).pbo
    trial_sharpes = [r["_stats"].sharpe for r in rows]
    report = {"study": STUDY, "family": FAMILY, "dataset_sha256": panel.dataset_sha256,
              "n_total": n_total, "pbo": pbo, "test_from": "2020-01-01", "variants": []}
    at = datetime.now(timezone.utc)
    for r in rows:
        st = r.pop("_stats")
        params = r.pop("_params")
        b = r["base"]
        s, h = b["strategy"], b["btc_hold"]
        dsr = deflated_sharpe(st, trial_sharpes, n_total)
        years = b["by_year"]
        down = [y for y, v in years.items() if v["btc"] < 0]
        gates = {
            "1_positive_base_and_adverse": s["total_return"] > 0
            and r["adverse"]["total_return"] > 0,
            "2_d4_drawdown_le_60pct_btc_and_return_ge_50pct_btc":
                s["max_drawdown"] <= 0.6 * h["max_drawdown"]
                and s["total_return"] >= 0.5 * h["total_return"],
            "3_dsr_095": dsr >= 0.95,
            "4_pbo_below_025": pbo < 0.25,
            "5_beats_random_null": b["null_p_value"] < 0.05,
            "6a_min_100_trades": r["trades"] >= 100,
            "6b_down_years_no_worse_than_btc": all(years[y]["strategy"] >= years[y]["btc"]
                                                   for y in down),
            "7_without_top_symbol_positive": r["without_top_symbol"]["total_return"] > 0,
        }
        verdict = "FINALIST_CANDIDATE" if all(gates.values()) else "REJECTED"
        r.update({"deflated_sharpe": dsr, "gates": gates, "verdict": verdict})
        report["variants"].append(r)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, r["variant_id"], params, panel.dataset_sha256, STUDY,
                TrialOutcome.PASSED_GATES if verdict != "REJECTED" else TrialOutcome.REJECTED,
                f"TB-010 finalist gates; {verdict}"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"PBO = {pbo:.2f}; N = {n_total}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r["gates"].items() if not ok]
        print(f"  {r['variant_id']:20} DSR={r['deflated_sharpe']:.2f} {r['verdict']} {failed}")
    print("NO ORDERS, NO KEYS, 2025+ SEALED; PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
