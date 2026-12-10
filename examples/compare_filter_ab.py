"""TB-015-A: A/B comparison of an entry filter over two offline paper runs.

Owner's machine, 2024 engineering demo (D4 sma50 filter on BUY_HOLD_BTC; the
filter is REJECTED by D-034, data already used: no verdict, N unchanged):

  $env:PYTHONPATH = "src"
  python examples/compare_filter_ab.py --data-dir C:\\TraderBinanceData\\tb010 `
    --run-root C:\\TraderBinanceData\\paper\\ab-2024 --strategy BUY_HOLD_BTC `
    --entry-filter D4_SMA50 --out C:\\TraderBinanceData\\paper\\ab-2024-report.json

Runs (or resumes) arm A = the rule alone and arm B = the same rule with the
veto-only filter, in <run-root>/A-<strategy> and <run-root>/B-<strategy>-<filter>,
then writes the report. Open it in the UI page "Conta simulada", tab
"A/B de filtro", with "Abrir comparação local" (read in the browser).

Compare two existing runs instead:
  python examples/compare_filter_ab.py --a-run DIR --b-run DIR --out FILE

Synthetic fixture for the UI (CI checks it is up to date):
  python examples/compare_filter_ab.py --fixture --write
  python examples/compare_filter_ab.py --fixture --check

Offline only: no download, API, model, credentials, orders or real capital.
"""
import argparse
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples"))

from export_paper_report import FILTERS, _series  # noqa: E402
from trader_binance.entry_filters import ENTRY_FILTERS  # noqa: E402
from trader_binance.filter_ab import ManifestMismatch, render_report  # noqa: E402
from trader_binance.paper_broker import load_declared_filters  # noqa: E402
from trader_binance.paper_loop import (  # noqa: E402
    STRATEGIES, PaperConfig, PaperIntegrityError, load_hourly_candles, run_paper,
)

FIXTURE = ROOT / "frontend" / "src" / "generated" / "tb015-filter-ab.json"
UTC = timezone.utc


def _day(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)


def render_fixture() -> str:
    """SYNTHETIC (not market data), Jan-Feb 2024: BUY_HOLD_BTC alone versus
    BUY_HOLD_BTC + D4_SMA50 (rejected filter, engineering demo only)."""
    first, start, end = (datetime(2023, 11, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC),
                         datetime(2024, 3, 1, tzinfo=UTC))
    candles = {"BTCUSDT": _series("BTCUSDT", "BTC", 40000.0, 1, first, end),
               "ETHUSDT": _series("ETHUSDT", "ETH", 2200.0, 2, first, end)}
    filters = load_declared_filters(FILTERS)
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "a", Path(tmp) / "b"
        for run, flt in ((a, None), (b, "D4_SMA50")):
            run_paper(PaperConfig("BUY_HOLD_BTC", start, end, entry_filter=flt), filters,
                      candles, run, dataset_sha256="SYNTHETIC_TB015A_FIXTURE")
        return render_report(a, b, null_draws=2000)


def _print(report: dict) -> None:
    a, b = report["arms"]["a"], report["arms"]["b"]
    c, cost = report["counts"], report["decision_cost"]
    print(f"filter {report['filter']['name']} ({report['filter']['status']})")
    for name, arm in (("A", a), ("B", b)):
        print(f"  arm {name}: equity={arm['equity_marked_quote']} return={arm['return_fraction']}"
              f" max_dd={arm['max_drawdown_fraction_marked']} fees={arm['fees_estimated_quote']}"
              f" trades={arm['trades']}")
    print(f"  A trades: taken={c['TAKEN']} skipped_by_filter={c['SKIPPED_BY_FILTER']}"
          f" not_taken_path={c['NOT_TAKEN_PATH']} added_in_B={c['ADDED']}")
    print(f"  decision cost fixed value={cost['fixed_value']['difference_quote']}"
          f" (filter {cost['fixed_value']['filter_skips_quote']}, path"
          f" {cost['fixed_value']['path_divergence_quote']});"
          f" portfolio={cost['portfolio']['difference_quote']}")
    n = report["null_random_skip"]
    print(f"  random-skip null p={n['p_value']} quantiles={n['quantiles_quote']}")
    for alert in report["alerts"]:
        print(f"  {alert['level']} {alert['code']}: {alert['message']}")


def main() -> int:
    p = argparse.ArgumentParser(description="A/B comparison of an entry filter (TB-015-A)")
    p.add_argument("--data-dir", type=Path)
    p.add_argument("--run-root", type=Path)
    p.add_argument("--strategy", choices=sorted(STRATEGIES), default="BUY_HOLD_BTC")
    p.add_argument("--entry-filter", choices=sorted(ENTRY_FILTERS), default="D4_SMA50")
    p.add_argument("--capital", default="10000")
    p.add_argument("--start", default="2024-01-01")
    p.add_argument("--end", default="2025-01-01")
    p.add_argument("--warmup-from", default="2023-10")
    p.add_argument("--a-run", type=Path)
    p.add_argument("--b-run", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--null-draws", type=int, default=10000)
    p.add_argument("--fixture", action="store_true")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    p.add_argument("--filters", type=Path,
                   default=ROOT / "config" / "binance_spot_filters_declared.json")
    args = p.parse_args()

    if args.fixture:
        text = render_fixture()
        if args.check:
            if not FIXTURE.exists() or FIXTURE.read_text(encoding="utf-8") != text:
                print(f"{FIXTURE.relative_to(ROOT)} is stale; run --fixture --write")
                return 1
            print("TB-015-A filter A/B fixture is up to date")
        else:
            FIXTURE.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {FIXTURE.relative_to(ROOT)}")
        return 0
    if args.out is None:
        p.error("--out is required")
    try:
        if args.a_run and args.b_run:
            a_dir, b_dir = args.a_run, args.b_run
        else:
            if args.data_dir is None or args.run_root is None:
                p.error("give --data-dir and --run-root, or --a-run and --b-run")
            filters = load_declared_filters(args.filters)
            start, end = _day(args.start), _day(args.end)
            last_month = (end - timedelta(days=1)).strftime("%Y-%m")
            symbols = [(s, filters.symbols[s].base_asset, filters.symbols[s].quote_asset)
                       for s in ("BTCUSDT", "ETHUSDT")]
            candles, dataset = load_hourly_candles(args.data_dir, symbols, args.warmup_from,
                                                   last_month)
            a_dir = args.run_root / f"A-{args.strategy}"
            b_dir = args.run_root / f"B-{args.strategy}-{args.entry_filter}"
            for run, flt in ((a_dir, None), (b_dir, args.entry_filter)):
                cfg = PaperConfig(args.strategy, start, end, capital=Decimal(args.capital),
                                  entry_filter=flt)
                s = run_paper(cfg, filters, candles, run, dataset_sha256=dataset)
                print(f"run {run.name}: status={s['status']} equity={s['equity_marked_quote']}")
            print(f"dataset_sha256={dataset}")
        text = render_report(a_dir, b_dir, null_draws=args.null_draws)
    except ManifestMismatch as exc:
        p.exit(2, f"REFUSED: {exc}\n")
    except PaperIntegrityError as exc:
        p.exit(3, f"HALTED (INTEGRITY kill switch): {exc}\n")
    except (OSError, ValueError, KeyError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    _print(json.loads(text))
    print(f"wrote {args.out}")
    print("OFFLINE SIMULATION; NO VERDICT ON THE FILTER; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
