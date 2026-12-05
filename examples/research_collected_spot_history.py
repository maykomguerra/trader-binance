"""TB-005-L: repeat the TB-005-K study with many folds on a collected bundle.

  $env:PYTHONPATH = "src"
  python examples/research_collected_spot_history.py `
    --bundle C:\\TraderBinanceData\\bundles\\BTCUSDT-1h-2024 `
    --expected-csv-sha256 <sha printed by the collector> `
    --report-out C:\\TraderBinanceData\\reports\\tb005l-2024.json

Offline only: no downloads, API, credentials, orders or capital.
"""
import argparse
import json
from pathlib import Path

from trader_binance.collected_spot_research import research_collected_spot_history


def main() -> int:
    p = argparse.ArgumentParser(description="Retrospective multi-fold EMA/SMA study (offline)")
    p.add_argument("--bundle", type=Path, required=True,
                   help="folder with combined.csv, manifest.json, custody.json")
    p.add_argument("--expected-csv-sha256", required=True)
    p.add_argument("--train-slots", type=int, default=24)
    p.add_argument("--oos-slots", type=int, default=24)
    p.add_argument("--report-out", type=Path, default=None)
    args = p.parse_args()
    try:
        report = research_collected_spot_history(
            args.bundle / "combined.csv", args.bundle / "manifest.json",
            args.bundle / "custody.json",
            expected_csv_sha256=args.expected_csv_sha256,
            train_slots=args.train_slots, oos_slots=args.oos_slots,
        )
        payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.report_out is not None:
            with args.report_out.open("x", encoding="utf-8") as stream:
                stream.write(payload)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    agg = report["descriptive_aggregate_not_compounded"]
    print("TB-005-L: COMPLETE RETROSPECTIVE EXPLORATORY OFFLINE RESEARCH")
    print(f"{report['pair']} {report['start_utc']}..{report['end_utc_exclusive']}"
          f" candles={report['candles']} archives={report['archives']} folds={report['fold_count']}")
    print("Folds + / - / 0:", agg["positive_folds"], agg["negative_folds"], agg["flat_folds"])
    print("Strategy SUM (not compounded):", agg["sum_independent_strategy_change_quote"], "USDT")
    print("Buy-hold SUM (same 0.001 BTC):", agg["sum_independent_buy_and_hold_change_quote"], "USDT")
    print("Strategy beats buy-hold in", agg["strategy_beats_buy_and_hold_folds"], "folds")
    for s in agg["cost_stress"]:
        print(f"Stress {s['label']}: sum={s['sum_independent_change_quote']} negative_folds={s['negative_folds']}")
    if args.report_out is not None:
        print("Detailed JSON:", args.report_out)
    print("NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
