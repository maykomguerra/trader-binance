"""TB-005-K: run 72h retrospective Spot research on already admitted local CSV.

From repository root:
  $env:PYTHONPATH = "src"
  python examples/research_external_spot_72h.py --csv path/to/combined.csv \
    --manifest path/to/manifest.json --custody path/to/custody.json \
    --expected-csv-sha256 <verified_sha> --report-out path/to/new-report.json

No downloads, Binance API, credentials, orders, real/paper positions or funds.
"""
import argparse
import json
from pathlib import Path

from trader_binance.external_spot_research import research_local_spot_72h


def main() -> int:
    p = argparse.ArgumentParser(
        description="Read-only retrospective EMA/SMA two-fold study on 72 checked Spot 1h bars",
    )
    p.add_argument("--csv", required=True, type=Path)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--custody", required=True, type=Path)
    p.add_argument("--expected-csv-sha256", required=True)
    p.add_argument("--report-out", type=Path, default=None)
    args = p.parse_args()
    try:
        report = research_local_spot_72h(
            args.csv, args.manifest, args.custody,
            expected_csv_sha256=args.expected_csv_sha256,
        )
        payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.report_out is not None:
            with args.report_out.open("x", encoding="utf-8") as stream:
                stream.write(payload)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print("TB-005-K: COMPLETE RETROSPECTIVE EXPLORATORY OFFLINE RESEARCH")
    print("CSV sha256:", report["input_csv_sha256"])
    print("72 external-source claimed candles; fold count:", len(report["folds"]))
    for fold in report["folds"]:
        policy = fold["selected_policy"]
        print(
            f"Fold {fold['ordinal']}: TRAIN->OOS {fold['oos_start_utc']}, "
            f"EMA{policy['ema_period']}/SMA{policy['sma_period']}, "
            f"strategy={fold['selected_policy_oos']['net_change_quote']} USDT, "
            f"buy-hold={fold['buy_and_hold_same_fixed_quantity_oos']['net_change_quote']} USDT, "
            f"cash={fold['stay_in_cash_oos']['net_change_quote']} USDT"
        )
    aggregate = report["descriptive_aggregate_not_compounded"]
    print(
        "Independent OOS score counts + / - / 0:",
        aggregate["positive_folds"], aggregate["negative_folds"], aggregate["flat_folds"],
    )
    print(
        "SUM (NOT COMPOUNDED):",
        aggregate["sum_independent_strategy_change_quote"], "hypothetical USDT",
    )
    for stress in aggregate["cost_stress"]:
        print("Stress", stress["label"], stress["sum_independent_change_quote"])
    if args.report_out is not None:
        print("Machine-readable detailed report:", args.report_out)
    else:
        print(payload, end="")
    print(
        "NO VERIFIED TRADING PERFORMANCE, ORIGINAL RECEIPTS, "
        "INDEPENDENT BINANCE SOURCE AUTHENTICATION OR TRADING AUTHORITY"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
