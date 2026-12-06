"""TB-011-B: reproduce the archived P4 result (TB-006-F) on the financial ledger.

Runs the SAME pre-registered P4 study (same data, rules, parameters and N=28)
with the portfolio now kept by `trader_binance.ledger.FinancialLedger`, and
compares it field by field with the archived report. This is a reproduction,
not a new trial: nothing is appended to the research ledger and no parameter
changes. Offline only: no network, keys or orders.

  $env:PYTHONPATH = "src"
  python examples/reproduce_xs_momentum_with_ledger.py `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d `
    --out C:\\TraderBinanceData\\reports\\TB-011-B-reproduction.json

Exit code 0 only when every compared field is identical.
"""
import argparse
import hashlib
import json
from pathlib import Path

from trader_binance.risk_engine import audit_lines
from trader_binance.xs_data import load_universe, read_universe_manifest
from trader_binance.xs_momentum import VARIANTS, MarketPanel, run_xs_momentum_study

ROOT = Path(__file__).resolve().parent.parent
ARCHIVED = ROOT / "docs" / "validation" / "data" / "TB-006-F-report.json"
MANIFEST = ROOT / "docs" / "research" / "data" / "TB-006-F-UNIVERSE-LISTING.json"
# Fields written by run_xs_momentum_study plus dataset and audit heads; the
# CLI-only fields (manifest path, dropped-candle listing) are not results.
SKIP = {"universe_manifest", "dropped_candles"}


def _diff(a: object, b: object, path: str, out: list[str]) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append(f"{path}.{key}: only in {'archived' if key in a else 'rerun'}")
            else:
                _diff(a[key], b[key], f"{path}.{key}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append(f"{path}: archived={a!r} rerun={b!r}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--archived", type=Path, default=ARCHIVED)
    p.add_argument("--universe-manifest", type=Path, default=MANIFEST)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    archived = json.loads(args.archived.read_text(encoding="utf-8"))
    universe = read_universe_manifest(args.universe_manifest)
    print(f"loading {len(universe)} symbols ...")
    series, dataset_sha = load_universe(args.data_dir, universe, {})
    # N as recorded when P4 ran (22 prior distinct variants + the 6 of P4).
    prior = frozenset(("prior", f"v{i}")
                      for i in range(archived["trials_for_deflation"] - len(VARIANTS)))
    print(f"dataset sha256 {dataset_sha}; re-running P4 on the ledger ...")
    report, audits = run_xs_momentum_study(MarketPanel(series), prior_variant_keys=prior)
    report["dataset_sha256"] = dataset_sha
    report["risk_audit_head_sha256"] = {
        k: hashlib.sha256(audit_lines(v)[-1].encode("utf-8")).hexdigest()
        for k, v in audits.items() if v}
    differences: list[str] = []
    _diff({k: v for k, v in archived.items() if k not in SKIP}, report, "report", differences)
    result = {
        "schema": "TB-011-B-P4-REPRODUCTION/v1",
        "archived_report_sha256": hashlib.sha256(args.archived.read_bytes()).hexdigest(),
        "dataset_sha256": dataset_sha,
        "identical": not differences,
        "differences": differences,
        "compared_fields": sorted(k for k in archived if k not in SKIP),
        "rerun_report": report,
        "status": "OFFLINE_REPRODUCTION_NOT_A_NEW_TRIAL_NOT_AUTHORIZATION",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("IDENTICAL" if not differences else f"{len(differences)} DIFFERENCES:")
    for line in differences[:40]:
        print("  " + line)
    print(f"result -> {args.out}")
    return 0 if not differences else 1


if __name__ == "__main__":
    raise SystemExit(main())
