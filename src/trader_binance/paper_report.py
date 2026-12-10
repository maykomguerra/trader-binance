"""TB-011-E: account report of an offline paper run (offline only).

Reads the files an offline paper run already wrote (`run.json`,
`summary.json`, `ledger.jsonl`, `orders.jsonl`, `risk_audit.jsonl`,
`journal.jsonl`, `ticks.jsonl`, optional `KILL_SWITCH`) and exports ONE JSON
document for the "Conta simulada" page of the UI:

- every chained file is verified again (SHA-256 chain) and compared with the
  heads written in `summary.json`;
- equity, cash, positions, fees, realized PnL, return and marked drawdown are
  recomputed by replaying the ledger and compared with `summary.json`
  (`reconciliation`); the UI shows the replayed numbers and a mismatch alert;
- orders, broker rejections, risk decisions by reason, minimum-order
  refusals, journal days, kill switch and dust positions are read from the
  chained logs, never from the UI.

Fees are ESTIMATED (declared fee rate on a simulated fill); there is no
observed fee because nothing is executed on an exchange. The report never
contains file system paths or wall-clock times. Read-only: nothing in the run
directory is written. No network, credentials, SDK or orders.
"""
from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Callable

from .daily_journal import verify_journal
from .ledger import FinancialLedger
from .paper_broker import verify_order_log
from .paper_loop import FILES, KILL_FILE, MINIMUM_BROKER_REASONS, RUN_SCHEMA, SUMMARY_SCHEMA, \
    verify_tick_log
from .risk_engine import verify_audit

REPORT_SCHEMA = "TB-PAPER-ACCOUNT-REPORT/v1"
PRECISION = 34
RECENT_ORDERS = 20
MAX_REJECTIONS = 200
RECENT_DAYS = 14
_MIN_REASONS = frozenset(r.value for r in MINIMUM_BROKER_REASONS)
_ZERO = Decimal(0)
LIMITS = ("OFFLINE_SIMULATION_ONLY", "VIRTUAL_CAPITAL_NO_DEPOSIT", "FEES_ESTIMATED_NOT_OBSERVED",
          "DECLARED_FILTERS_UNVERIFIED", "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED",
          "NO_PARTIAL_FILLS_NO_BOOK", "EXERCISE_STRATEGIES_NOT_CANDIDATES",
          "NO_TRADING_AUTHORIZATION")
NOTICE = ("SIMULADO. Conta virtual de paper trading offline: nenhum valor é saldo real, "
          "nenhuma ordem foi enviada a corretora, sem credenciais.")


def _s(value: Decimal) -> str:
    return str(value)


def _lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def _verify(path: Path, verifier: Callable[[Path], str]) -> dict[str, object]:
    if not path.exists():
        return {"ok": False, "lines": 0, "head_sha256": None, "error": "MISSING"}
    lines = len(path.read_text(encoding="utf-8").splitlines())
    try:
        return {"ok": True, "lines": lines, "head_sha256": verifier(path), "error": None}
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        return {"ok": False, "lines": lines, "head_sha256": None, "error": str(exc)[:200]}


def _ledger_head(path: Path) -> str:
    return FinancialLedger.open(path).head_sha256


def build_paper_report(run_dir: Path) -> dict[str, object]:
    """Build the account report of the paper run in `run_dir` (read-only)."""
    run_dir = Path(run_dir)
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if run.get("schema") != RUN_SCHEMA:
        raise ValueError(f"run.json is not {RUN_SCHEMA}")
    summary_file = run_dir / "summary.json"
    summary = json.loads(summary_file.read_text(encoding="utf-8")) \
        if summary_file.exists() else {}
    if summary and summary.get("schema") != SUMMARY_SCHEMA:
        raise ValueError(f"summary.json is not {SUMMARY_SCHEMA}")
    if summary and summary.get("run_id") != run["run_id"]:
        raise ValueError("summary.json belongs to another run")
    cfg = run["config"]
    path = {k: run_dir / name for k, name in FILES.items()}

    verifiers = {"ledger": _ledger_head, "orders": verify_order_log, "risk": verify_audit,
                 "journal": verify_journal, "ticks": verify_tick_log}
    files = {k: _verify(path[k], verifiers[k]) for k in FILES}
    heads = summary.get("heads") or {}
    heads_match = bool(heads) and all(files[k]["head_sha256"] == heads.get(k) for k in FILES)
    chains_ok = all(f["ok"] for f in files.values())
    status = summary.get("status", "NO_SUMMARY")
    integrity = {"chains_verified": chains_ok, "summary_heads_match": heads_match,
                 "files": files}

    report: dict[str, object] = {
        "schema": REPORT_SCHEMA, "simulated": True, "mode": "OFFLINE_SIMULATION",
        "notice": NOTICE,
        "run": {"run_id": run["run_id"], "strategy": cfg["strategy"],
                "strategy_status": cfg["strategy_status"], "symbols": list(cfg["symbols"]),
                "start_utc": cfg["start_utc"], "end_utc_exclusive": cfg["end_utc_exclusive"],
                "capital_virtual_quote": cfg["capital_virtual_quote"],
                "fee_bps_declared": cfg["fee_bps"], "slippage_bps_declared": cfg["slippage_bps"],
                "filters_verified_against_exchange": bool(run["filters_verified_against_exchange"]),
                "dataset_sha256": run["dataset_sha256"], "filters_sha256": cfg["filters_sha256"],
                "policy_sha256": cfg["policy_sha256"]},
        "status": status, "last_tick_utc": summary.get("last_tick_utc"),
        "integrity": integrity, "limits": list(LIMITS),
    }
    if "entry_filter" in cfg:  # TB-015-A arm B; absent otherwise (TB-011 reports unchanged)
        report["run"]["entry_filter"] = cfg["entry_filter"]
        report["run"]["entry_filter_status"] = cfg["entry_filter_status"]
    kill = summary.get("kill_switch") or {"engaged": False, "causes": []}
    kill_report = {"engaged": bool(kill.get("engaged")), "causes": list(kill.get("causes", [])),
                   "exits_only": bool(kill.get("exits_only")), "halted": bool(kill.get("halted")),
                   "manual_file_present": (run_dir / KILL_FILE).exists()}
    report["kill_switch"] = kill_report

    if not files["ledger"]["ok"]:
        # Nothing financial can be shown from a ledger that does not verify.
        report.update({"account": None, "positions": [], "equity_curve": [],
                       "reconciliation": {"matches": False, "checks": []}})
        report["alerts"] = _alerts(report, [], 0, 0)
        return report

    ledger = FinancialLedger.open(path["ledger"])
    marks: dict[str, Decimal] = {}
    curve: list[dict[str, str]] = []
    peak = ledger.deposit
    max_dd = _ZERO
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for event in ledger.events:
            data = json.loads(event.line)
            if data["kind"] != "MARK":
                continue
            for symbol, price in data["prices"]:
                marks[symbol] = Decimal(price)
            eq = Decimal(data["equity_after"])
            peak = max(peak, eq)
            max_dd = max(max_dd, (peak - eq) / peak)
            if data["at_utc"][11:19] == "00:00:00":
                point = {"at_utc": data["at_utc"][:10] + "T00:00:00Z",
                         "equity_quote": data["equity_after"], "cash_quote": data["cash_after"]}
                if curve and curve[-1]["at_utc"] == point["at_utc"]:
                    curve[-1] = point
                else:
                    curve.append(point)
        ret = ledger.equity / ledger.deposit - 1
        dust = set(summary.get("positions_below_exchange_minimum", []))
        positions = []
        for symbol, pos in sorted(ledger.positions.items()):
            mark = marks.get(symbol)
            positions.append({
                "symbol": symbol, "quantity": _s(pos.quantity),
                "average_price": _s(pos.average_price),
                "mark_price": None if mark is None else _s(mark),
                "market_value_quote": None if mark is None else _s(pos.quantity * mark),
                "unrealized_pnl_quote": None if mark is None
                else _s((mark - pos.average_price) * pos.quantity),
                "stop_price": None if pos.stop_price is None else _s(pos.stop_price),
                "below_exchange_minimum": symbol in dust})
        unrealized = sum((Decimal(p["unrealized_pnl_quote"]) for p in positions
                          if p["unrealized_pnl_quote"] is not None), _ZERO)

    account = {"deposit_virtual_quote": _s(ledger.deposit), "equity_marked_quote": _s(ledger.equity),
               "cash_quote": _s(ledger.cash), "return_fraction": _s(ret),
               "max_drawdown_fraction_marked": _s(max_dd),
               "realized_pnl_quote": _s(ledger.realized_pnl),
               "unrealized_pnl_quote": _s(unrealized),
               "fees": {"estimated_quote": _s(ledger.fees_paid), "observed_quote": None,
                        "observed_source": "NONE_OFFLINE_SIMULATION",
                        "basis": "DECLARED_FEE_RATE_ON_SIMULATED_FILLS"},
               "ledger_events": len(ledger.events)}
    report["account"] = account
    report["positions"] = positions
    report["equity_curve"] = curve
    report["benchmarks"] = summary.get("benchmarks")

    checks = []
    pairs = [("equity_marked_quote", "equity_marked_quote", ledger.equity),
             ("cash_quote", "cash_quote", ledger.cash),
             ("return_fraction", "return_fraction", ret),
             ("max_drawdown_fraction_marked", "max_drawdown_fraction_marked", max_dd),
             ("realized_pnl_quote", "realized_pnl_quote", ledger.realized_pnl),
             ("fees_paid_quote_estimated", "fees_estimated_quote", ledger.fees_paid)]
    for key, name, value in pairs:
        raw = summary.get(key)
        checks.append({"field": name, "summary": raw, "ledger": _s(value),
                       "match": raw is not None and Decimal(raw) == value})
    summary_pos = [[p[0], p[1], p[2], p[3]] for p in summary.get("positions", [])] \
        if "positions" in summary else None
    ledger_pos = [[s, str(p.quantity), str(p.average_price),
                   None if p.stop_price is None else str(p.stop_price)]
                  for s, p in sorted(ledger.positions.items())]
    checks.append({"field": "positions", "summary": None if summary_pos is None
                   else len(summary_pos), "ledger": len(ledger_pos),
                   "match": summary_pos == ledger_pos})
    report["reconciliation"] = {"matches": all(c["match"] for c in checks), "checks": checks}

    # --- orders (final state per client order id, in order of first appearance)
    latest: dict[str, dict] = {}
    for line in _lines(path["orders"]):
        latest[line["order"]["client_order_id"]] = line
    orders = list(latest.values())
    by_status = Counter(o["status"] for o in orders)
    rejected = [o for o in orders if o["status"] == "REJECTED"]
    rej_reason = Counter(o["broker_reason"] for o in rejected)

    def order_row(o: dict) -> dict[str, object]:
        return {"client_order_id": o["order"]["client_order_id"], "symbol": o["order"]["symbol"],
                "side": o["order"]["side"], "intent": o["order"]["reason"],
                "quantity": o["order"]["quantity"],
                "decided_at_utc": o["order"]["decided_at_utc"][:19] + "Z",
                "status": o["status"], "broker_reason": o["broker_reason"],
                "fill_price": o["fill_price"], "fee_quote_estimated": o["fee_quote"],
                "minimum_filter": o["broker_reason"] in _MIN_REASONS}

    report["orders"] = {"total": len(orders), "by_status": dict(sorted(by_status.items())),
                        "recent": [order_row(o) for o in orders[-RECENT_ORDERS:]][::-1],
                        "rejections": [order_row(o) for o in rejected[-MAX_REJECTIONS:]][::-1],
                        "rejections_by_reason": dict(sorted(rej_reason.items()))}

    # --- risk decisions
    actions: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    risk_rej: Counter[str] = Counter()
    reasons_all: Counter[str] = Counter()
    for line in _lines(path["risk"]):
        actions[line["action"]] += 1
        verdicts[line["verdict"]] += 1
        reasons_all.update(line["reasons"])
        if line["verdict"] == "REJECTED":
            risk_rej.update(line["reasons"])
    report["risk"] = {"decisions": sum(actions.values()),
                      "by_action": dict(sorted(actions.items())),
                      "by_verdict": dict(sorted(verdicts.items())),
                      "rejections_by_reason": dict(sorted(risk_rej.items())),
                      "reasons_all_decisions": dict(sorted(reasons_all.items()))}
    min_risk = risk_rej.get("BELOW_EXCHANGE_MINIMUM", 0)
    min_broker = sum(1 for o in rejected if o["broker_reason"] in _MIN_REASONS)
    report["minimum_order_refusals"] = {"risk_below_exchange_minimum": min_risk,
                                        "broker_minimum_filters": min_broker,
                                        "total": min_risk + min_broker}

    # --- journal
    journal = _lines(path["journal"])
    report["journal"] = {
        "days": len(journal),
        "by_outcome": dict(sorted(Counter(j["outcome"] for j in journal).items())),
        "recent": [{"day_utc": j["day_utc"], "outcome": j["outcome"], "entries": j["entries"],
                    "exits": j["exits"], "reasons": j["reasons"]}
                   for j in journal[-RECENT_DAYS:]][::-1]}
    report["positions_below_exchange_minimum"] = sorted(dust)
    report["alerts"] = _alerts(report, rejected, min_risk, min_broker)
    return report


def _alerts(report: dict, rejected: list, min_risk: int, min_broker: int
            ) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []

    def add(level: str, code: str, message: str) -> None:
        out.append({"level": level, "code": code, "message": message})

    integ = report["integrity"]
    if report["status"] == "HALTED_INTEGRITY":
        add("CRITICAL", "HALTED_INTEGRITY",
            "Loop parado por integridade: o estado não é confiável e nada mais foi escrito.")
    if not integ["chains_verified"]:
        bad = ", ".join(k for k, f in integ["files"].items() if not f["ok"])
        add("CRITICAL", "CHAIN_NOT_VERIFIED", f"Cadeia SHA-256 não confere: {bad}.")
    elif not integ["summary_heads_match"]:
        add("CRITICAL", "SUMMARY_HEADS_MISMATCH",
            "summary.json não corresponde às cabeças SHA-256 dos arquivos.")
    rec = report.get("reconciliation") or {}
    if report.get("account") is not None and not rec.get("matches", False):
        bad = ", ".join(c["field"] for c in rec.get("checks", []) if not c["match"])
        add("CRITICAL", "RECONCILIATION_MISMATCH",
            f"Valores do summary.json diferem da releitura do ledger: {bad}. "
            "A tela mostra os valores do ledger.")
    kill = report["kill_switch"]
    if kill["engaged"]:
        causes = ", ".join(kill["causes"]) or "?"
        add("CRITICAL", "KILL_SWITCH_ENGAGED",
            f"Kill switch ativo ({causes}): só saídas são permitidas até o operador limpar.")
    elif kill["manual_file_present"]:
        add("WARNING", "KILL_SWITCH_FILE_PRESENT",
            "Arquivo KILL_SWITCH presente: o kill switch manual entra no próximo tick.")
    if report["status"] == "PAUSED":
        add("INFO", "PAUSED", "Execução pausada antes do fim da janela; rodar de novo retoma.")
    dust = report.get("positions_below_exchange_minimum") or []
    if dust:
        add("WARNING", "POSITION_BELOW_MINIMUM",
            f"Posição presa abaixo do mínimo da corretora (poeira): {', '.join(dust)}.")
    if min_risk + min_broker:
        add("WARNING", "MINIMUM_ORDER_REFUSALS",
            f"{min_risk + min_broker} ordem(ns) recusada(s) por mínimo de ordem "
            f"(risco {min_risk}, corretora {min_broker}).")
    other = [o for o in rejected if o["broker_reason"] not in _MIN_REASONS]
    if other:
        add("WARNING", "BROKER_REJECTIONS",
            f"{len(other)} ordem(ns) recusada(s) pela corretora simulada por outros motivos.")
    status = report["run"]["strategy_status"]
    if status != "DEFAULT_NO_APPROVED_STRATEGY":
        add("INFO", "STRATEGY_NOT_CANDIDATE",
            f"Estratégia {report['run']['strategy']} ({status}): só exercita o loop, "
            "não é candidata a operar.")
    if not report["run"]["filters_verified_against_exchange"]:
        add("INFO", "DECLARED_FILTERS_UNVERIFIED",
            "Filtros de símbolo declarados à mão, não verificados na corretora.")
    return out
