"""TB-RES-003 C1-3: run the pre-registered funding-carry study (single run).

Rules, grid and gates are fixed in
docs/research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md (D-039). Reads only
public archives already on disk (Spot 1h, USD-M funding, perpetual and mark
price 1h); 2025+ is refused. The perpetual is historical DATA: no key, no
account, no order, D-001 unchanged. Writes a JSON report and appends the 12
variants to the research ledger.

  $env:PYTHONPATH = "src;."
  python research/run_tb_res003.py --data-dir C:\\TraderBinanceData\\tb010 `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb-res003.json
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

import numpy as np

from research.run_tb010_d1 import START_MS as D4_START_MS
from research.run_tb010_d4 import TEST_FROM_MS
from research.tb010.evaluate import summary as d4_summary
from research.tb010.exposure import ExposureConfig, evaluate_exposure
from research.tb010.panel import load_panel
from research.tb_res003.carry import (
    CarryConfig, _ffill, build_signals, hold_mask, load_market, metrics, shifted_gate,
    simulate, with_costs,
)
from trader_binance.overfitting import (
    deflated_sharpe, probability_of_backtest_overfitting, sharpe_stats,
)
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)

FAMILY = "tb_res003_c1_funding_carry"
STUDY = "TB-RES-003"
N_PREREGISTERED = 85
D4_ARCHIVED = {"variant": "btc_sma50_novol", "sharpe": 1.521829359652933,
               "max_drawdown": 0.5847134577666555}
D4_TOL = {"sharpe": 0.05, "max_drawdown": 0.02}
UNIVERSES = {"BTC": ("BTCUSDT",), "BTC+ETH": ("BTCUSDT", "ETHUSDT"), "TOP10": None}
MIN_PERP = (("BTCUSDT", 100.0), ("ETHUSDT", 20.0))
SEED = 20261206
WEEK_MS = 7 * 86_400_000


def variants():
    for u in UNIVERSES:
        for e in ("ALWAYS", "GATED"):
            for lev in (1, 2):
                vid = f"c1_{u.lower().replace('+', '')}_{e.lower()}_l{lev}"
                cfg = CarryConfig(universe=UNIVERSES[u], top_n=10, entry=e, leverage=float(lev))
                params = (("universe", u), ("entry", e), ("leverage", str(lev)),
                          ("gate", "enter>=10%a.a. 7d, exit<0"), ("margin_floor", "0.5"),
                          ("maintenance", "0.01"))
                yield vid, u, e, lev, cfg, params


def weekly_log(res) -> dict[int, float]:
    out: dict[int, float] = {}
    for t, r in zip(res.times_ms.tolist(), np.log1p(res.returns).tolist()):
        k = t // WEEK_MS
        out[k] = out.get(k, 0.0) + r
    return out


def corr(a: np.ndarray, b: np.ndarray) -> float:
    if a.size < 3 or a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--ledger", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--null-draws", type=int, default=1000)
    p.add_argument("--no-ledger", action="store_true", help="dry run: do not append trials")
    p.add_argument("--synthetic-smoke", action="store_true",
                   help="generated data only: skip the D4 stop rule and the ledger")
    args = p.parse_args()
    t_start = time.time()

    market = load_market(args.data_dir)
    sig = build_signals(market, CarryConfig(universe=None))
    hours = sig.hours
    print(f"{STUDY}: {len(market.symbols)} symbols, {market.grid_ms.size} hours, "
          f"{hours.size} decision days, dataset {market.dataset_sha256[:12]}")

    # ---- benchmarks: BTC buy-and-hold on the same decision times, D4 sma50 BTC
    btc = market.col("BTCUSDT")
    sc = _ffill(market.spot_close)[:, btc]
    btc_px = np.append(sc[hours - 1], sc[int(hours[-1]) + 23])
    btc_ret = btc_px[1:] / btc_px[:-1] - 1
    d4_panel = load_panel(args.data_dir, symbols=["BTCUSDT", "ETHUSDT"], start_ms=D4_START_MS)
    d4_res, _ = evaluate_exposure(d4_panel, ExposureConfig(sma_days=50, vol_target=0.0,
                                                           assets=("BTCUSDT",), null_draws=1),
                                  TEST_FROM_MS)
    d4s = d4_summary(d4_res, d4_panel.grid_ms)["strategy"]
    d4_diff = {k: abs(d4s[k] - D4_ARCHIVED[k]) for k in D4_TOL}
    d4_ok = all(d4_diff[k] <= D4_TOL[k] for k in D4_TOL)
    d4_by_t = dict(zip(d4_panel.grid_ms[d4_res.times].tolist(), d4_res.strategy.tolist()))
    print(f"  D4 sma50 BTC reproduced: sharpe={d4s['sharpe']:.4f} dd={d4s['max_drawdown']:.4f}"
          f" (archived {D4_ARCHIVED['sharpe']:.4f}/{D4_ARCHIVED['max_drawdown']:.4f}) "
          f"-> {'OK' if d4_ok else 'DIVERGENT'}")
    times = market.grid_ms[hours]
    years = np.array([int(str(np.datetime64(int(t), "ms").astype("datetime64[Y]")))
                      for t in times])
    d4_ret = np.array([d4_by_t.get(int(t), np.nan) for t in times])

    report: dict = {
        "study": STUDY, "family": FAMILY, "dataset_sha256": market.dataset_sha256,
        "window": ["2020-01-01", "2024-12-31"], "symbols_loaded": len(market.symbols),
        "decision_days": int(hours.size), "coverage": market.coverage,
        "eligible_days_per_symbol_top": {},
        "d4_reproduction": {"summary": d4s, "archived": D4_ARCHIVED, "abs_diff": d4_diff,
                            "within_tolerance": d4_ok},
        "btc_hold": {"total_return": float(btc_px[-1] / btc_px[0] - 1)},
        "variants": [],
    }
    elig_days = sig.eligible.sum(axis=0)
    report["eligible_days_per_symbol_top"] = {
        market.symbols[j]: int(elig_days[j]) for j in np.argsort(-elig_days)[:25]}
    if args.synthetic_smoke:
        args.no_ledger = True
    if not d4_ok and not args.synthetic_smoke:
        report["verdict"] = "STOPPED_D4_REPRODUCTION_DIVERGENT"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("STOPPED: D4 reproduction diverged; nothing written to the ledger")
        return 1

    prior = read_trials(args.ledger)
    grid = list(variants())
    known = {r.variant_key for r in prior}
    n_ledger = count_variants(prior) + sum(1 for v, *_ in grid if (FAMILY, v) not in known)
    n_total = max(N_PREREGISTERED, n_ledger)
    print(f"  N: pre-registered {N_PREREGISTERED}, ledger after this study {n_ledger}; "
          f"DSR uses {n_total}")

    rows, per_week, results = [], {}, {}
    for vid, u, e, lev, cfg, params in grid:
        t_v = time.time()
        hold = hold_mask(market, sig, cfg)
        runs = {sc_: simulate(market, with_costs(cfg, sc_), hours, hold)
                for sc_ in ("base", "adverse", "severe")}
        base = runs["base"]
        results[vid] = (cfg, base)
        m = metrics(base)
        row = {"variant_id": vid, "universe": u, "entry": e, "leverage": lev,
               "params": dict(params), "_params": params,
               "base": m, "decomposition": base.decomposition, "counts": base.counts,
               "time_invested": float(hold.any(axis=1).mean()),
               "mean_slices_held": float(hold.sum(axis=1).mean()),
               "adverse": metrics(runs["adverse"]), "severe": metrics(runs["severe"])}
        # gate 5: correlations with BTC hold and D4 sma50 BTC, all days and 2022
        r = base.returns
        ok = ~np.isnan(d4_ret)
        y22 = years == 2022
        row["correlation"] = {
            "btc_all": corr(r, btc_ret), "btc_2022": corr(r[y22], btc_ret[y22]),
            "d4_all": corr(r[ok], d4_ret[ok]), "d4_2022": corr(r[ok & y22], d4_ret[ok & y22]),
            "d4_days": int(ok.sum())}
        # gate 6: amplitude
        if cfg.universe == ("BTCUSDT",):
            alt = replace(cfg, universe=("ETHUSDT",))
            wo_sym = "ETHUSDT (same rule)"
        else:
            top_sym = max(base.contribution, key=base.contribution.get) if base.contribution \
                else ""
            alt = replace(cfg, exclude=(top_sym,))
            wo_sym = f"without {top_sym}"
        alt_res = simulate(market, with_costs(alt, "base"), hours, hold_mask(market, sig, alt))
        row["amplitude"] = {"rule": wo_sym,
                            "total_return": float(alt_res.equity[-1] / alt_res.equity[0] - 1)}
        row["top_contributors"] = dict(sorted(base.contribution.items(),
                                              key=lambda kv: -kv[1])[:5])
        row["_stats"] = sharpe_stats(np.log1p(r).tolist())
        per_week[vid] = weekly_log(base)
        rows.append(row)
        print(f"  {vid:24} ann={m['annualized_return']:+.4f} sharpe={m['sharpe']:.2f} "
              f"dd={m['max_drawdown']:.3f} liq={base.counts['liquidations']} "
              f"({time.time() - t_v:.0f}s)")

    # gate 8: GATED vs ALWAYS and random-time null
    by_id = {r["variant_id"]: r for r in rows}
    for row in rows:
        if row["entry"] != "GATED":
            continue
        cfg, base = results[row["variant_id"]]
        twin = by_id[row["variant_id"].replace("_gated_", "_always_")]
        rng = np.random.default_rng(SEED)
        base_cfg = with_costs(cfg, "base")
        null = np.zeros(args.null_draws)
        for i in range(args.null_draws):
            g = shifted_gate(sig.gated, rng)
            res = simulate(market, base_cfg, hours, hold_mask(market, sig, cfg, gate=g))
            null[i] = metrics(res)["sharpe"]
        s = row["base"]["sharpe"]
        row["filter"] = {"always_sharpe": twin["base"]["sharpe"],
                         "null_p_value": float((np.sum(null >= s) + 1) / (null.size + 1)),
                         "null_sharpe_p95": float(np.quantile(null, 0.95)),
                         "null_draws": int(null.size)}
        print(f"  {row['variant_id']:24} null p={row['filter']['null_p_value']:.3f}")

    names = [r["variant_id"] for r in rows]
    common = sorted(set.intersection(*(set(per_week[v]) for v in names)))
    pbo = probability_of_backtest_overfitting(
        tuple(tuple(per_week[v][w] for v in names) for w in common), 16).pbo
    trial_sharpes = [r["_stats"].sharpe for r in rows]
    report.update({"n_total": n_total, "n_preregistered": N_PREREGISTERED,
                   "n_ledger_after": n_ledger, "pbo": pbo})

    at = datetime.now(timezone.utc)
    for row in rows:
        st = row.pop("_stats")
        params = row.pop("_params")
        dsr = deflated_sharpe(st, trial_sharpes, n_total)
        dsr85 = deflated_sharpe(st, trial_sharpes, N_PREREGISTERED)
        b, c = row["base"], row["correlation"]
        gates = {
            "1_return_base_ge_4pct_and_adverse_positive":
                b["annualized_return"] >= 0.04 and row["adverse"]["annualized_return"] > 0,
            "2_dd_le_15pct_worst30_ge_m8pct_no_liquidation":
                b["max_drawdown"] <= 0.15 and b["worst_30d"] >= -0.08
                and row["counts"]["liquidations"] == 0,
            "3_dsr_ge_095": dsr >= 0.95,
            "4_pbo_lt_025": pbo < 0.25,
            "5_corr_le_030_btc_d4_all_and_2022": all(
                (not math.isnan(c[k])) and c[k] <= 0.30
                for k in ("btc_all", "btc_2022", "d4_all", "d4_2022")),
            "6_amplitude_positive": row["amplitude"]["total_return"] > 0,
            "7_both_halves_positive_no_year_below_m5pct":
                b["half_2020_2022"] > 0 and b["half_2023_2024"] > 0
                and min(b["by_year"].values()) >= -0.05,
        }
        if row["entry"] == "GATED":
            f = row["filter"]
            gates["8_gated_beats_always_and_null"] = (b["sharpe"] > f["always_sharpe"]
                                                      and f["null_p_value"] < 0.05)
        verdict = "PASSED_GATES" if all(gates.values()) else "REJECTED"
        row.update({"deflated_sharpe": dsr, "deflated_sharpe_n85": dsr85, "gates": gates,
                    "verdict": verdict})
        report["variants"].append(row)
        if not args.no_ledger:
            append_trial(args.ledger, TrialRecord(
                at, FAMILY, row["variant_id"], params, market.dataset_sha256, STUDY,
                TrialOutcome.PASSED_GATES if verdict == "PASSED_GATES" else TrialOutcome.REJECTED,
                f"TB-RES-003 single pre-registered run; {verdict}"))

    # funding ceiling per universe (ALWAYS mask, no costs, no basis, capital split)
    ceiling = {}
    for u, syms in UNIVERSES.items():
        cfg = CarryConfig(universe=syms, top_n=10)
        hold = hold_mask(market, sig, cfg)
        raw = float((hold * sig.funding_day).sum(axis=1).mean() / cfg.slices * 365)
        ceiling[u] = {"raw_funding_annualized_on_notional": raw,
                      "l1": raw * 1 / 2, "l2": raw * 2 / 3}
    report["funding_ceiling"] = ceiling

    # execution with 200 USDT (reported apart; does not pass or fail)
    ranked = sorted(report["variants"], key=lambda r: r["base"]["annualized_return"])
    small = {}
    for tag, row in (("best", ranked[-1]), ("worst", ranked[0])):
        cfg = results[row["variant_id"]][0]
        c200 = replace(with_costs(cfg, "base"), capital=200.0, min_spot=5.0,
                       min_perp=MIN_PERP, min_perp_default=5.0)
        res = simulate(market, c200, hours, hold_mask(market, sig, cfg))
        att = res.counts["entry_attempts"]
        refused = res.counts["refused_min_order"]
        share = refused / att if att else 0.0
        small[tag] = {"variant_id": row["variant_id"], "metrics": metrics(res),
                      "counts": res.counts, "decomposition": res.decomposition,
                      "refused_share": share, "inviable_200_usdt": share > 0.20}
    report["execution_200_usdt"] = small
    report["runtime_seconds"] = round(time.time() - t_start, 1)
    report["verdict"] = ("FAMILY_ARCHIVED_NO_VARIANT_PASSED"
                         if all(r["verdict"] == "REJECTED" for r in report["variants"])
                         else "SOME_VARIANT_PASSED_GATES")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True, default=float) + "\n",
                        encoding="utf-8")
    print(f"PBO = {pbo:.3f}; N = {n_total}; report -> {args.out}")
    for r in report["variants"]:
        failed = [g for g, ok in r["gates"].items() if not ok]
        print(f"  {r['variant_id']:24} DSR={r['deflated_sharpe']:.3f} {r['verdict']} {failed}")
    for tag, v in small.items():
        print(f"  200 USDT {tag} {v['variant_id']}: refused {v['refused_share']:.1%} "
              f"ann={v['metrics']['annualized_return']:+.4f}")
    print(f"VERDICT: {report['verdict']} ({report['runtime_seconds']} s)")
    print("NO ORDERS, NO KEYS, PERPETUAL AS DATA ONLY, 2025+ SEALED; "
          "PASSED_GATES IS NOT AN AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
