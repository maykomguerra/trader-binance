"""TB-018-S1 gate 0 (D-054): data quality of the stablecoin supply series.

Reads only the two CSVs written by examples/collect_stablecoin_supply.py; no
BTC price or return is read and no trial is added to the ledger (N stays 91).

  $env:PYTHONPATH = "src;."
  python research/run_tb018_gate0.py --data-dir C:\\TraderBinanceData\\tb018 `
    --out C:\\TraderBinanceData\\tb018\\gate0.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from research.tb018.gate0 import (
    AGG_MIN, AGREEMENT_MIN, COVERAGE_MIN, JUMP_MAX, evaluate,
)
from research.tb018.supply import read_series_csv


def main() -> int:
    p = argparse.ArgumentParser(description="TB-018-S1 gate 0 (data quality only)")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    files = {"primary": args.data_dir / "primary-coinmetrics.csv",
             "secondary": args.data_dir / "secondary-defillama.csv"}
    primary = read_series_csv(files["primary"])
    secondary = read_series_csv(files["secondary"])
    g = evaluate(primary, secondary)
    report = {
        "study": "TB-018-S1", "gate": 0, "decision": "D-054",
        "inputs": {k: {"name": v.name, "sha256": hashlib.sha256(v.read_bytes()).hexdigest()}
                   for k, v in files.items()},
        "rows": {"primary": {a: len(s) for a, s in primary.items()},
                 "secondary": {a: len(s) for a, s in secondary.items()}},
        "thresholds": {"coverage": COVERAGE_MIN, "agreement": AGREEMENT_MIN,
                       "jump_abs": JUMP_MAX, "aggregation": AGG_MIN},
        "coverage": g.coverage, "agreement": g.agreement, "agreement_days": g.agreement_days,
        "jumps": g.jumps, "aggregation": g.aggregation, "aggregation_days": g.aggregation_days,
        "signal_only": {"exposed_share_2020_2024": g.primary_exposed_share,
                        "state_changes_2020_2024": g.primary_state_changes},
        "checks": g.checks, "passed": g.passed,
        "note": "no BTC price or return read; no ledger trial; N unchanged",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("coverage", "agreement", "aggregation",
                                             "jumps", "signal_only", "checks", "passed")},
                     indent=2))
    return 0 if g.passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
