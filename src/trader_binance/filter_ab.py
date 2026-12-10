"""TB-015-A: trade-by-trade A/B comparison of an entry filter (offline only).

Compares two offline paper runs (TB-011-D) that differ ONLY by the entry
filter: arm A is the rule alone, arm B is the same rule with a veto-only
filter (`PaperConfig.entry_filter`). The comparator reads the files the runs
already wrote and produces one JSON report (TB-RES-008 section 4):

- Manifest check: the comparison is REFUSED unless both runs have the same
  strategy, window, capital, symbols, risk policy, declared filters and
  costs, dataset hash, status and last tick, both chains verify and both
  ledgers reconcile; A must have no filter and B must have one.
- Trades are round trips rebuilt from the FILLED orders of each run (entry
  BUY when flat, exit SELL to flat). A trade still open at the end is valued
  at the last ledger mark (OPEN_AT_END, no exit fee).
- Each arm-A trade is matched with arm B by (symbol, entry decision time):
  TAKEN (B entered too), SKIPPED_BY_FILTER (B's filter vetoed it at that
  tick; reason and input hash from B's tick log) or NOT_TAKEN_PATH (B did
  not enter for another reason, e.g. it was still holding after an earlier
  veto changed its path). Any B trade without an A counterpart is ADDED and
  raised as a WARNING: a veto-only filter can add trades only through path
  divergence, never by itself.
- Cost of the decisions at FIXED VALUE (A's sizes): contribution of a trade
  = -(A's net P&L) if B did not take it, else 0. The contributions add up
  exactly to fixed_value_pnl_B - fixed_value_pnl_A. At PORTFOLIO level (B's
  own sizes, which change after every skip): final marked equity B - A.
- Null of random skipping: the same number of arm-A trades skipped at
  random (seeded, deterministic), compared with the filter's decision value.
  The report never gives a verdict; the pre-registration of a filter does.

Read-only: nothing in the run directories is written. The report has no file
system paths and no wall-clock time. No network, model, credentials or orders.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from decimal import Decimal, localcontext
from pathlib import Path

from .paper_report import build_paper_report

REPORT_SCHEMA = "TB-FILTER-AB-REPORT/v1"
PRECISION = 34
NULL_DRAWS = 10000
NULL_SEED = 20261210
MIN_SKIPS_FOR_VERDICT = 30  # TB-RES-008 section 4 item 4 (proposal)
TOP = 5
_ZERO = Decimal(0)
FILTER_KEYS = ("entry_filter", "entry_filter_status")
LIMITS = ("OFFLINE_SIMULATION_ONLY", "NO_VERDICT_DESCRIPTIVE_ONLY",
          "SINGLE_DECLARED_COST_LEVEL", "FEES_ESTIMATED_NOT_OBSERVED",
          "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED", "HISTORICAL_DATA_ONLY_PROVES_ENGINEERING",
          "NO_TRADING_AUTHORIZATION")
NOTICE = ("SIMULADO. Comparação de duas contas virtuais offline; não é veredito sobre o "
          "filtro nem autorização para operar.")


class ManifestMismatch(ValueError):
    """The two runs are not comparable; nothing is reported."""


def _lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def _z(value: Decimal) -> str:
    """Decimal as text; any zero as "0" (no "0E-14")."""
    return "0" if value == 0 else str(value)


_ORDER_REF = re.compile(r"order:tb-[0-9a-f]{32}:")


def ledger_economic_sha256(run_dir: Path) -> str:
    """SHA-256 of the ledger without what differs by construction between two
    runs (the chain link and the client order id, both derived from run_id).
    Equal fingerprints mean the same events: same times, sides, quantities,
    prices, fees, cash and equity, in the same order."""
    digest = hashlib.sha256()
    for line in _lines(Path(run_dir) / "ledger.jsonl"):
        line.pop("prev_sha256", None)
        if isinstance(line.get("reason"), str):
            line["reason"] = _ORDER_REF.sub("order:*:", line["reason"])
        digest.update(json.dumps(line, sort_keys=True, separators=(",", ":")).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def _sec(stamp: str) -> str:
    """Any UTC stamp of the run files, normalized to seconds."""
    return stamp[:19] + "Z"


# --- manifest ---------------------------------------------------------------------

def run_manifest(run_dir: Path) -> dict[str, object]:
    """What must be equal between the two arms (everything but the filter)."""
    run = json.loads((Path(run_dir) / "run.json").read_text(encoding="utf-8"))
    cfg = {k: v for k, v in run["config"].items() if k not in FILTER_KEYS}
    return {"config": cfg, "dataset_sha256": run["dataset_sha256"],
            "filters_verified_against_exchange": run["filters_verified_against_exchange"]}


def check_manifests(a_dir: Path, b_dir: Path, report_a: dict, report_b: dict) -> list[str]:
    """Reasons the runs cannot be compared (empty list: comparable)."""
    problems: list[str] = []
    ma, mb = run_manifest(a_dir), run_manifest(b_dir)
    for key in sorted(set(ma["config"]) | set(mb["config"])):
        if ma["config"].get(key) != mb["config"].get(key):
            problems.append(f"config.{key}")
    for key in ("dataset_sha256", "filters_verified_against_exchange"):
        if ma[key] != mb[key]:
            problems.append(key)
    cfg_a = json.loads((Path(a_dir) / "run.json").read_text(encoding="utf-8"))["config"]
    cfg_b = json.loads((Path(b_dir) / "run.json").read_text(encoding="utf-8"))["config"]
    if "entry_filter" in cfg_a:
        problems.append("arm_a_has_entry_filter")
    if "entry_filter" not in cfg_b:
        problems.append("arm_b_has_no_entry_filter")
    for arm, rep in (("a", report_a), ("b", report_b)):
        if not (rep["integrity"]["chains_verified"] and rep["integrity"]["summary_heads_match"]):
            problems.append(f"arm_{arm}_integrity")
        if not rep["reconciliation"]["matches"]:
            problems.append(f"arm_{arm}_reconciliation")
    if report_a["status"] != report_b["status"]:
        problems.append("status")
    if report_a["last_tick_utc"] != report_b["last_tick_utc"]:
        problems.append("last_tick_utc")
    return problems


# --- trades -------------------------------------------------------------------------

def _last_marks(run_dir: Path) -> dict[str, Decimal]:
    marks: dict[str, Decimal] = {}
    for line in _lines(Path(run_dir) / "ledger.jsonl"):
        if line["kind"] == "MARK":
            for symbol, price in line["prices"]:
                marks[symbol] = Decimal(price)
    return marks


def extract_trades(run_dir: Path) -> list[dict[str, object]]:
    """Round trips from the FILLED orders, in fill order (ledger sequence)."""
    latest: dict[str, dict] = {}
    for line in _lines(Path(run_dir) / "orders.jsonl"):
        latest[line["order"]["client_order_id"]] = line
    fills = sorted((o for o in latest.values() if o["status"] == "FILLED"),
                   key=lambda o: o["ledger_sequence"])
    open_: dict[str, dict] = {}
    trades: list[dict[str, object]] = []
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for o in fills:
            order = o["order"]
            symbol, qty = order["symbol"], Decimal(order["quantity"])
            price, fee = Decimal(o["fill_price"]), Decimal(o["fee_quote"])
            if order["side"] == "BUY":
                if symbol in open_:
                    raise ValueError(f"{symbol}: second BUY while holding (pyramiding)")
                open_[symbol] = {"symbol": symbol,
                                 "entry_decided_utc": _sec(order["decided_at_utc"]),
                                 "entry_fill_utc": _sec(o["updated_at_utc"]),
                                 "quantity": qty, "entry_price": price, "fees": fee,
                                 "exit_qty": _ZERO, "proceeds": _ZERO,
                                 "client_order_id": order["client_order_id"]}
                continue
            t = open_.get(symbol)
            if t is None:
                raise ValueError(f"{symbol}: SELL without an open trade")
            t["exit_qty"] += qty
            t["proceeds"] += qty * price
            t["fees"] += fee
            t["exit_decided_utc"] = _sec(order["decided_at_utc"])
            t["exit_fill_utc"] = _sec(o["updated_at_utc"])
            t["exit_price"] = price
            t["exit_reason"] = order["reason"]
            if t["exit_qty"] >= t["quantity"]:
                trades.append(_close(open_.pop(symbol), "CLOSED"))
        marks = _last_marks(run_dir)
        for symbol in sorted(open_):
            t = open_[symbol]
            remaining = t["quantity"] - t["exit_qty"]
            mark = marks.get(symbol, t["entry_price"])
            t["proceeds"] += remaining * mark
            t.setdefault("exit_decided_utc", None)
            t.setdefault("exit_fill_utc", None)
            t["exit_price"] = mark
            t["exit_reason"] = "MARKED_AT_END"
            trades.append(_close(t, "OPEN_AT_END"))
    trades.sort(key=lambda x: (x["entry_decided_utc"], x["symbol"]))
    return trades


def _close(t: dict, state: str) -> dict[str, object]:
    cost = t["quantity"] * t["entry_price"]
    pnl = t["proceeds"] - cost - t["fees"]
    return {"symbol": t["symbol"], "state": state,
            "entry_decided_utc": t["entry_decided_utc"], "entry_fill_utc": t["entry_fill_utc"],
            "exit_decided_utc": t["exit_decided_utc"], "exit_fill_utc": t["exit_fill_utc"],
            "exit_reason": t["exit_reason"], "quantity": str(t["quantity"]),
            "entry_price": str(t["entry_price"]), "exit_price": str(t["exit_price"]),
            "fees_quote": str(t["fees"]), "net_pnl_quote": str(pnl)}


def filter_decisions(run_dir: Path) -> dict[tuple[str, str], dict[str, object]]:
    """(symbol, tick) -> the FILTER action written by the loop, plus the tick's
    reasons (to explain a NOT_TAKEN_PATH)."""
    out: dict[tuple[str, str], dict[str, object]] = {}
    for line in _lines(Path(run_dir) / "ticks.jsonl"):
        for action in line["actions"]:
            if action["type"] == "FILTER":
                out[(action["symbol"], line["tick_utc"])] = action
    return out


def _tick_reasons(run_dir: Path) -> dict[str, list[str]]:
    return {line["tick_utc"]: line["reasons"]
            for line in _lines(Path(run_dir) / "ticks.jsonl")}


# --- null -----------------------------------------------------------------------------

def random_skip_null(pnls: list[Decimal], skipped: int, observed: Decimal, *,
                     draws: int = NULL_DRAWS, seed: int = NULL_SEED) -> dict[str, object]:
    """Skip `skipped` of the arm-A trades at random, `draws` times. The value
    of a skip set is -(sum of the skipped P&L), as for the filter. One-sided
    p = (1 + #{null >= observed}) / (1 + draws)."""
    n = len(pnls)
    base = {"draws": draws, "seed": seed, "trades": n, "skipped": skipped,
            "observed_decision_value_quote": _z(observed)}
    if skipped == 0 or skipped >= n:
        return {**base, "p_value": None, "quantiles_quote": None,
                "note": "DEGENERATE_NO_RANDOM_ALTERNATIVE"}
    rng = random.Random(seed)
    idx = list(range(n))
    values: list[Decimal] = []
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for _ in range(draws):
            values.append(-sum((pnls[i] for i in rng.sample(idx, skipped)), _ZERO))
    at_least = sum(1 for v in values if v >= observed)
    values.sort()

    def q(p: float) -> str:
        return _z(values[min(draws - 1, int(p * draws))])
    return {**base, "p_value": f"{(1 + at_least) / (1 + draws):.6f}",
            "quantiles_quote": {"p05": q(0.05), "p50": q(0.50), "p95": q(0.95)},
            "note": None}


# --- report ----------------------------------------------------------------------------

def _arm(report: dict, trades: list[dict], run_dir: Path) -> dict[str, object]:
    a = report["account"]
    return {"ledger_economic_sha256": ledger_economic_sha256(run_dir),"run_id": report["run"]["run_id"], "entry_filter": report["run"].get("entry_filter"),
            "equity_marked_quote": a["equity_marked_quote"],
            "return_fraction": a["return_fraction"],
            "max_drawdown_fraction_marked": a["max_drawdown_fraction_marked"],
            "fees_estimated_quote": a["fees"]["estimated_quote"],
            "trades": len(trades),
            "trades_net_pnl_quote": _z(sum((Decimal(t["net_pnl_quote"]) for t in trades),
                                            _ZERO))}


def compare_runs(a_dir: Path, b_dir: Path, *, null_draws: int = NULL_DRAWS,
                 null_seed: int = NULL_SEED) -> dict[str, object]:
    """Build the A/B report. Raises ManifestMismatch if not comparable."""
    a_dir, b_dir = Path(a_dir), Path(b_dir)
    rep_a, rep_b = build_paper_report(a_dir), build_paper_report(b_dir)
    problems = check_manifests(a_dir, b_dir, rep_a, rep_b)
    if problems:
        raise ManifestMismatch("runs are not comparable: " + ", ".join(problems))
    run_b = json.loads((b_dir / "run.json").read_text(encoding="utf-8"))["config"]
    trades_a, trades_b = extract_trades(a_dir), extract_trades(b_dir)
    decisions = filter_decisions(b_dir)
    reasons_b = _tick_reasons(b_dir)
    b_by_key = {(t["symbol"], t["entry_decided_utc"]): t for t in trades_b}
    used: set[tuple[str, str]] = set()
    rows: list[dict[str, object]] = []
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for i, t in enumerate(trades_a, 1):
            key = (t["symbol"], t["entry_decided_utc"])
            pnl = Decimal(t["net_pnl_quote"])
            decision = decisions.get(key)
            if key in b_by_key:
                status, contribution = "TAKEN", _ZERO
                used.add(key)
            elif decision is not None and not decision["allow"]:
                status, contribution = "SKIPPED_BY_FILTER", -pnl
            else:
                status, contribution = "NOT_TAKEN_PATH", -pnl
            b_trade = b_by_key.get(key)
            rows.append({
                "id": f"A{i:04d}", **t, "in_b": status,
                "filter_allow": None if decision is None else decision["allow"],
                "filter_reason": None if decision is None else decision["reason"],
                "filter_input_sha256": None if decision is None else decision["input_sha256"],
                "filter_input_summary": None if decision is None
                else decision["input_summary"],
                "b_reasons_at_entry_tick": [] if status != "NOT_TAKEN_PATH"
                else reasons_b.get(t["entry_decided_utc"], []),
                "b_quantity": None if b_trade is None else b_trade["quantity"],
                "b_net_pnl_quote": None if b_trade is None else b_trade["net_pnl_quote"],
                "contribution_fixed_value_quote": _z(contribution)})
        added = [{"id": f"B{i:04d}", **t} for i, t in enumerate(trades_b, 1)
                 if (t["symbol"], t["entry_decided_utc"]) not in used]
        pnl_a = sum((Decimal(r["net_pnl_quote"]) for r in rows), _ZERO)
        pnl_b_fixed = sum((Decimal(r["net_pnl_quote"]) for r in rows if r["in_b"] == "TAKEN"),
                          _ZERO)
        contrib = {s: sum((Decimal(r["contribution_fixed_value_quote"]) for r in rows
                           if r["in_b"] == s), _ZERO)
                   for s in ("SKIPPED_BY_FILTER", "NOT_TAKEN_PATH")}
        total = contrib["SKIPPED_BY_FILTER"] + contrib["NOT_TAKEN_PATH"]
        if total != pnl_b_fixed - pnl_a:
            raise ArithmeticError("contributions do not add up to the fixed-value difference")
        skipped = [r for r in rows if r["in_b"] == "SKIPPED_BY_FILTER"]
        null = random_skip_null([Decimal(r["net_pnl_quote"]) for r in rows], len(skipped),
                                contrib["SKIPPED_BY_FILTER"], draws=null_draws,
                                seed=null_seed)
        equity_diff = Decimal(rep_b["account"]["equity_marked_quote"]) - \
            Decimal(rep_a["account"]["equity_marked_quote"])
        by_pnl = sorted(skipped, key=lambda r: (Decimal(r["net_pnl_quote"]), r["id"]))
        avoided = [r["id"] for r in by_pnl if Decimal(r["net_pnl_quote"]) < 0][:TOP]
        missed = [r["id"] for r in reversed(by_pnl) if Decimal(r["net_pnl_quote"]) > 0][:TOP]
        vetoes_without_a = sorted(
            [{"symbol": s, "tick_utc": tick, "reason": d["reason"],
              "input_sha256": d["input_sha256"]}
             for (s, tick), d in decisions.items()
             if not d["allow"] and (s, tick) not in {(r["symbol"], r["entry_decided_utc"])
                                                      for r in rows}],
            key=lambda x: (x["tick_utc"], x["symbol"]))

    alerts = []
    if added:
        alerts.append({"level": "WARNING", "code": "TRADES_ADDED_BY_ARM_B",
                       "message": f"{len(added)} operação(ões) do braço B sem par no braço A "
                                  "(divergência de caminho; um filtro só veta)."})
    if len(skipped) < MIN_SKIPS_FOR_VERDICT:
        alerts.append({"level": "INFO", "code": "SAMPLE_BELOW_MINIMUM",
                       "message": f"{len(skipped)} entradas puladas; abaixo de "
                                  f"{MIN_SKIPS_FOR_VERDICT} qualquer veredito seria INCONCLUSIVE."})
    if not str(run_b["entry_filter_status"]).startswith("PREREGISTERED"):
        alerts.append({"level": "INFO", "code": "FILTER_NOT_A_CANDIDATE",
                       "message": f"Filtro {run_b['entry_filter']} "
                                  f"({run_b['entry_filter_status']}) não é candidato."})
    arm_a, arm_b = _arm(rep_a, trades_a, a_dir), _arm(rep_b, trades_b, b_dir)
    counts = {s: sum(1 for r in rows if r["in_b"] == s)
              for s in ("TAKEN", "SKIPPED_BY_FILTER", "NOT_TAKEN_PATH")}
    return {
        "schema": REPORT_SCHEMA, "simulated": True, "mode": "OFFLINE_SIMULATION",
        "notice": NOTICE,
        "manifest": {**run_manifest(a_dir), "status": rep_a["status"],
                     "last_tick_utc": rep_a["last_tick_utc"], "identical": True},
        "filter": {"name": run_b["entry_filter"], "status": run_b["entry_filter_status"]},
        "arms": {"a": arm_a, "b": arm_b,
                 "ledger_identical": arm_a["ledger_economic_sha256"]
                 == arm_b["ledger_economic_sha256"]},
        "counts": {**counts, "ADDED": len(added), "A_TRADES": len(rows),
                   "B_VETOES_WITHOUT_A_ENTRY": len(vetoes_without_a)},
        "decision_cost": {
            "fixed_value": {"pnl_a_quote": _z(pnl_a), "pnl_b_quote": _z(pnl_b_fixed),
                            "difference_quote": _z(pnl_b_fixed - pnl_a),
                            "filter_skips_quote": _z(contrib["SKIPPED_BY_FILTER"]),
                            "path_divergence_quote": _z(contrib["NOT_TAKEN_PATH"]),
                            "basis": "ARM_A_SIZES_SUM_OF_CONTRIBUTIONS"},
            "portfolio": {"equity_a_quote": rep_a["account"]["equity_marked_quote"],
                          "equity_b_quote": rep_b["account"]["equity_marked_quote"],
                          "difference_quote": _z(equity_diff),
                          "basis": "FINAL_MARKED_EQUITY_EACH_ARM_OWN_SIZES"}},
        "top_skipped": {"losses_avoided": avoided, "gains_missed": missed},
        "null_random_skip": null,
        "min_skips_for_verdict": MIN_SKIPS_FOR_VERDICT,
        "trades_a": rows, "trades_added_b": added,
        "b_vetoes_without_a_entry": vetoes_without_a,
        "alerts": alerts, "limits": list(LIMITS),
    }


def render_report(a_dir: Path, b_dir: Path, **kw) -> str:
    return json.dumps(compare_runs(a_dir, b_dir, **kw), indent=1, sort_keys=True,
                      ensure_ascii=False) + "\n"
