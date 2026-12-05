"""TB-005-F: read-only CLI to validate an explicitly selected local CSV + manifest.

PowerShell (root):
    $env:PYTHONPATH = "src"
    python examples/check_local_spot_csv.py --csv .\\candles.csv --manifest .\\manifest.json

No download, no market connection, no account, no orders and NO authenticity proof.
"""
import argparse
from pathlib import Path

from trader_binance.local_spot_csv import load_local_spot_csv


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate local untrusted normalized Spot CSV + hash manifest",
    )
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    try:
        imported = load_local_spot_csv(args.csv, args.manifest)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    print("TB-005-F: LOCAL CSV VERIFIED FOR STRUCTURE/COVERAGE ONLY")
    print("Candles:", imported.candles_count)
    print("Pair:", imported.historical_window.pair.symbol)
    print("Window:", imported.historical_window.start.isoformat(),
          "to", imported.historical_window.end.isoformat())
    print("SHA256 checked:", imported.provenance.sha256_checked)
    print("Provider claim:", imported.provenance.declared_provider)
    print("Availability:", imported.provenance.availability_assumption)
    print("Origin:", imported.provenance.origin_authenticity)
    print("NO INDEPENDENT MARKET AUTHENTICITY, LIVE RECEIPTS, OR TRADING AUTHORITY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
