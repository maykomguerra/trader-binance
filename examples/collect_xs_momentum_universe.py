"""TB-006-F: collect the P4 universe (1d monthly, up to 2024-12) from data.binance.vision.

Same anonymous HTTPS GET and custody as TB-005-L (D-012), one sub-folder per
symbol, every ZIP checked against its .CHECKSUM, resumable (verified files are
re-checked, never downloaded twice). Months from 2025 are refused (SEALED).
Partial months (listing/delisting) are admitted by the TB-006-F reader.

  $env:PYTHONPATH = "src"
  python examples/collect_xs_momentum_universe.py --allow-public-download `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --data-dir C:\\TraderBinanceData\\xs_universe_1d --keep-going
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import time

from collect_binance_spot_history import https_get  # same anonymous GET, same host check
from trader_binance.public_archive_collector import collect_spot_klines, plan_spot_kline_archives
from trader_binance.xs_data import QUOTE, read_universe_manifest


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--allow-public-download", action="store_true", required=True)
    p.add_argument("--universe-manifest", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--keep-going", action="store_true",
                   help="do not stop at a failed symbol; list every failure at the end")
    args = p.parse_args()
    universe = read_universe_manifest(args.universe_manifest)
    now = datetime.now(timezone.utc)
    total = sum(len(m) for m in universe.values())
    print(f"TB-006-F: {len(universe)} symbols, {total} monthly 1d archives -> {args.data_dir}")
    done = 0
    failures: dict[str, str] = {}
    dropped: dict[str, dict[str, int]] = {}
    for n, (symbol, months) in enumerate(sorted(universe.items()), 1):
        planned = tuple(x for m in months
                        for x in plan_spot_kline_archives(symbol, "1d", m, m, now_utc=now))
        for attempt in range(args.retries + 1):
            try:
                got = collect_spot_klines(planned, args.data_dir / symbol, https_get,
                                          base_asset=symbol[: -len(QUOTE)], quote_asset=QUOTE,
                                          partial_daily_ok=True)
                for item in got:
                    receipt = json.loads(item.receipt_path.read_text(encoding="utf-8"))
                    if receipt.get("dropped_candles"):
                        dropped[item.planned.zip_name] = receipt["dropped_candles"]
                break
            except ValueError as exc:
                if attempt == args.retries:
                    print(f"FAILED {symbol}: {exc}")
                    failures[symbol] = str(exc)
                    if not args.keep_going:
                        return 1
                    break
                time.sleep(5 * (attempt + 1))
        done += len(planned)
        status = "FAILED" if symbol in failures else "ok"
        print(f"  [{n}/{len(universe)}] {symbol}: {len(planned)} archives {status} ({done}/{total})")
    report = args.data_dir / "collection-report.json"
    report.write_text(json.dumps({"failed_symbols": failures,
                                  "dropped_candles_by_archive": dropped},
                                 indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"dropped anomalous candles in {len(dropped)} archive(s) "
          f"(new downloads only); failures: {len(failures)} -> {report}")
    if failures:
        return 1
    print("TB-006-F collection complete; no 2025 file requested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
