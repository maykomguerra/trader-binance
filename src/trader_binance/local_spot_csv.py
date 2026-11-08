"""TB-005-F: strictly local untrusted Spot OHLCV CSV admission.

Normalized research input, NOT native Binance kline CSV, exchange proof,
live ingestion, factual availability evidence or financial authorization.

Checks the bytes' SHA-256 against an equally UNTRUSTED local manifest,
validates strict Decimal/UTC OHLCV and hands the entire window to TB-005-A
causal replay. An attacker may edit both files; no independent authenticity
or trustworthy historical receipt timestamps are established.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re

from .market import Candle, SpotSymbol
from .replay import CandleReceipt, HistoricalWindow, ReplayStatus, query_historical

SCHEMA = "TB-SPOT-CSV/v1"
ASSUMPTION = "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED"
COLUMNS = (
    "open_time_utc", "open", "high", "low", "close",
    "base_volume", "quote_volume",
)
_MANIFEST_FIELDS = frozenset((
    "format_version", "venue", "symbol", "base_asset", "quote_asset",
    "timeframe_seconds", "start_utc", "end_utc", "row_count",
    "csv_sha256", "declared_provider", "acquisition_reference",
    "declared_obtained_at_utc", "availability_model",
))
_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z", re.ASCII)
_VALUE = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z", re.ASCII)
_HASH = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_MAX_CSV_BYTES = 2_000_000
_MAX_MANIFEST_BYTES = 8192
_MAX_ROWS = 10_000
_MAX_TEXT = 256
_MAX_NUMERIC_CHARS = 64


@dataclass(frozen=True, slots=True)
class LocalCsvProvenance:
    """Internally consistent claims; neither signature nor exchange validation."""

    sha256_checked: str
    declared_provider: str
    acquisition_reference: str
    declared_obtained_at_utc: datetime
    availability_assumption: str
    origin_authenticity: str = "UNVERIFIED_USER_DECLARATION"


@dataclass(frozen=True, slots=True)
class LocalSpotImport:
    provenance: LocalCsvProvenance
    evidence: tuple[CandleReceipt, ...]
    historical_window: HistoricalWindow

    @property
    def candles_count(self) -> int:
        return len(self.evidence)


def _read_bounded(path: Path, *, limit: int) -> bytes:
    if not isinstance(path, Path):
        raise ValueError("local input must be an explicit pathlib.Path")
    if path.is_symlink() or not path.is_file():
        raise ValueError("local input must be a regular nonsymlink file")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("local file exceeds permitted size")
    if b"\x00" in data:
        raise ValueError("NUL bytes forbidden in local file")
    return data


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError("file is not valid UTF-8") from exc


def _json_unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate manifest field: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def _time_utc(value: object, name: str) -> datetime:
    if not isinstance(value, str) or not _TIME.fullmatch(value):
        raise ValueError(f"{name} must use exact UTC YYYY-MM-DDTHH:MM:SSZ")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError as exc:
        raise ValueError(f"{name} invalid calendar timestamp") from exc


def _number(value: object, name: str, *, positive: bool) -> Decimal:
    if (not isinstance(value, str) or len(value) > _MAX_NUMERIC_CHARS
        or not _VALUE.fullmatch(value)):
        raise ValueError(f"{name} must be canonical unsigned fixed-point decimal")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{name} invalid decimal") from exc
    if not number.is_finite() or (positive and number <= 0) or (
        not positive and number < 0
    ):
        raise ValueError(f"{name} out of range")
    return number


def _text(value: object, name: str) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= _MAX_TEXT
        or value.strip() != value
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise ValueError(f"{name} must be short, trimmed printable text")
    return value


def load_local_spot_csv(csv_path: Path, manifest_path: Path) -> LocalSpotImport:
    """Read only explicit local files; never call network or write state.

    The required availability model explicitly assumes each historical candle
    was observed/confirmed at close; this is NOT evidence of actual delivery.
    Thus replay and indicators are mechanically causal only under this declared
    simulation hypothesis. Use real-time receipt logs for stronger evidence.
    """
    if not isinstance(csv_path, Path) or not isinstance(manifest_path, Path):
        raise ValueError("explicit local Paths required")
    if csv_path == manifest_path:
        raise ValueError("CSV and manifest must be separate files")
    raw_manifest = _read_bounded(manifest_path, limit=_MAX_MANIFEST_BYTES)
    try:
        manifest = json.loads(
            _decode(raw_manifest),
            object_pairs_hook=_json_unique_pairs,
            parse_constant=_reject_json_constant,
        )
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("malformed JSON manifest") from exc
    if not isinstance(manifest, dict) or frozenset(manifest) != _MANIFEST_FIELDS:
        raise ValueError("manifest fields must match exactly")
    if manifest["format_version"] != SCHEMA:
        raise ValueError("unsupported CSV format version")
    if manifest["availability_model"] != ASSUMPTION:
        raise ValueError("historical availability assumption must be explicit")

    pair = SpotSymbol(
        manifest["venue"], manifest["symbol"],
        manifest["base_asset"], manifest["quote_asset"],
    )
    seconds = manifest["timeframe_seconds"]
    count = manifest["row_count"]
    if (isinstance(seconds, bool) or not isinstance(seconds, int)
        or not 1 <= seconds <= 86400):
        raise ValueError("timeframe_seconds must be an integer 1..86400")
    if (isinstance(count, bool) or not isinstance(count, int)
        or not 1 <= count <= _MAX_ROWS):
        raise ValueError("row_count outside offline bounds")
    interval = timedelta(seconds=seconds)
    start = _time_utc(manifest["start_utc"], "start_utc")
    end = _time_utc(manifest["end_utc"], "end_utc")
    obtained = _time_utc(manifest["declared_obtained_at_utc"], "declared_obtained_at_utc")
    if obtained < end:
        raise ValueError("declared obtain time must not predate complete history")
    if end - start != count * interval:
        raise ValueError("manifest time window and row count inconsistent")
    provider = _text(manifest["declared_provider"], "declared_provider")
    reference = _text(manifest["acquisition_reference"], "acquisition_reference")
    claimed_digest = manifest["csv_sha256"]
    if not isinstance(claimed_digest, str) or not _HASH.fullmatch(claimed_digest):
        raise ValueError("csv_sha256 must be lowercase 64-character SHA-256")

    # Construct exact replay grid before reading rows (no accidental future).
    window = HistoricalWindow(pair, interval, start, end, end, count)
    raw_csv = _read_bounded(csv_path, limit=_MAX_CSV_BYTES)
    digest = hashlib.sha256(raw_csv).hexdigest()
    if digest != claimed_digest:
        raise ValueError("CSV SHA-256 mismatch; reject whole import")
    content = _decode(raw_csv)
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    try:
        header = next(reader)
    except (StopIteration, csv.Error) as exc:
        raise ValueError("missing CSV header") from exc
    if tuple(header) != COLUMNS:
        raise ValueError("CSV header must match strict normalized contract")

    receipts: list[CandleReceipt] = []
    try:
        for index, row in enumerate(reader):
            if index >= count:
                raise ValueError("CSV contains more rows than declared")
            if len(row) != len(COLUMNS):
                raise ValueError(f"CSV row {index + 1} has incorrect column count")
            opening = _time_utc(row[0], f"row {index + 1} open_time_utc")
            if opening != start + index * interval:
                raise ValueError("CSV missing, duplicated or out-of-order time slot")
            close_time = opening + interval
            candle = Candle(
                pair, interval, opening, close_time,
                _number(row[1], "open", positive=True),
                _number(row[2], "high", positive=True),
                _number(row[3], "low", positive=True),
                _number(row[4], "close", positive=True),
                _number(row[5], "base_volume", positive=False),
                _number(row[6], "quote_volume", positive=False)
                if row[6] != "" else None,
                "LOCAL_CSV_UNVERIFIED", f"{digest[:24]}:{index:05d}", True,
            )
            # ASSUMPTION, not observed historical network receipt timestamps.
            receipts.append(CandleReceipt(candle, close_time, close_time))
    except (csv.Error, UnicodeError) as exc:
        raise ValueError("malformed CSV rows") from exc
    if len(receipts) != count:
        raise ValueError("CSV row count does not match manifest")

    evidence = tuple(receipts)
    replay = query_historical(evidence, window)
    if replay.status is not ReplayStatus.SATISFIED:
        raise ValueError(f"CSV fails historical replay coverage: {replay.status.value}")

    return LocalSpotImport(
        LocalCsvProvenance(digest, provider, reference, obtained, ASSUMPTION),
        evidence,
        window,
    )
