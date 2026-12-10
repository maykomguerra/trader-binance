"""TB-011-D: offline paper-trading loop over collected public 1h candles (<= 2024).

  $env:PYTHONPATH = "src"
  python examples/run_offline_paper.py --data-dir C:\\TraderBinanceData\\tb010 `
    --run-dir C:\\TraderBinanceData\\paper\\d4-2024 --strategy D4_MA50 `
    --verification-200

Reads data-dir/spot_1h/{BTCUSDT,ETHUSDT}/*-1h-YYYY-MM.zip (+ .CHECKSUM), the
files collected by TB-010-A. Months before --start are warmup for the daily
indicators only. Re-running the same command resumes after the last committed
tick; --until stops earlier (resume later with the same command).

Kill switch: create a file named KILL_SWITCH in the run directory; from the
next tick on only exits are allowed. Clear it (after removing the file) with
--clear-kill-switch. Exit codes: 0 done/paused, 2 blocked input, 3 INTEGRITY halt.

--verification-200 repeats the same run with 200 USDT virtual in
<run-dir>-200usdt and prints how many orders the exchange minimums refuse.
--capital-scenario NAME (repeatable; TB-017-A, e.g. INITIAL_100) does the same
with a named scenario in <run-dir>-<name in lower case>.

Offline only: no download, API, credentials, orders or real capital.
"""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from trader_binance.capital_scenario import CAPITAL_SCENARIOS, get_capital_scenario
from trader_binance.paper_broker import load_declared_filters
from trader_binance.paper_loop import (
    STRATEGIES, PaperConfig, PaperIntegrityError, load_hourly_candles, run_paper,
)

ROOT = Path(__file__).resolve().parents[1]


def _day(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _print(label: str, s: dict) -> None:
    m = s["minimum_order_refusals"]
    print(f"[{label}] {s['strategy']} ({s['strategy_status']}) status={s['status']}"
          f" last_tick={s['last_tick_utc']}")
    print(f"  equity={s['equity_marked_quote']} cash={s['cash_quote']}"
          f" return={s['return_fraction']} max_dd={s['max_drawdown_fraction_marked']}")
    print(f"  orders={s['orders_by_status']} broker_rejections={s['broker_rejections_by_reason']}")
    print(f"  risk={s['risk_decisions_by_verdict']} risk_rejections={s['risk_rejections_by_reason']}")
    print(f"  minimum-order refusals: risk={m['risk_below_exchange_minimum']}"
          f" broker={m['broker_minimum_filters']} total={m['total']};"
          f" dust positions={s['positions_below_exchange_minimum']}")
    print(f"  days={s['journal_days']} kill_switch={s['kill_switch']}")
    print(f"  btc price return (no costs)={s['benchmarks']['btc_price_return_fraction_no_costs']}")


def main() -> int:
    p = argparse.ArgumentParser(description="Offline paper trading loop (TB-011-D)")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--run-dir", type=Path, required=True)
    p.add_argument("--strategy", choices=sorted(STRATEGIES), default="CASH")
    p.add_argument("--capital", default="10000", help="virtual USDT (D-037)")
    p.add_argument("--start", default="2024-01-01")
    p.add_argument("--end", default="2025-01-01", help="exclusive; at most 2025-01-01")
    p.add_argument("--warmup-from", default="2023-10", help="first data month (YYYY-MM)")
    p.add_argument("--until", default=None, help="pause after this tick (YYYY-MM-DD)")
    p.add_argument("--clear-kill-switch", action="store_true")
    p.add_argument("--verification-200", action="store_true")
    p.add_argument("--capital-scenario", action="append", default=[],
                   choices=sorted(CAPITAL_SCENARIOS),
                   help="extra run with a named capital scenario (TB-017-A)")
    p.add_argument("--filters", type=Path,
                   default=ROOT / "config" / "binance_spot_filters_declared.json")
    args = p.parse_args()
    try:
        filters = load_declared_filters(args.filters)
        start, end = _day(args.start), _day(args.end)
        last_month = (end - timedelta(days=1)).strftime("%Y-%m")
        symbols = [(s, filters.symbols[s].base_asset, filters.symbols[s].quote_asset)
                   for s in ("BTCUSDT", "ETHUSDT")]
        candles, dataset = load_hourly_candles(args.data_dir, symbols, args.warmup_from,
                                               last_month)
        until = None if args.until is None else _day(args.until)
        runs = [("main", Decimal(args.capital), args.run_dir)]
        if args.verification_200:
            runs.append(("200 USDT", Decimal("200"),
                         args.run_dir.with_name(args.run_dir.name + "-200usdt")))
        for name in dict.fromkeys(args.capital_scenario):
            scenario = get_capital_scenario(name)
            runs.append((f"{name} {scenario.capital_quote} USDT", scenario.capital_quote,
                         args.run_dir.with_name(f"{args.run_dir.name}-{name.lower()}")))
        for label, capital, run_dir in runs:
            cfg = PaperConfig(args.strategy, start, end, capital=capital)
            summary = run_paper(cfg, filters, candles, run_dir, until=until,
                                clear_kill_switch=args.clear_kill_switch,
                                dataset_sha256=dataset)
            _print(label, summary)
            print(f"  files: {run_dir}")
    except PaperIntegrityError as exc:
        print(f"HALTED (INTEGRITY kill switch): {exc}")
        return 3
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print(f"dataset_sha256={dataset}")
    print("OFFLINE SIMULATION; NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
