"""TB-005-G read-only source converter; writes only explicitly named outputs.

Example, with ZIP/.CHECKSUM downloaded manually from public data archive:
  python examples/convert_binance_spot_archive.py ^
    --zip BTCUSDT-1h-2025-01-02.zip ^
    --checksum BTCUSDT-1h-2025-01-02.zip.CHECKSUM ^
    --base BTC --quote USDT ^
    --obtained-at-utc 2025-01-04T00:00:00Z ^
    --csv-out normalized.csv --manifest-out normalized.manifest.json

No download, network, credentials or orders are performed.
"""
import argparse
from pathlib import Path

from trader_binance.binance_spot_archive import (
    convert_binance_spot_zip, write_converted_local,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Strict offline Binance-style public Spot ZIP -> TB-SPOT-CSV/v1",
    )
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--checksum", type=Path, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--quote", required=True)
    parser.add_argument("--obtained-at-utc", required=True)
    parser.add_argument("--csv-out", type=Path, required=True)
    parser.add_argument("--manifest-out", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = convert_binance_spot_zip(
            args.zip, args.checksum,
            base_asset=args.base, quote_asset=args.quote,
            obtained_at_utc=args.obtained_at_utc,
        )
        write_converted_local(report, args.csv_out, args.manifest_out)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print("TB-005-G: ZIP SPOT CONVERTED OFFLINE (NO NETWORK/ORDERS)")
    print("Candles:", report.admitted.candles_count)
    print("Pair:", report.admitted.historical_window.pair.symbol)
    print("Window:", report.admitted.historical_window.start.isoformat(),
          "to", report.admitted.historical_window.end.isoformat())
    print("ZIP SHA256:", report.zip_sha256)
    print("CHECKSUM status:", report.local_checksum_status)
    print("Authenticity:", report.authenticity)
    print("Receipt assumption:", report.admitted.provenance.availability_assumption)
    print("Normalized CSV:", args.csv_out)
    print("Manifest:", args.manifest_out)
    print("NO INDEPENDENT SOURCE AUTHENTICATION OR LIVE HISTORICAL RECEIPTS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
