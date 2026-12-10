"""TB-005-L: collect PUBLIC Binance Spot kline archives and combine them.

The ONLY network access in this project: anonymous HTTPS GET to
https://data.binance.vision (public historical archives). No API keys,
account, SDK, private endpoint or order. Requires --allow-public-download.

Example (PowerShell, from repository root):
  $env:PYTHONPATH = "src"
  python examples/collect_binance_spot_history.py --allow-public-download `
    --symbol BTCUSDT --base BTC --quote USDT --interval 1h `
    --from 2024-01 --to 2024-12 --data-dir C:\\TraderBinanceData\\spot `
    --combine-out C:\\TraderBinanceData\\bundles\\BTCUSDT-1h-2024

Re-running resumes: verified archives already in --data-dir are re-checked,
never downloaded again or overwritten. --data-dir must not be a temp folder.
"""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import urllib.error
import urllib.request

from trader_binance.multi_archive_spot import combine_long_spot_history, write_combined_spot_files
from trader_binance.public_archive_collector import (
    ARCHIVE_HOST, collect_spot_klines, plan_spot_kline_archives,
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow to another host
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def https_get(url: str, max_bytes: int) -> bytes:
    """Anonymous GET; no cookies, auth headers or redirects."""
    request = urllib.request.Request(
        url, headers={"User-Agent": "trader-binance-public-archive-collector/0.1"},
    )
    if request.host != ARCHIVE_HOST or request.type != "https":
        raise ValueError("refusing non-public-archive URL")
    try:
        with _OPENER.open(request, timeout=60) as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status} for {url}")
            return response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"network error for {url}: {exc.reason}") from exc


def main() -> int:
    p = argparse.ArgumentParser(description="Collect public Spot klines from data.binance.vision")
    p.add_argument("--allow-public-download", action="store_true", required=True,
                   help="explicit opt-in for anonymous HTTPS to data.binance.vision")
    p.add_argument("--symbol", required=True)
    p.add_argument("--base", required=True)
    p.add_argument("--quote", required=True)
    p.add_argument("--interval", default="1h")
    p.add_argument("--granularity", choices=("monthly", "daily"), default="monthly")
    p.add_argument("--from", dest="first", required=True, help="YYYY-MM (or YYYY-MM-DD if daily)")
    p.add_argument("--to", dest="last", required=True, help="inclusive, same format")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--gap-tolerant", action="store_true",
                   help="TB-009-E: accept months with exchange gaps (counted, never filled)")
    p.add_argument("--combine-out", type=Path, default=None,
                   help="new folder for combined.csv, manifest.json, custody.json")
    args = p.parse_args()
    try:
        planned = plan_spot_kline_archives(
            args.symbol, args.interval, args.first, args.last,
            granularity=args.granularity, now_utc=datetime.now(timezone.utc),
        )
        print(f"TB-005-L: {len(planned)} public archive(s) planned -> {args.data_dir}")
        collected = collect_spot_klines(
            planned, args.data_dir, https_get,
            base_asset=args.base, quote_asset=args.quote, gap_tolerant=args.gap_tolerant,
            progress=lambda r: print(
                f"  {r.status:27} {r.planned.zip_name} candles={r.candles} sha256={r.zip_sha256}"
            ),
        )
        if args.combine_out is not None:
            if len(collected) < 2:
                raise ValueError("combining requires at least two archives")
            report = combine_long_spot_history(
                tuple(x.as_local_pair() for x in collected),
                base_asset=args.base, quote_asset=args.quote,
            )
            args.combine_out.mkdir(parents=True, exist_ok=False)
            write_combined_spot_files(
                report, args.combine_out / "combined.csv",
                args.combine_out / "manifest.json", args.combine_out / "custody.json",
            )
            print("Combined candles:", report.candles_count)
            print("Combined CSV sha256:", report.admitted.provenance.sha256_checked)
            print("Bundle folder:", args.combine_out)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print("CHECKSUM: sidecar from the same public host (detects corruption; not a signature)")
    print("NO API KEYS, NO ACCOUNT, NO ORDERS, NO FINANCIAL AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
