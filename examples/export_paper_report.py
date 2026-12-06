"""TB-011-E: export the "Conta simulada" report of offline paper runs (offline only).

Owner's machine (after examples/run_offline_paper.py):
  $env:PYTHONPATH = "src"
  python examples/export_paper_report.py --run-dir C:\\TraderBinanceData\\paper\\d4-2024 `
    --out C:\\TraderBinanceData\\paper\\d4-2024-report.json

`<run-dir>-200usdt` (the --verification-200 run) is included automatically
when it exists. Open the UI page "Conta simulada" and load the JSON with
"Abrir relatório local" (read in the browser; nothing is uploaded).

Synthetic fixture committed for the UI (CI checks it is up to date):
  python examples/export_paper_report.py --fixture --write
  python examples/export_paper_report.py --fixture --check

Reads the run files only; writes only --out (or the fixture). No network,
credentials, SDK or orders.
"""
import argparse
import json
import math
import random
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trader_binance.market import Candle, SpotSymbol  # noqa: E402
from trader_binance.paper_broker import load_declared_filters  # noqa: E402
from trader_binance.paper_loop import KILL_FILE, PaperConfig, run_paper  # noqa: E402
from trader_binance.paper_report import build_paper_report  # noqa: E402

BUNDLE_SCHEMA = "TB-PAPER-ACCOUNT-BUNDLE/v1"
FIXTURE = ROOT / "frontend" / "src" / "generated" / "tb011-paper-account.json"
FILTERS = ROOT / "config" / "binance_spot_filters_declared.json"
UTC = timezone.utc
H = timedelta(hours=1)


def render_bundle(run_dirs: list[Path], source: str) -> str:
    accounts = [build_paper_report(d) for d in run_dirs]
    bundle = {"schema": BUNDLE_SCHEMA, "simulated": True, "source": source,
              "accounts": accounts}
    return json.dumps(bundle, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _series(symbol: str, base: str, price: float, seed: int, first: datetime,
            end: datetime) -> tuple:
    rng = random.Random(seed)
    pair = SpotSymbol("BINANCE", symbol, base, "USDT")
    out, t = [], first
    while t < end:
        drift = 0.0004 if (t - first).days < 75 else -0.0005
        new = price * math.exp(drift + rng.gauss(0, 0.006))
        o, c = Decimal(f"{price:.2f}"), Decimal(f"{new:.2f}")
        hi = (max(o, c) * Decimal("1.002")).quantize(Decimal("0.01"))
        lo = (min(o, c) * Decimal("0.998")).quantize(Decimal("0.01"))
        out.append(Candle(pair, H, t, t + H, o, hi, lo, c, Decimal("10"), Decimal("100000"),
                          "synthetic", f"{symbol}:{int(t.timestamp())}", True))
        price, t = new, t + H
    return tuple(out)


def render_fixture() -> str:
    """Deterministic SYNTHETIC runs (not market data), Jan-Feb 2024: D4_MA50
    (rejected, exercise only) with 10,000 and 200 virtual USDT, and
    BUY_HOLD_BTC with the manual kill switch engaged on 2024-02-15."""
    first, start, end = (datetime(2023, 11, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC),
                         datetime(2024, 3, 1, tzinfo=UTC))
    candles = {"BTCUSDT": _series("BTCUSDT", "BTC", 40000.0, 1, first, end),
               "ETHUSDT": _series("ETHUSDT", "ETH", 2200.0, 2, first, end)}
    filters = load_declared_filters(FILTERS)
    with tempfile.TemporaryDirectory() as tmp:
        dirs = []
        for name, capital in (("main", "10000"), ("main-200usdt", "200")):
            run = Path(tmp) / name
            run_paper(PaperConfig("D4_MA50", start, end, capital=Decimal(capital)), filters,
                      candles, run, dataset_sha256="SYNTHETIC_TB011E_FIXTURE")
            dirs.append(run)
        run = Path(tmp) / "kill-switch-demo"
        cfg = PaperConfig("BUY_HOLD_BTC", start, end)
        run_paper(cfg, filters, candles, run, until=datetime(2024, 2, 15, tzinfo=UTC),
                  dataset_sha256="SYNTHETIC_TB011E_FIXTURE")
        (run / KILL_FILE).write_text("operator stop (synthetic demo)\n", encoding="utf-8")
        run_paper(cfg, filters, candles, run, dataset_sha256="SYNTHETIC_TB011E_FIXTURE")
        dirs.append(run)
        return render_bundle(dirs, "SYNTHETIC_FIXTURE")


def main() -> int:
    p = argparse.ArgumentParser(description="Export the simulated account report (TB-011-E)")
    p.add_argument("--run-dir", type=Path, help="paper run directory")
    p.add_argument("--out", type=Path, help="report JSON to write")
    p.add_argument("--fixture", action="store_true", help="synthetic UI fixture")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = p.parse_args()
    if args.fixture:
        expected = render_fixture()
        if args.check:
            if not FIXTURE.exists() or FIXTURE.read_text(encoding="utf-8") != expected:
                print("TB-011-E fixture missing or stale: run "
                      "python examples/export_paper_report.py --fixture --write", file=sys.stderr)
                return 1
            print("TB-011-E fixture verified (synthetic, deterministic)")
            return 0
        if not args.write:
            p.exit(2, "--fixture needs --write or --check\n")
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(expected, encoding="utf-8", newline="\n")
        print(f"Wrote {FIXTURE.relative_to(ROOT)}")
        return 0
    if args.run_dir is None or args.out is None:
        p.exit(2, "--run-dir and --out are required (or use --fixture)\n")
    dirs = [args.run_dir]
    extra = args.run_dir.with_name(args.run_dir.name + "-200usdt")
    if extra.is_dir():
        dirs.append(extra)
    try:
        text = render_bundle(dirs, "LOCAL_PAPER_RUN")
    except (OSError, ValueError, KeyError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    for acc in json.loads(text)["accounts"]:
        a = acc["account"] or {}
        print(f"{acc['run']['run_id']} {acc['run']['strategy']} capital="
              f"{acc['run']['capital_virtual_quote']} status={acc['status']} "
              f"equity={a.get('equity_marked_quote')} reconciled="
              f"{acc['reconciliation']['matches']} alerts={len(acc['alerts'])}")
    print(f"wrote {args.out}")
    print("OFFLINE SIMULATION; NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
