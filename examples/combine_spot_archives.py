"""TB-005-I offline multi-day Spot import; no implicit downloads or directories.

Usage from repository root:
  $env:PYTHONPATH = "src"
  python examples/combine_spot_archives.py ^
    --archive DAY1.zip DAY1.zip.CHECKSUM 2026-11-09T00:16:00Z ^
    --archive DAY2.zip DAY2.zip.CHECKSUM 2026-11-09T00:16:00Z ^
    --base BTC --quote USDT ^
    --csv-out combined.csv --manifest-out combined.manifest.json ^
    --custody-out combined.custody.json

Each archive must match exact Binance public-data native naming and content.
"""
import argparse
from pathlib import Path

from trader_binance.multi_archive_spot import (
    LocalArchivePair, combine_checked_spot_archives, write_combined_spot_files,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Combine checked consecutive local public-style Spot klines"
    )
    parser.add_argument(
        "--archive", nargs=3, action="append", metavar=("ZIP", "CHECKSUM", "OBTAINED_UTC"),
        required=True,
        help="repeat in chronological order; obtained time is an unverified declaration",
    )
    parser.add_argument("--base", required=True)
    parser.add_argument("--quote", required=True)
    parser.add_argument("--csv-out", type=Path, required=True)
    parser.add_argument("--manifest-out", type=Path, required=True)
    parser.add_argument("--custody-out", type=Path, required=True)
    args = parser.parse_args()
    inputs = tuple(
        LocalArchivePair(Path(z), Path(check), when)
        for z, check, when in args.archive
    )
    try:
        report = combine_checked_spot_archives(
            inputs, base_asset=args.base, quote_asset=args.quote,
        )
        write_combined_spot_files(
            report, args.csv_out, args.manifest_out, args.custody_out,
        )
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print("TB-005-I: CONSECUTIVE LOCAL SPOT ARCHIVES ACCEPTED OFFLINE")
    print("Archives:", len(report.custody))
    print("Candles:", report.candles_count)
    print("Pair:", report.admitted.historical_window.pair.symbol)
    print("Period:", report.admitted.historical_window.start.isoformat(),
          "to", report.admitted.historical_window.end.isoformat())
    for entry in report.custody:
        print(f"Archive {entry.ordinal}: {entry.zip_filename}"
              f" rows=[{entry.first_bar_index},{entry.next_bar_index})"
              f" ZIP SHA256={entry.zip_sha256}"
              f" CHECKSUM={entry.checksum_status}"
              f" ORIGIN={entry.origin_authenticity}")
    print("Combined CSV:", args.csv_out)
    print("Combined manifest:", args.manifest_out)
    print("Per-archive custody:", args.custody_out)
    print("NO INDEPENDENT ORIGIN AUTHENTICATION OR OBSERVED HISTORICAL RECEIPTS")
    print("NO NETWORK, NO ORDERS, NO FINANCIAL AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
