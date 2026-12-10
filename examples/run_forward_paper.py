"""TB-016-A: FORWARD paper trading over public 1h candles after 2026-10-31.

Owner's machine, once a day (after 00:00 UTC). Step 1 collects the new
public files (anonymous HTTPS GET to data.binance.vision only, explicit
opt-in); step 2 resumes the four simulated accounts up to the last day with
data for BTC and ETH, and rewrites the A/B report.

  $env:PYTHONPATH = "src"
  python examples/run_forward_paper.py collect --allow-public-download `
    --data-dir C:\\TraderBinanceData\\forward --seen-warmup
  python examples/run_forward_paper.py run --data-dir C:\\TraderBinanceData\\forward `
    --run-root C:\\TraderBinanceData\\paper\\forward-2026-11 --seen-warmup

--seen-warmup (D-052, Owner card 2026-12-10): also reads the monthly files of
2026-09 and 2026-10, already opened in the TB-RES-003 judge, ONLY to warm the
daily indicators; the first tick is still 2026-11-01. Without it the daily
indicators warm up on forward data only.

Arms (protocol TB-016-A, fixed before the run; 10,000 USDT virtual each):
  CASH, BUY_HOLD_BTC, D4_MA50 (rejected, D-034, reference only), and
  BUY_HOLD_BTC + D4_SMA50 veto filter (arm B of the TB-015-A comparison
  whose arm A is BUY_HOLD_BTC). The A/B report goes to <run-root>/ab-report.json
  (open it in the UI page "Conta simulada", tab "A/B de filtro").

Kill switch: a file named KILL_SWITCH in an arm's directory; clear with
--clear-kill-switch after removing it. Exit codes: 0 ok, 2 blocked, 3 INTEGRITY.

No API key, account, SDK, private endpoint or order. Virtual capital only.
"""
import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples"))

from trader_binance.filter_ab import ManifestMismatch, render_report  # noqa: E402
from trader_binance.forward_public_data import (  # noqa: E402
    FORWARD_FROM, ForwardResult, collect_forward, load_forward_candles,
)
from trader_binance.paper_broker import load_declared_filters  # noqa: E402
from trader_binance.paper_loop import (  # noqa: E402
    PaperConfig, PaperIntegrityError, run_paper,
)

UTC = timezone.utc
PROTOCOL_END = "2027-05-01"  # exclusive (TB-016-A protocol, 6 months)
ARMS = (("A-BUY_HOLD_BTC", "BUY_HOLD_BTC", None),
        ("B-BUY_HOLD_BTC-D4_SMA50", "BUY_HOLD_BTC", "D4_SMA50"),
        ("CASH", "CASH", None),
        ("D4_MA50", "D4_MA50", None))
FILTERS = ROOT / "config" / "binance_spot_filters_declared.json"


def _day(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)


def collect(args) -> int:
    from collect_tb010_public_data import fetch  # same anonymous GET, same host check

    if not args.allow_public_download:
        print("BLOCKED: pass --allow-public-download (anonymous public files only)")
        return 2
    through = (date.fromisoformat(args.through) if args.through
               else datetime.now(UTC).date() - timedelta(days=1))

    def show(r: ForwardResult) -> None:
        print(f"{r.status:27s} {r.item.zip_name} candles={r.candles}"
              + (f" dropped={dict(r.dropped)}" if r.dropped else ""))

    try:
        results = collect_forward(args.data_dir, through, fetch,
                                  seen_warmup=args.seen_warmup, progress=show)
    except (OSError, ValueError) as exc:
        print(f"BLOCKED: {exc}")
        return 2
    missing = [r.item.zip_name for r in results if r.status == "MISSING_UPSTREAM"]
    print(f"files={len(results)} missing_upstream={len(missing)} through={through}")
    return 0


def run(args) -> int:
    filters = load_declared_filters(args.filters)
    symbols = [(s, filters.symbols[s].base_asset, filters.symbols[s].quote_asset)
               for s in ("BTCUSDT", "ETHUSDT")]
    warmup = "SEEN_2026-09_2026-10_D-052" if args.seen_warmup else "NONE"
    start, end = _day(args.start), _day(args.end)
    through = (date.fromisoformat(args.through) if args.through
               else datetime.now(UTC).date() - timedelta(days=1))
    try:
        candles, last_day = load_forward_candles(args.data_dir, symbols,
                                                 seen_warmup=args.seen_warmup, through=through)
        if last_day is None or last_day < start.date():
            print(f"BLOCKED: no forward day with data for every symbol (last={last_day})")
            return 2
        until = min(datetime.combine(last_day + timedelta(days=1), datetime.min.time(),
                                     tzinfo=UTC), end)
        label = f"FORWARD_GROWING:spot_1h:BTCUSDT,ETHUSDT:warmup={warmup}"
        for name, strategy, flt in ARMS:
            cfg = PaperConfig(strategy, start, end, capital=Decimal(args.capital),
                              entry_filter=flt, window="FORWARD", warmup_data=warmup)
            s = run_paper(cfg, filters, candles, args.run_root / name, until=until,
                          clear_kill_switch=args.clear_kill_switch, dataset_sha256=label)
            print(f"[{name}] status={s['status']} last_tick={s['last_tick_utc']}"
                  f" equity={s['equity_marked_quote']} return={s['return_fraction']}"
                  f" max_dd={s['max_drawdown_fraction_marked']}"
                  f" kill_switch={s['kill_switch']}")
        text = render_report(args.run_root / ARMS[0][0], args.run_root / ARMS[1][0],
                             null_draws=args.null_draws)
    except ManifestMismatch as exc:
        print(f"REFUSED: {exc}")
        return 2
    except PaperIntegrityError as exc:
        print(f"HALTED (INTEGRITY kill switch): {exc}")
        return 3
    except (OSError, ValueError, KeyError) as exc:
        print(f"BLOCKED: {exc}")
        return 2
    out = args.run_root / "ab-report.json"
    out.write_text(text, encoding="utf-8", newline="\n")
    report = json.loads(text)
    cost = report["decision_cost"]
    print(f"A/B: decision cost fixed={cost['fixed_value']['difference_quote']}"
          f" portfolio={cost['portfolio']['difference_quote']}"
          f" null p={report['null_random_skip']['p_value']}")
    print(f"data through {last_day} (UTC); wrote {out}")
    print("SIMULATED FORWARD PAPER TRADING; NO VERDICT; NO TRADING AUTHORIZATION")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Forward paper trading (TB-016-A)")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--allow-public-download", action="store_true")
    c.add_argument("--data-dir", type=Path, required=True)
    c.add_argument("--through", help="last closed UTC day (default yesterday)")
    c.add_argument("--seen-warmup", action="store_true")
    r = sub.add_parser("run")
    r.add_argument("--data-dir", type=Path, required=True)
    r.add_argument("--run-root", type=Path, required=True)
    r.add_argument("--seen-warmup", action="store_true")
    r.add_argument("--start", default=FORWARD_FROM.isoformat())
    r.add_argument("--end", default=PROTOCOL_END, help="exclusive")
    r.add_argument("--through", help="last UTC day to use (default yesterday)")
    r.add_argument("--capital", default="10000", help="virtual USDT (D-037)")
    r.add_argument("--null-draws", type=int, default=10000)
    r.add_argument("--clear-kill-switch", action="store_true")
    r.add_argument("--filters", type=Path, default=FILTERS)
    args = p.parse_args()
    return collect(args) if args.cmd == "collect" else run(args)


if __name__ == "__main__":
    raise SystemExit(main())
