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

TB-RES-003 (D-039), offline funding carry: inventory the funding files
already collected (C1-0) and collect the perpetual and mark price 1h klines for
the same symbol-months (historical data only; nothing is traded):

  python examples/collect_tb010_public_data.py carry-plan `
    --data-dir C:\\TraderBinanceData\\tb010 `
    --out C:\\TraderBinanceData\\tb010\\carry-symbol-months.json
  python examples/collect_tb010_public_data.py collect --allow-public-download `
    --kind um_1h --symbol-months C:\\TraderBinanceData\\tb010\\carry-symbol-months.json `
    --data-dir C:\\TraderBinanceData\\tb010
  (same with --kind um_mark_1h)

TB-RES-003 judge (D-046, opened once by the Owner): BTC/ETH only, into a
separate folder; the research folder never receives 2025+ files:

  python examples/collect_tb010_public_data.py collect --allow-public-download `
    --open-judge-tb-res003 --kind um_funding --symbols BTCUSDT,ETHUSDT `
    --from 2024-10 --to 2026-11 --data-dir C:\\TraderBinanceData\\judge_tb_res003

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
    SEALED_FROM, ArchiveNotFound, PublicFile, collect_public_files, parse_funding,
    plan_public_files, select_liquid_symbol_months,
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


def carry_plan(args) -> int:
    """C1-0: re-verify every funding file (checksum + strict reader) and list
    its symbol-months; the same symbol-months are planned for um_1h/um_mark_1h."""
    root = args.data_dir / "um_funding"
    chosen: dict[str, list[str]] = {}
    intervals: Counter[int] = Counter()
    records = files = 0
    per_symbol: dict[str, dict] = {}
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        symbol = folder.name
        months = []
        for z in sorted(folder.glob(f"{symbol}-fundingRate-*.zip")):
            period = z.stem.rsplit("-", 2)[-2] + "-" + z.stem.rsplit("-", 1)[-1]
            if period >= SEALED_FROM:
                raise ValueError(f"{z.name}: 2025+ is SEALED and must not be on disk here")
            rows = parse_funding(PublicFile("um_funding", symbol, period), z,
                                 z.with_name(z.name + ".CHECKSUM"))
            intervals.update(r.interval_hours for r in rows)
            records += len(rows)
            files += 1
            months.append(period)
        if months:
            chosen[symbol] = months
            per_symbol[symbol] = {"first": months[0], "last": months[-1], "months": len(months)}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        "schema": SCHEMA, "rule": "TB-RES-003 C1-0: symbol-months with funding files on disk",
        "funding_files": files, "funding_records": records,
        "funding_interval_hours": {str(k): v for k, v in sorted(intervals.items())},
        "per_symbol": per_symbol, "symbol_months": chosen,
    }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"TB-RES-003 C1-0: {len(chosen)} symbols, {files} funding files, {records} records, "
          f"intervals {dict(intervals)} -> {args.out}")
    return 0


def collect(args) -> int:
    if args.open_judge_tb_res003 and "judge" not in args.data_dir.name.lower():
        raise ValueError("judge files go only to a separate folder whose name contains 'judge'")
    if args.symbol_months:
        doc = json.loads(args.symbol_months.read_text(encoding="utf-8"))
        if doc.get("schema") != SCHEMA:
            raise ValueError("unexpected symbol-months schema")
        wanted = {s: tuple(m) for s, m in doc["symbol_months"].items()}
    else:
        if not (args.symbols and args.first and args.last):
            raise ValueError("give --symbol-months or --symbols with --from and --to")
        months = [p.period for p in plan_public_files("spot_1h", "BTCUSDT", args.first, args.last,
                                                      judge=args.open_judge_tb_res003)]
        wanted = {s.strip(): tuple(months) for s in args.symbols.split(",") if s.strip()}
    statuses: Counter[str] = Counter()
    missing: list[str] = []
    for n, (symbol, months) in enumerate(sorted(wanted.items()), 1):
        planned = tuple(x for m in months for x in plan_public_files(
            args.kind, symbol, m, m, judge=args.open_judge_tb_res003))
        for attempt in range(args.retries + 1):
            try:
                got = collect_public_files(planned, args.data_dir, fetch,
                                           judge=args.open_judge_tb_res003)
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
    cp = sub.add_parser("carry-plan")
    cp.add_argument("--data-dir", type=Path, required=True)
    cp.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("collect")
    c.add_argument("--allow-public-download", action="store_true", required=True)
    c.add_argument("--kind", choices=("spot_1h", "um_funding", "um_metrics", "um_1h", "um_mark_1h"), required=True)
    c.add_argument("--symbol-months", type=Path)
    c.add_argument("--symbols")
    c.add_argument("--from", dest="first")
    c.add_argument("--to", dest="last")
    c.add_argument("--data-dir", type=Path, required=True)
    c.add_argument("--retries", type=int, default=5)
    c.add_argument("--open-judge-tb-res003", action="store_true",
                   help="D-046: allow 2025-01..2026-11 (spot_1h, um_funding, um_1h, "
                        "um_mark_1h) into a separate *judge* folder, once")
    args = p.parse_args()
    try:
        if args.command == "carry-plan":
            return carry_plan(args)
        return select(args) if args.command == "select" else collect(args)
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
