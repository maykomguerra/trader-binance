"""TB-006-F: run the pre-registered P4 cross-sectional momentum study (offline).

Reads the collected universe, runs the 6 pre-registered variants with the
TB-007-A risk engine plus the BTC and equal-weight benchmarks, writes a JSON
report and one SHA-256-chained risk audit per variant, and appends every
variant to the research ledger. No network, keys or orders.

  $env:PYTHONPATH = "src"
  python examples/research_xs_momentum.py `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out-dir C:\\TraderBinanceData\\reports\\TB-006-F
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from trader_binance.research_ledger import TrialOutcome, TrialRecord, append_trial, read_trials
from trader_binance.risk_engine import write_audit
from trader_binance.strategy_library import REGISTRY
from trader_binance.xs_data import load_universe, read_universe_manifest
from trader_binance.xs_momentum import FAMILY, VARIANTS, MarketPanel, run_xs_momentum_study


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--universe-manifest", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=False)
    universe = read_universe_manifest(args.universe_manifest)
    print(f"loading {len(universe)} symbols ...")
    anomalies: dict[str, dict[str, int]] = {}
    series, dataset_sha = load_universe(args.data_dir, universe, anomalies)
    prior = read_trials(args.ledger)
    prior_keys = frozenset(r.variant_key for r in prior) | frozenset(
        (v.family, v.variant_id) for e in REGISTRY for v in e.registered_variants)
    print(f"dataset sha256 {dataset_sha}; prior trials {len(prior_keys)}; running ...")
    report, audits = run_xs_momentum_study(MarketPanel(series), prior_variant_keys=prior_keys)
    report["dataset_sha256"] = dataset_sha
    report["universe_manifest"] = str(args.universe_manifest)
    totals: dict[str, int] = {}
    for counts in anomalies.values():
        for kind, n in counts.items():
            totals[kind] = totals.get(kind, 0) + n
    report["dropped_candles"] = {"totals": totals, "by_archive": anomalies}
    for variant_id, decisions in audits.items():
        report.setdefault("risk_audit_head_sha256", {})[variant_id] = write_audit(
            args.out_dir / f"risk-audit-{variant_id}.jsonl", decisions)
    (args.out_dir / "TB-006-F-report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    at = datetime.now(timezone.utc)
    study = f"TB-006-F xs_momentum 1d {report['study_start_utc']}..{report['end_utc_exclusive']}"
    for row in report["variants"]:
        spec = next(v for v in VARIANTS if v.variant_id == row["variant_id"])
        append_trial(args.ledger, TrialRecord(
            at, FAMILY, spec.variant_id, spec.params, dataset_sha, study,
            TrialOutcome.REJECTED if row["verdict"] == "REJECTED" else TrialOutcome.INCONCLUSIVE,
            "TB-006-F gates; " + row["verdict"]))
        print(f"  {row['variant_id']:14} net={row['sum_net_change_quote']:>14} "
              f"sharpe={row['sharpe_annualized']} dsr={row['deflated_sharpe']} {row['verdict']}")
    b = report["benchmarks"]
    print(f"  BTC buy&hold sharpe={b['btc_buy_and_hold']['sharpe_annualized']}  "
          f"equal-weight sharpe={b['equal_weight_universe']['sharpe_annualized']}  "
          f"PBO={report['pbo']}  N={report['trials_for_deflation']}")
    print(f"report -> {args.out_dir / 'TB-006-F-report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
