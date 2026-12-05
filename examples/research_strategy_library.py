"""TB-006-B: run the registered P1 strategy library on a collected daily bundle.

  $env:PYTHONPATH = "src"
  # 1) collect daily klines up to 2024-12 (2025 is SEALED, D-014)
  python examples/collect_binance_spot_history.py --allow-public-download `
    --symbol BTCUSDT --base BTC --quote USDT --interval 1d `
    --from 2018-01 --to 2024-12 --data-dir C:\\TraderBinanceData\\spot `
    --combine-out C:\\TraderBinanceData\\bundles\\BTCUSDT-1d-2018-2024
  # 2) run the study; every variant is appended to the research-trial ledger
  python examples/research_strategy_library.py `
    --bundle C:\\TraderBinanceData\\bundles\\BTCUSDT-1d-2018-2024 `
    --expected-csv-sha256 <sha printed by the collector> `
    --report-out C:\\TraderBinanceData\\reports\\tb006-p1-btc.json

Offline only: no downloads, API, credentials, orders or capital.
"""
import argparse
import json
from pathlib import Path

from trader_binance.library_research import research_strategy_library

LEDGER = Path(__file__).resolve().parents[1] / "docs/research/ledger/TB-RESEARCH-TRIALS.jsonl"


def main() -> int:
    p = argparse.ArgumentParser(description="TB-006 P1 strategy library study (offline)")
    p.add_argument("--bundle", type=Path, required=True,
                   help="folder with combined.csv, manifest.json, custody.json")
    p.add_argument("--expected-csv-sha256", required=True)
    p.add_argument("--ledger", type=Path, default=LEDGER,
                   help="research-trial ledger; every tested variant is appended")
    p.add_argument("--report-out", type=Path, default=None)
    p.add_argument("--reproduce", action="append", default=[], metavar="FAMILY",
                   help="re-run a registered family, ARCHIVED included (repeatable)")
    args = p.parse_args()
    try:
        report = research_strategy_library(
            args.bundle / "combined.csv", args.bundle / "manifest.json",
            args.bundle / "custody.json", expected_csv_sha256=args.expected_csv_sha256,
            ledger_path=args.ledger, reproduce_families=tuple(args.reproduce),
        )
        payload = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        if args.report_out is not None:
            with args.report_out.open("x", encoding="utf-8") as stream:
                stream.write(payload)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print("TB-006 P1 STRATEGY LIBRARY: COMPLETE OFFLINE RESEARCH")
    print(f"{report['pair']} {report['study_start_utc']}..{report['end_utc_exclusive']}"
          f" segments={report['segments']}x{report['segment_slots']} "
          f"N(deflation)={report['trials_for_deflation']} PBO={report['pbo']}")
    bh = report["buy_and_hold_full"]
    print(f"Buy-and-hold 100%: sum={bh['sum_net_change_quote']} sharpe={bh['sharpe_annualized']}")
    for row in report["variants"]:
        failed = [k for k, v in row["gates"].items() if v == "FAIL"]
        print(f"{row['variant_id']:>24}  sum={float(row['sum_net_change_quote']):9.2f}"
              f"  sharpe={row['sharpe_annualized']:>9}  dsr={row['deflated_sharpe']}"
              f"  {row['verdict']}  failed={failed}")
    if args.report_out is not None:
        print("Detailed JSON:", args.report_out)
    print("Ledger:", args.ledger, "(commit it: it counts every variant ever tried)")
    print("NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
