"""TB-010-A: collect public 1h Spot klines and futures information (up to 2024-12).

Anonymous HTTPS GET to data.binance.vision only (D-012, extended by D-025 to
the public futures prefixes as INFORMATION; nothing is traded). No keys,
account, SDK or order. 2025+ is SEALED and refused. Resumable.

Step 1 - choose the 1h symbol-months from the 1d universe already collected
(TB-006-F): top-N by monthly quote volume in month M-1 or M.

  $env:PYTHONPATH = "src"
  python examples/collect_tb010_public_data.py select `
    --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
    --daily-dir C:\\TraderBinanceData\\xs_universe_1d --top 50 `
    --out C:\\TraderBinanceData\\tb010\\hourly-symbol-months.json

Step 2 - collect (one kind per run):

  python examples/collect_tb010_public_data.py collect --allow-public-download `
    --kind spot_1h --symbol-months C:\\TraderBinanceData\\tb010\\hourly-symbol-months.json `
    --data-dir C:\\TraderBinanceData\\tb010
  python examples/collect_tb010_public_data.py collect --allow-public-download `
    --kind um_funding --symbol-months C:\\TraderBinanceData\\tb010\\hourly-symbol-months.json `
    --data-dir C:\\TraderBinanceData\\tb010
  python examples/collect_tb010_public_data.py collect --allow-public-download `
    --kind um_metrics --symbols BTCUSDT,ETHUSDT --from 2020-01 --to 2024-12 `
    --data-dir C:\\TraderBinanceData\\tb010

Missing upstream files (404: no futures for that symbol, or a period before
the dataset existed) are listed in the report, not treated as failures.
"""
import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import time

from collect_binance_spot_history import https_get  # same anonymous GET, same host check
from trader_binance.tb010_public_data import (
    ArchiveNotFound, collect_public_files, plan_public_files, select_liquid_symbol_months,
)
from trader_binance.xs_data import load_universe, read_universe_manifest

SCHEMA = "TB-010-HOURLY-SYMBOL-MONTHS/v1"


def fetch(url: str, max_bytes: int) -> bytes:
    try:
        return https_get(url, max_bytes)
    except OSError as exc:  # connection reset mid-read (WinError 10054): retryable
        raise ValueError(f"network error for {url}: {exc}") from exc
    except ValueError as exc:
        if str(exc).startswith("HTTP 404"):
            raise ArchiveNotFound(str(exc)) from exc
        raise


def select(args) -> int:
    universe = read_universe_manifest(args.universe_manifest)
    series, dataset = load_universe(args.daily_dir, universe)
    volume: dict[str, dict[str, Decimal]] = {}
    for symbol, bars in series.items():
        per = volume.setdefault(symbol, {})
        for bar in bars:
            key = bar.day.strftime("%Y-%m")
            per[key] = per.get(key, Decimal(0)) + bar.quote_volume
    chosen = select_liquid_symbol_months(volume, args.top)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        "schema": SCHEMA, "top_n": args.top, "rule": "top-N quote volume in month M-1 or M",
        "daily_dataset_sha256": dataset, "symbol_months": chosen,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    total = sum(len(m) for m in chosen.values())
    print(f"TB-010-A: {len(chosen)} symbols, {total} symbol-months -> {args.out}")
    return 0


def collect(args) -> int:
    if args.symbol_months:
        doc = json.loads(args.symbol_months.read_text(encoding="utf-8"))
        if doc.get("schema") != SCHEMA:
            raise ValueError("unexpected symbol-months schema")
        wanted = {s: tuple(m) for s, m in doc["symbol_months"].items()}
    else:
        if not (args.symbols and args.first and args.last):
            raise ValueError("give --symbol-months or --symbols with --from and --to")
        months = [p.period for p in plan_public_files("spot_1h", "BTCUSDT", args.first, args.last)]
        wanted = {s.strip(): tuple(months) for s in args.symbols.split(",") if s.strip()}
    statuses: Counter[str] = Counter()
    missing: list[str] = []
    for n, (symbol, months) in enumerate(sorted(wanted.items()), 1):
        planned = tuple(x for m in months for x in plan_public_files(args.kind, symbol, m, m))
        for attempt in range(args.retries + 1):
            try:
                got = collect_public_files(planned, args.data_dir, fetch)
                break
            except ValueError as exc:
                if attempt == args.retries:
                    print(f"FAILED {symbol}: {exc}")
                    return 1
                time.sleep(5 * (attempt + 1))
        for r in got:
            statuses[r.status] += 1
            if r.status == "MISSING_UPSTREAM":
                missing.append(r.planned.zip_name)
        print(f"  [{n}/{len(wanted)}] {symbol}: {len(planned)} files "
              f"({sum(1 for r in got if r.status == 'MISSING_UPSTREAM')} missing upstream)")
    report = args.data_dir / f"{args.kind}-collection-report.json"
    report.write_text(json.dumps({"statuses": dict(statuses), "missing_upstream": missing},
                                 indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"TB-010-A {args.kind}: {dict(statuses)} -> {report}")
    print("NO API KEYS, NO ACCOUNT, NO ORDERS, NO FUTURES TRADING, 2025+ SEALED")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("select")
    s.add_argument("--universe-manifest", type=Path, required=True)
    s.add_argument("--daily-dir", type=Path, required=True)
    s.add_argument("--top", type=int, default=50)
    s.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("collect")
    c.add_argument("--allow-public-download", action="store_true", required=True)
    c.add_argument("--kind", choices=("spot_1h", "um_funding", "um_metrics"), required=True)
    c.add_argument("--symbol-months", type=Path)
    c.add_argument("--symbols")
    c.add_argument("--from", dest="first")
    c.add_argument("--to", dest="last")
    c.add_argument("--data-dir", type=Path, required=True)
    c.add_argument("--retries", type=int, default=5)
    args = p.parse_args()
    try:
        return select(args) if args.command == "select" else collect(args)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
