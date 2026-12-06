"""TB-009-A: auditable daily journal, including days WITHOUT a trade.

A day with no entry is a valid, expected outcome of the decision funnel
(TB-ARCH-002). This module turns one offline evaluation into one record per
UTC day saying whether an entry happened and, if not, WHY (warmup, data not
admitted, no new entry intent, or each risk refusal such as the daily stop or the
daily target pause). Records are chained by SHA-256 like the risk audit.

Research only: no network, credentials or orders. The day of a decision is the
UTC day of the bar's OPEN (close_time minus 1 microsecond), the same boundary
the evaluator uses for the daily limits.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from pathlib import Path

from .offline_backtest import IntentSide
from .risk_engine import RiskAction, RiskVerdict
from .strategy_plugin import DecisionState, StrategyComparison

GENESIS = "0" * 64
_SCHEMA = "TB-DAILY-JOURNAL/v1"
_TICK = timedelta(microseconds=1)


class DayOutcome(str, Enum):
    TRADED = "TRADED"
    NO_TRADE = "NO_TRADE"


# Reason codes besides the risk engine's own (prefixed "RISK_").
NO_NEW_ENTRY_INTENT = "NO_NEW_ENTRY_INTENT"  # flat without signal, or holding
WARMUP = "WARMUP"
NOT_ADMITTED = "NOT_ADMITTED"
STOP_EXIT = "STOP_EXIT"


def decision_day(close_time: datetime) -> date:
    """UTC day a bar belongs to (its open), from its close time."""
    if not isinstance(close_time, datetime) or close_time.tzinfo is None:
        raise ValueError("close_time must be timezone-aware")
    return (close_time - _TICK).date()


@dataclass(frozen=True, slots=True)
class DailyRecord:
    day: date
    symbol: str
    outcome: DayOutcome
    entries: int
    exits: int
    decisions: int
    reasons: tuple[str, ...]  # sorted, unique; why entries did NOT happen
    policy_sha256: str


def build_daily_journal(result: StrategyComparison, symbol: str) -> tuple[DailyRecord, ...]:
    """One record per UTC day that had at least one observation, in order."""
    if not isinstance(result, StrategyComparison):
        raise ValueError("result must be StrategyComparison")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol required")
    days: dict[date, dict[str, object]] = {}

    def slot(day: date) -> dict[str, object]:
        return days.setdefault(day, {"entries": 0, "exits": 0, "decisions": 0,
                                     "reasons": set(), "policy": ""})

    rejected_ids: set[str] = set()
    for d in result.risk_decisions:
        s = slot(decision_day(d.decided_at))
        s["policy"] = d.policy_sha256
        if d.action is RiskAction.ENTRY:
            if d.approved_quantity > 0:
                s["entries"] = int(s["entries"]) + 1
            if d.verdict is RiskVerdict.REJECTED:
                rejected_ids.add(d.source_event_id)
                s["reasons"].update(f"RISK_{r.value}" for r in d.reasons)  # type: ignore[union-attr]
        else:
            s["exits"] = int(s["exits"]) + 1
    for obs in result.observations:
        s = slot(decision_day(obs.at))
        s["decisions"] = int(s["decisions"]) + 1
        reasons: set[str] = s["reasons"]  # type: ignore[assignment]
        if obs.state is DecisionState.WARMUP:
            reasons.add(WARMUP)
        elif obs.state is DecisionState.NOT_ADMITTED:
            reasons.add(NOT_ADMITTED)
        elif obs.state is DecisionState.RISK_STOP:
            reasons.add(STOP_EXIT)
        elif obs.source_event_id in rejected_ids:
            pass  # the RISK_* reason already explains this bar
        elif obs.proposed_side is not IntentSide.BUY:
            reasons.add(NO_NEW_ENTRY_INTENT)
        elif not result.risk_decisions:
            # Evaluations without a risk engine: a BUY intent is the entry.
            s["entries"] = int(s["entries"]) + 1
    records = []
    for day in sorted(days):
        s = days[day]
        entries = int(s["entries"])  # type: ignore[arg-type]
        records.append(DailyRecord(
            day, symbol, DayOutcome.TRADED if entries else DayOutcome.NO_TRADE,
            entries, int(s["exits"]), int(s["decisions"]),  # type: ignore[arg-type]
            tuple(sorted(s["reasons"])), str(s["policy"]),  # type: ignore[arg-type]
        ))
    return tuple(records)


def _line(record: DailyRecord, sequence: int, prev: str) -> str:
    payload = {
        "schema": _SCHEMA,
        "sequence": sequence,
        "prev_sha256": prev,
        "day_utc": record.day.isoformat(),
        "symbol": record.symbol,
        "outcome": record.outcome.value,
        "entries": record.entries,
        "exits": record.exits,
        "decisions": record.decisions,
        "reasons": list(record.reasons),
        "policy_sha256": record.policy_sha256,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def journal_lines(records: tuple[DailyRecord, ...]) -> tuple[str, ...]:
    lines: list[str] = []
    prev = GENESIS
    for n, record in enumerate(records, start=1):
        if not isinstance(record, DailyRecord):
            raise ValueError("records must be DailyRecord")
        line = _line(record, n, prev)
        lines.append(line)
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return tuple(lines)


def write_journal(path: Path, records: tuple[DailyRecord, ...]) -> str:
    """Write a fresh journal; returns the head hash after verifying it."""
    lines = journal_lines(records)
    path.write_text("".join(x + "\n" for x in lines), encoding="utf-8", newline="\n")
    return verify_journal(path)


def verify_journal(path: Path) -> str:
    """Verify sequence, schema and hash chain; return the head. Raises on tamper."""
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("journal must end with a newline (truncated write?)")
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        data = json.loads(line)
        if data.get("schema") != _SCHEMA or data.get("sequence") != number:
            raise ValueError(f"journal schema/sequence invalid at line {number}")
        if data.get("prev_sha256") != prev:
            raise ValueError(f"journal hash chain broken at line {number}")
        if json.dumps(data, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False) != line:
            raise ValueError(f"journal line {number} is not canonical")
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return prev
