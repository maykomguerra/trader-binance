"""TB-RES-003 judge: the 4 carry variants that passed, run ONCE on 2025-01..2026-10.

Opened by the Owner (decision card, 2026-12-07; D-046). Criteria J1-J5 are
fixed in docs/research/TB-RES-003-JUDGE-PROTOCOL.md BEFORE any 2025-2026 file
was downloaded. The variants are frozen: their configuration hash must match
FROZEN_CONFIG_SHA256 or the run stops. Public archives only, BTC/ETH, read
from a separate judge folder; no key, no account, no order; perpetual as data.

  $env:PYTHONPATH = "src;."
  python research/run_tb_res003_judge.py --open-judge `
    --data-dir C:\\TraderBinanceData\\judge_tb_res003 `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb-res003-judge.json
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from research.tb010.exposure import ExposureConfig, evaluate_exposure
from research.tb010.panel import load_panel
from research.tb_res003.carry import (
    JUDGE_END_MS, JUDGE_START_MS, CarryConfig, _ffill, build_signals, hold_mask,
    load_market, metrics, simulate, with_costs,
)
from trader_binance.research_ledger import TrialOutcome, TrialRecord, append_trial

FAMILY = "tb_res003_c1_funding_carry"
STUDY = "TB-RES-003-JUDGE"
VALIDATION_REPORT = Path("docs/research/data/TB-RES-003-report.json")
MARKET_FROM_MS = 1_727_740_800_000     # 2024-10-01: 30-day eligibility warm-up
D4_FROM_MS = 1_719_792_000_000         # 2024-07-01: 50-day SMA warm-up
MIN_PERP = (("BTCUSDT", 100.0), ("ETHUSDT", 20.0))
FROZEN = {  # exactly the PASSED_GATES variants of the 2020-2024 run
    "c1_btc_always_l1": CarryConfig(universe=("BTCUSDT",), entry="ALWAYS", leverage=1.0),
    "c1_btc_always_l2": CarryConfig(universe=("BTCUSDT",), entry="ALWAYS", leverage=2.0),
    "c1_btceth_always_l1": CarryConfig(universe=("BTCUSDT", "ETHUSDT"), entry="ALWAYS",
                                       leverage=1.0),
    "c1_btceth_always_l2": CarryConfig(universe=("BTCUSDT", "ETHUSDT"), entry="ALWAYS",
                                       leverage=2.0),
}
FROZEN_CONFIG_SHA256 = "53c4dde5d25c0bc2ae8c4797ee351402db3f59e70edf56e205cde13052d62072"


def config_digest() -> str:
    body = json.dumps({k: asdict(v) for k, v in FROZEN.items()}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def corr(a: np.ndarray, b: np.ndarray) -> float:
    ok = ~(np.isnan(a) | np.isnan(b))
    a, b = a[ok], b[ok]
    if a.size < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--open-judge", action="store_true", required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-ledger", action="store_true", help="dry run: do not append trials")
    args = p.parse_args()
    t0 = time.time()
    if "judge" not in args.data_dir.name.lower():
        raise SystemExit("BLOCKED: the judge reads only a separate *judge* folder")
    digest = config_digest()
    if digest != FROZEN_CONFIG_SHA256:
        raise SystemExit(f"BLOCKED: frozen variants changed ({digest})")

    validation = {v["variant_id"]: v for v in
                  json.loads(VALIDATION_REPORT.read_text(encoding="utf-8"))["variants"]}
    market = load_market(args.data_dir, symbols=["BTCUSDT", "ETHUSDT"],
                         start_ms=MARKET_FROM_MS, judge=True)
    sig = build_signals(market, CarryConfig(universe=("BTCUSDT",)), start_ms=JUDGE_START_MS,
                        end_ms=JUDGE_END_MS, limit_ms=JUDGE_END_MS)
    hours = sig.hours
    print(f"{STUDY}: {market.grid_ms.size} hours, {hours.size} decision days "
          f"({np.datetime64(int(market.grid_ms[hours[0]]), 'ms')} .. "
          f"{np.datetime64(int(market.grid_ms[hours[-1]]), 'ms')}), dataset "
          f"{market.dataset_sha256[:12]}, frozen {digest[:12]}")

    btc = market.col("BTCUSDT")
    sc = _ffill(market.spot_close)[:, btc]
    last = int(min(market.grid_ms.size, hours[-1] + 24)) - 1
    btc_px = np.append(sc[hours - 1], sc[last])
    btc_ret = btc_px[1:] / btc_px[:-1] - 1
    d4_panel = load_panel(args.data_dir, symbols=["BTCUSDT", "ETHUSDT"], start_ms=D4_FROM_MS,
                          judge=True)
    d4_res, _ = evaluate_exposure(d4_panel, ExposureConfig(sma_days=50, vol_target=0.0,
                                                           assets=("BTCUSDT",), null_draws=1),
                                  JUDGE_START_MS)
    d4_by_t = dict(zip(d4_panel.grid_ms[d4_res.times].tolist(), d4_res.strategy.tolist()))
    d4_ret = np.array([d4_by_t.get(int(t), np.nan) for t in market.grid_ms[hours]])
    report = {"study": STUDY, "family": FAMILY, "dataset_sha256": market.dataset_sha256,
              "frozen_config_sha256": digest, "window": ["2025-01-01", "2026-10-31"],
              "decision_days": int(hours.size), "coverage": market.coverage,
              "btc_hold": {"total_return": float(btc_px[-1] / btc_px[0] - 1)},
              "d4_sma50_btc": {"total_return": float(np.nanprod(1 + d4_ret) - 1)},
              "variants": []}
    at = datetime.now(timezone.utc)
    for vid, cfg in FROZEN.items():
        hold = hold_mask(market, sig, cfg)
        runs = {s: simulate(market, with_costs(cfg, s), hours, hold, end_ms=JUDGE_END_MS,
                            limit_ms=JUDGE_END_MS) for s in ("base", "adverse", "severe")}
        base = runs["base"]
        m = metrics(base)
        adv = metrics(runs["adverse"])
        val_sharpe = validation[vid]["base"]["sharpe"]
        c = {"btc": corr(base.returns, btc_ret), "d4": corr(base.returns, d4_ret)}
        gates = {
            "J1_adverse_return_positive": adv["annualized_return"] > 0,
            "J2_sharpe_ge_05_and_half_validation":
                m["sharpe"] >= 0.5 and m["sharpe"] >= 0.5 * val_sharpe,
            "J3_dd_le_15pct_worst30_ge_m8pct_no_liquidation":
                m["max_drawdown"] <= 0.15 and m["worst_30d"] >= -0.08
                and base.counts["liquidations"] == 0,
            "J4_corr_le_030_btc_and_d4": all(x == x and x <= 0.30 for x in c.values()),
            "J5_base_return_ge_4pct": m["annualized_return"] >= 0.04,
        }
        verdict = "PASSED_JUDGE" if all(gates.values()) else "REJECTED_BY_JUDGE"
        c200 = replace(with_costs(cfg, "base"), capital=200.0, min_spot=5.0,
                       min_perp=MIN_PERP, min_perp_default=5.0)
        r200 = simulate(market, c200, hours, hold, end_ms=JUDGE_END_MS, limit_ms=JUDGE_END_MS)
        att = r200.counts["entry_attempts"]
        share = r200.counts["refused_min_order"] / att if att else 0.0
        row = {"variant_id": vid, "base": m, "adverse": adv, "severe": metrics(runs["severe"]),
               "decomposition": base.decomposition, "counts": base.counts,
               "validation_sharpe": val_sharpe, "correlation": c, "gates": gates,
               "verdict": verdict,
               "execution_200_usdt": {"metrics": metrics(r200), "counts": r200.counts,
                                      "refused_share": share,
                                      "inviable_200_usdt": share > 0.20}}
        report["variants"].append(row)
        print(f"  {vid:22} ann={m['annualized_return']:+.4f} adv={adv['annualized_return']:+.4f} "
              f"sharpe={m['sharpe']:.2f} (val {val_sharpe:.2f}) dd={m['max_drawdown']:.4f} "
              f"liq={base.counts['liquidations']} corr btc={c['btc']:+.2f} d4={c['d4']:+.2f} "
              f"-> {verdict} {[g for g, ok in gates.items() if not ok]}")
        print(f"  {'':22} 200 USDT: refused {share:.1%}, ann="
              f"{row['execution_200_usdt']['metrics']['annualized_return']:+.4f}")
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, vid, (("judge", "2025-01..2026-10"), ("frozen", digest[:16])),
                market.dataset_sha256, STUDY,
                TrialOutcome.PASSED_GATES if verdict == "PASSED_JUDGE" else TrialOutcome.REJECTED,
                f"TB-RES-003 judge, single run (D-046); {verdict}"))
    report["runtime_seconds"] = round(time.time() - t0, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True, default=float) + "\n",
                        encoding="utf-8")
    passed = [r["variant_id"] for r in report["variants"] if r["verdict"] == "PASSED_JUDGE"]
    print(f"JUDGE: {len(passed)}/4 passed {passed}; BTC hold "
          f"{report['btc_hold']['total_return']:+.3f}; report -> {args.out}")
    print("NO ORDERS, NO KEYS, PERPETUAL AS DATA ONLY; THE JUDGE IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
