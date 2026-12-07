"""TB-RES-003 POST-HOC diagnostics (D-047): never changes a C1 verdict.

The C1 study already ran once under its pre-registration (D-039); its gates
and verdicts stand. This script only adds, clearly labelled as post hoc:

1. Cost breakeven per variant (price only vs price + funding), read from the
   archived JSON report. No data, no simulation.
2. With --data-dir: the 12 base-cost runs are re-simulated with the frozen
   C1 code and must reproduce the archived Sharpe; then White's Reality Check
   against 4% a.a. and the Rademacher Anti-Serum on the 12 daily series.
   Nothing is appended to the research ledger (a reproduction is not a trial).

  $env:PYTHONPATH = "src;."
  python research/posthoc_tb_res003.py --report docs/research/data/TB-RES-003-report.json `
    --out docs/research/data/TB-RES-003-posthoc.json [--data-dir C:\\TraderBinanceData\\tb010]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from research.breakeven import breakeven_from_decomposition
from research.multiplicity import ras_sharpe, whites_reality_check

CASH_REF_ANNUAL = 0.04
CAPITAL = 10_000.0
SEED = 20261207
RC_DRAWS = 2000
RAS_DRAWS = 10_000
SHARPE_TOL = 1e-6


def breakeven_table(report: dict) -> dict:
    out = {}
    for v in report["variants"]:
        out[v["variant_id"]] = {
            "verdict_c1": v["verdict"],
            **breakeven_from_decomposition(v["decomposition"], CAPITAL, v["base"]["days"],
                                           CASH_REF_ANNUAL)}
    return out


def rerun_series(data_dir: Path, report: dict) -> tuple[list[str], np.ndarray, dict]:
    from research.run_tb_res003 import variants
    from research.tb_res003.carry import (
        CarryConfig, build_signals, hold_mask, load_market, metrics, simulate, with_costs,
    )
    market = load_market(data_dir)
    if market.dataset_sha256 != report["dataset_sha256"]:
        raise SystemExit("STOPPED: dataset differs from the archived C1 run")
    sig = build_signals(market, CarryConfig(universe=None))
    archived = {v["variant_id"]: v["base"]["sharpe"] for v in report["variants"]}
    names, cols, check = [], [], {}
    for vid, _u, _e, _lev, cfg, _p in variants():
        res = simulate(market, with_costs(cfg, "base"), sig.hours, hold_mask(market, sig, cfg))
        s = metrics(res)["sharpe"]
        check[vid] = {"sharpe": s, "archived": archived[vid], "diff": abs(s - archived[vid])}
        if check[vid]["diff"] > SHARPE_TOL:
            raise SystemExit(f"STOPPED: {vid} did not reproduce ({s} vs {archived[vid]})")
        names.append(vid)
        cols.append(res.returns)
        print(f"  {vid:24} reproduced sharpe={s:.4f}")
    return names, np.column_stack(cols), check


def multiplicity(names: list[str], x: np.ndarray) -> dict:
    cash_day = (1 + CASH_REF_ANNUAL) ** (1 / 365.0) - 1
    rc = whites_reality_check(x, cash_day, draws=RC_DRAWS, seed=SEED)
    ras = ras_sharpe(x, delta=0.05, draws=RAS_DRAWS, seed=SEED)
    ann = ras.annualized(365.0)
    return {
        "reality_check": {"benchmark": "4% a.a. constant", "p_value": rc.p_value,
                          "best_variant": names[rc.best_index],
                          "max_mean_excess_per_day": rc.statistic, "null_p95": rc.null_p95,
                          "draws": rc.draws, "mean_block_days": rc.mean_block,
                          "days": rc.periods, "variants": rc.variants},
        "rademacher_anti_serum": {
            "delta": ras.delta, "complexity_per_day": ras.complexity,
            "massart_bound_per_day": ras.massart_bound,
            "snooping_penalty_annual": ann["snooping_penalty"],
            "fixed_penalties_annual": ann["fixed_penalties"],
            "sharpe_annual": dict(zip(names, ann["sharpe"])),
            "lower_bound_annual": dict(zip(names, ann["lower_bound"]))},
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--data-dir", type=Path)
    args = p.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    out: dict = {"study": "TB-RES-003", "kind": "POST_HOC_DIAGNOSTIC_NOT_A_GATE",
                 "decision": "D-047", "source_dataset_sha256": report["dataset_sha256"],
                 "c1_verdicts_unchanged": True, "breakeven": breakeven_table(report)}
    for vid, b in out["breakeven"].items():
        pf = b["price_plus_funding"]
        print(f"  {vid:24} k_zero={pf['k_zero']:.2f} k_4pct={pf['k_target']:.2f} "
              f"price-only k_zero={b['price_only']['k_zero']:.2f}")
    if args.data_dir:
        names, x, check = rerun_series(args.data_dir, report)
        out["reproduction"] = check
        out.update(multiplicity(names, x))
        rc, ras = out["reality_check"], out["rademacher_anti_serum"]
        print(f"  Reality Check vs 4% a.a.: p={rc['p_value']:.4f} best={rc['best_variant']}")
        for vid, lb in ras["lower_bound_annual"].items():
            print(f"  RAS {vid:24} lower bound {lb:+.2f} Sharpe/yr")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"POST HOC ONLY; C1 VERDICTS UNCHANGED; report -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
