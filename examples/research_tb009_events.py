"""TB-009-E: P5 gates 1-3 (setups alone, Fibonacci vs placebo, regime) offline.

Reads checksum-verified monthly archives already collected (no download here):

  $env:PYTHONPATH = "src"
  # collect first (anonymous public archives, D-012), per symbol and interval:
  python examples/collect_binance_spot_history.py --allow-public-download --gap-tolerant `
    --symbol BTCUSDT --base BTC --quote USDT --interval 15m `
    --from 2019-01 --to 2024-12 --data-dir C:\\TraderBinanceData\\spot
  # then:
  python examples/research_tb009_events.py --data-dir C:\\TraderBinanceData\\spot `
    --ledger C:\\TraderBinanceData\\reports\\ledger-copy.jsonl `
    --report-out C:\\TraderBinanceData\\reports\\tb009e-report.json

Intervals 15m/1h/4h read 2019-01..2024-12 (2019 = read-only warmup), 1d reads
2018-01..2024-12 (2018-19 calibrate the regime). 2025 is SEALED and refused.
Every setup x interval tried is appended to --ledger (controls included).
No API keys, account, orders or financial authorization.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from trader_binance.kline_archive import dataset_sha256, load_months
from trader_binance.research_ledger import TrialOutcome, TrialRecord, append_trial
from trader_binance.tb009_research import (
    event_check, fibonacci_beats_placebo, p5_setups, regime_check, verdict_text,
)

SYMBOLS = (("BTCUSDT", "BTC"), ("ETHUSDT", "ETH"))
INTERVALS = ("15m", "1h", "4h", "1d")


def months(first: str, last: str) -> tuple[str, ...]:
    y, m = map(int, first.split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= last:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return tuple(out)


def main() -> int:
    p = argparse.ArgumentParser(description="TB-009-E P5 gates 1-3 (offline)")
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--report-out", type=Path, required=True)
    p.add_argument("--intervals", default=",".join(INTERVALS))
    p.add_argument("--draws", type=int, default=1000)
    args = p.parse_args()
    report: dict = {"schema": "TB-009-E-REPORT/v1", "preregistration": "TB-009-D (D-023)",
                    "warnings": ["UNVERIFIED_SIDECAR_ORIGIN", "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED",
                                 "IDEALIZED_NEXT_OPEN_FILLS", "NOT_A_PROFITABILITY_CLAIM",
                                 "NO_TRADING_AUTHORIZATION"],
                    "intervals": {}, "regime": {}}
    try:
        all_months = []
        for interval in args.intervals.split(","):
            span = months("2018-01" if interval == "1d" else "2019-01", "2024-12")
            histories = []
            info = {}
            for symbol, base in SYMBOLS:
                loaded = load_months(args.data_dir, symbol, interval, span,
                                     base_asset=base, quote_asset="USDT")
                all_months.extend(loaded)
                candles = tuple(c for m in loaded for c in m.candles)
                histories.append(candles)
                info[symbol] = {
                    "candles": len(candles),
                    "missing_slots": sum(m.missing_slots for m in loaded),
                    "dropped": sum(sum(m.dropped.values()) for m in loaded),
                    "dataset_sha256": dataset_sha256(loaded),
                }
                if interval == "1d":
                    rc = regime_check(candles)
                    report["regime"][symbol] = {
                        "direction_threshold": str(rc.thresholds.direction_change),
                        "volatility_threshold": str(rc.thresholds.volatility_atr_fraction),
                        "calibrated_until": rc.thresholds.calibrated_until.isoformat(),
                        "by_period": [{"period": n, "mean_fwd20_up": u, "mean_fwd20_down": d,
                                       "n_up": nu, "n_down": nd}
                                      for n, u, d, nu, nd in rc.by_period],
                        "median_duration_bars": rc.median_duration,
                        "gate3_pass": rc.passed,
                    }
                    print(f"regime {symbol}: gate3={'PASS' if rc.passed else 'FAIL'} "
                          f"median_duration={rc.median_duration}")
            checks = {}
            for setup in p5_setups():
                t0 = time.time()
                check = event_check(tuple(histories), setup, interval, draws=args.draws)
                checks[setup.setup_id] = check
                print(verdict_text(check), f"({time.time() - t0:.0f}s)", flush=True)
            fib_ok = fibonacci_beats_placebo(checks["fib_pullback"], checks["fib_placebo"])
            sha = dataset_sha256(tuple(m for m in all_months if m.interval == interval))
            entry = {"data": info, "dataset_sha256": sha, "gate2_fib_beats_placebo": fib_ok,
                     "setups": {}}
            for sid, check in checks.items():
                r = check.result
                entry["setups"][sid] = {
                    "events": len(r.events), "mean_r": r.mean_r, "win_rate": r.win_rate,
                    "null_mean_r": r.null_mean_r, "percentile": r.percentile,
                    "verdict_gate1": r.verdict.value, "exits": check.exits,
                }
                outcome = {"PASS": TrialOutcome.PASSED_GATES,
                           "FAIL": TrialOutcome.REJECTED}.get(r.verdict.value,
                                                              TrialOutcome.INCONCLUSIVE)
                append_trial(args.ledger, TrialRecord(
                    datetime.now(timezone.utc), "confluence_setup", f"{sid}@{interval}",
                    (("setup", sid), ("interval", interval), ("max_hold", "10d"),
                     ("lookback", "300"), ("costs_bps", "10+5")),
                    sha, f"TB-009-E event study {interval} 2020-01..2024-12 BTC+ETH",
                    outcome, f"gate1 {r.verdict.value}; control" if sid == "fib_placebo"
                    else f"gate1 {r.verdict.value}",
                ))
            report["intervals"][interval] = entry
            print(f"{interval}: gate2 fib>placebo = {fib_ok}", flush=True)
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        with args.report_out.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print("TB-009-E P5 gates 1-3: COMPLETE OFFLINE RESEARCH (not a profitability claim)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
