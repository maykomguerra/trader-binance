"""TB-006-A: append-only, hash-chained ledger of research trials.

Every strategy VARIANT evaluated on real data is recorded here, including
rejected and archived ones. The count of distinct variants is the N used by
multiple-testing corrections (Deflated Sharpe Ratio, PBO) in TB-006-B: a
variant that is not logged silently inflates every later result.

Format: UTF-8 JSON Lines. Each line carries `prev_sha256`, the SHA-256 of the
previous raw line (64 zeros for the first), so edits or deletions of earlier
lines are detected on read. Local file I/O only; no network.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

GENESIS = "0" * 64
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_SCHEMA = "TB-RESEARCH-LEDGER/v1"


class TrialOutcome(str, Enum):
    REJECTED = "REJECTED"
    ARCHIVED = "ARCHIVED"
    INCONCLUSIVE = "INCONCLUSIVE"
    PASSED_GATES = "PASSED_GATES"  # never an operational authorization


@dataclass(frozen=True, slots=True)
class TrialRecord:
    recorded_at: datetime
    family: str
    variant_id: str
    params: tuple[tuple[str, str], ...]
    dataset_sha256: str
    study: str
    outcome: TrialOutcome
    note: str = ""

    def __post_init__(self) -> None:
        if (not isinstance(self.recorded_at, datetime) or self.recorded_at.tzinfo is None):
            raise ValueError("recorded_at must be timezone-aware")
        object.__setattr__(self, "recorded_at", self.recorded_at.astimezone(timezone.utc))
        for name in ("family", "variant_id", "study"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"{name} must be a nonblank trimmed string")
        if not isinstance(self.dataset_sha256, str) or not _HEX64.fullmatch(self.dataset_sha256):
            raise ValueError("dataset_sha256 must be 64 lowercase hex chars")
        if not isinstance(self.outcome, TrialOutcome):
            raise ValueError("outcome must be TrialOutcome")
        if (not isinstance(self.params, tuple)
            or not all(isinstance(p, tuple) and len(p) == 2
                       and all(isinstance(x, str) for x in p) for p in self.params)):
            raise ValueError("params must be tuple of (name, value) strings")
        if not isinstance(self.note, str):
            raise ValueError("note must be str")

    @property
    def variant_key(self) -> tuple[str, str]:
        return (self.family, self.variant_id)


def _encode(record: TrialRecord, prev: str) -> str:
    body = {
        "schema": _SCHEMA,
        "prev_sha256": prev,
        "recorded_at_utc": record.recorded_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "family": record.family,
        "variant_id": record.variant_id,
        "params": [list(p) for p in record.params],
        "dataset_sha256": record.dataset_sha256,
        "study": record.study,
        "outcome": record.outcome.value,
        "note": record.note,
    }
    return json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _decode(line: str) -> tuple[TrialRecord, str]:
    data = json.loads(line)
    if not isinstance(data, dict) or data.get("schema") != _SCHEMA:
        raise ValueError("unknown ledger schema")
    expected = {"schema", "prev_sha256", "recorded_at_utc", "family", "variant_id",
                "params", "dataset_sha256", "study", "outcome", "note"}
    if set(data) != expected:
        raise ValueError("unexpected ledger fields")
    at = datetime.strptime(data["recorded_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    record = TrialRecord(
        at, data["family"], data["variant_id"],
        tuple(tuple(p) for p in data["params"]),
        data["dataset_sha256"], data["study"], TrialOutcome(data["outcome"]), data["note"],
    )
    if _encode(record, data["prev_sha256"]) != line:
        raise ValueError("ledger line is not in canonical form")
    return record, data["prev_sha256"]


def read_trials(path: Path) -> tuple[TrialRecord, ...]:
    """Read and verify the whole chain; any break raises ValueError."""
    if not path.exists():
        return ()
    text = path.read_text(encoding="utf-8")
    if text and not text.endswith("\n"):
        raise ValueError("ledger must end with a newline (truncated write?)")
    records: list[TrialRecord] = []
    prev = GENESIS
    for number, line in enumerate(text.splitlines(), start=1):
        record, claimed = _decode(line)
        if claimed != prev:
            raise ValueError(f"ledger hash chain broken at line {number}")
        records.append(record)
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    return tuple(records)


def append_trial(path: Path, record: TrialRecord) -> int:
    """Verify the existing chain, append one record, return total line count."""
    if not isinstance(record, TrialRecord):
        raise ValueError("record must be TrialRecord")
    existing = read_trials(path)
    prev = GENESIS
    if existing:
        last = path.read_text(encoding="utf-8").splitlines()[-1]
        prev = hashlib.sha256(last.encode("utf-8")).hexdigest()
    line = _encode(record, prev)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
    return len(existing) + 1


def count_variants(records: tuple[TrialRecord, ...], family: str | None = None) -> int:
    """Distinct (family, variant_id) pairs ever tried: N for DSR/PBO."""
    return len({r.variant_key for r in records if family is None or r.family == family})
