"""TB-005-L: collector for PUBLIC Binance Spot kline archives (data.binance.vision).

This module performs NO network I/O itself. The caller injects a `fetch`
callable (url, max_bytes) -> bytes; the CLI supplies a plain HTTPS GET without
credentials, cookies, API keys, SDK or order endpoints. Only URLs on the
public archive host are ever requested.

Every downloaded ZIP is checked against its `.CHECKSUM` (SHA-256) and against
the EXISTING TB-005-G converter (native layout, full-period coverage, epoch
unit) before it is moved atomically into a persistent data directory. A
sidecar fetched from the same host detects corruption/truncation, but it is
NOT an independent signature: origin authenticity remains unsigned.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Callable

from .binance_spot_archive import (
    _INTERVALS, _MAX_ZIP_BYTES, _period_bounds, convert_binance_spot_zip,
)
from .multi_archive_spot import LocalArchivePair
from .kline_archive import parse_kline_archive
from .xs_data import parse_daily_archive_detailed

ARCHIVE_HOST = "data.binance.vision"
BASE_URL = "https://" + ARCHIVE_HOST + "/data/spot"
RECEIPT_SCHEMA = "TB-SPOT-COLLECTION-RECEIPT/v1"
_SYMBOL = re.compile(r"[A-Z0-9]{2,20}\Z", re.ASCII)
_MONTH = re.compile(r"[0-9]{4}-[0-9]{2}\Z", re.ASCII)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)
_CHECKSUM_LIMIT = 256
_MAX_PLANNED = 400
_STAGING = ".staging"

Fetch = Callable[[str, int], bytes]


@dataclass(frozen=True, slots=True)
class PlannedArchive:
    """One native archive and its sidecar on the public archive host."""

    symbol: str
    interval: str
    granularity: str  # "monthly" | "daily"
    period: str  # YYYY-MM or YYYY-MM-DD
    period_end_utc: datetime

    @property
    def zip_name(self) -> str:
        return f"{self.symbol}-{self.interval}-{self.period}.zip"

    @property
    def checksum_name(self) -> str:
        return self.zip_name + ".CHECKSUM"

    @property
    def receipt_name(self) -> str:
        return self.zip_name + ".receipt.json"

    @property
    def zip_url(self) -> str:
        return (f"{BASE_URL}/{self.granularity}/klines/{self.symbol}/"
                f"{self.interval}/{self.zip_name}")

    @property
    def checksum_url(self) -> str:
        return self.zip_url + ".CHECKSUM"


@dataclass(frozen=True, slots=True)
class CollectedArchive:
    planned: PlannedArchive
    zip_path: Path
    checksum_path: Path
    receipt_path: Path
    zip_sha256: str
    downloaded_at_utc: str
    candles: int
    status: str  # "DOWNLOADED_VERIFIED" | "ALREADY_PRESENT_REVERIFIED"

    def as_local_pair(self) -> LocalArchivePair:
        return LocalArchivePair(self.zip_path, self.checksum_path, self.downloaded_at_utc)


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _months(first: str, last: str) -> list[str]:
    if not _MONTH.fullmatch(first) or not _MONTH.fullmatch(last):
        raise ValueError("months must be YYYY-MM")
    y, m = map(int, first.split("-"))
    ly, lm = map(int, last.split("-"))
    if not 1 <= m <= 12 or not 1 <= lm <= 12:
        raise ValueError("invalid month number")
    out: list[str] = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}")
        if len(out) > _MAX_PLANNED:
            raise ValueError("too many archives requested")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _days(first: str, last: str) -> list[str]:
    if not _DAY.fullmatch(first) or not _DAY.fullmatch(last):
        raise ValueError("days must be YYYY-MM-DD")
    try:
        start, end = date.fromisoformat(first), date.fromisoformat(last)
    except ValueError as exc:
        raise ValueError("invalid calendar day") from exc
    count = (end - start).days + 1
    if count > _MAX_PLANNED:
        raise ValueError("too many archives requested")
    return [date.fromordinal(start.toordinal() + i).isoformat() for i in range(max(count, 0))]


def plan_spot_kline_archives(
    symbol: str,
    interval: str,
    first: str,
    last: str,
    *,
    granularity: str = "monthly",
    now_utc: datetime,
) -> tuple[PlannedArchive, ...]:
    """Explicit inclusive chronological list; refuses periods not yet closed."""
    if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
        raise ValueError("symbol must be uppercase Spot pair like BTCUSDT")
    if interval not in _INTERVALS:
        raise ValueError("unsupported kline interval")
    if granularity not in ("monthly", "daily"):
        raise ValueError("granularity must be monthly or daily")
    if not isinstance(now_utc, datetime) or now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    periods = _months(first, last) if granularity == "monthly" else _days(first, last)
    if not periods:
        raise ValueError("first period must not be after last period")
    seconds = _INTERVALS[interval]
    planned: list[PlannedArchive] = []
    for period in periods:
        # Reuses TB-005-G bounds: rejects periods over the 10,000-row budget
        # (e.g. 1m monthly) before any download is attempted.
        _start, end, _rows = _period_bounds(period, seconds)
        if end > now_utc:
            raise ValueError(f"period {period} has not closed yet; archive incomplete")
        planned.append(PlannedArchive(symbol, interval, granularity, period, end))
    return tuple(planned)


def _forbid_temporary(directory: Path) -> Path:
    resolved = directory.resolve()
    roots = {Path(tempfile.gettempdir()).resolve()}
    for name in ("TEMP", "TMP", "TMPDIR"):
        value = os.environ.get(name)
        if value:
            roots.add(Path(value).resolve())
    for root in roots:
        if resolved == root or root in resolved.parents:
            raise ValueError("data directory must be persistent, not inside a temp folder")
    return resolved


def _checked_fetch(fetch: Fetch, url: str, limit: int) -> bytes:
    if not url.startswith(BASE_URL + "/"):
        raise AssertionError("collector may only request the public archive host")
    data = fetch(url, limit)
    if not isinstance(data, bytes) or not data or len(data) > limit:
        raise ValueError(f"empty or oversized response for {url}")
    return data


def _sidecar_digest(content: bytes, zip_name: str) -> str:
    try:
        text = content.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ValueError("checksum sidecar is not ASCII") from exc
    lines = text.splitlines()
    pattern = r"([0-9a-f]{64})[ \t]+\*?" + re.escape(zip_name)
    match = re.fullmatch(pattern, lines[0], flags=re.ASCII) if len(lines) == 1 else None
    if match is None:
        raise ValueError(f"unexpected checksum sidecar content for {zip_name}")
    return match.group(1)


def _write_new(path: Path, data: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _validated_candles(
    zip_path: Path, checksum_path: Path, *, base_asset: str, quote_asset: str,
    obtained_at_utc: str, partial_daily_ok: bool, gap_tolerant: bool = False,
) -> tuple[str, int]:
    """(zip SHA-256, candles) after the TB-005-G gate, or the TB-006-F gate
    for daily archives that may cover only part of the month (listing,
    delisting or exchange gaps)."""
    if gap_tolerant:
        # TB-009-E: missing slots allowed and counted, anomalies dropped.
        parsed = parse_kline_archive(zip_path, checksum_path,
                                     base_asset=base_asset, quote_asset=quote_asset)
        return parsed.zip_sha256, len(parsed.candles)
    if partial_daily_ok:
        # Anomalous candles (truncated, zero volume, bad OHLC) are dropped by the reader
        # (counted in `dropped_candles` of the receipt).
        bars, _dropped = parse_daily_archive_detailed(zip_path, checksum_path)
        return hashlib.sha256(zip_path.read_bytes()).hexdigest(), len(bars)
    converted = convert_binance_spot_zip(
        zip_path, checksum_path, base_asset=base_asset, quote_asset=quote_asset,
        obtained_at_utc=obtained_at_utc,
    )
    return converted.zip_sha256, converted.admitted.candles_count


def _reverify_existing(
    item: PlannedArchive, root: Path, *, base_asset: str, quote_asset: str,
    partial_daily_ok: bool = False, gap_tolerant: bool = False,
) -> CollectedArchive:
    zip_path, checksum_path = root / item.zip_name, root / item.checksum_name
    receipt_path = root / item.receipt_name
    if not receipt_path.is_file():
        raise ValueError(
            f"{item.zip_name} exists without collection receipt; move it out of the data dir"
        )
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    digest, candles = _validated_candles(
        zip_path, checksum_path, base_asset=base_asset, quote_asset=quote_asset,
        obtained_at_utc=receipt["downloaded_at_utc"], partial_daily_ok=partial_daily_ok,
        gap_tolerant=gap_tolerant,
    )
    if (receipt.get("schema") != RECEIPT_SCHEMA
        or receipt.get("zip_sha256") != digest
        or receipt.get("zip_url") != item.zip_url):
        raise ValueError(f"{item.zip_name} does not match its collection receipt")
    return CollectedArchive(
        item, zip_path, checksum_path, receipt_path, digest,
        receipt["downloaded_at_utc"], candles, "ALREADY_PRESENT_REVERIFIED",
    )


def collect_spot_klines(
    planned: tuple[PlannedArchive, ...],
    data_dir: Path,
    fetch: Fetch,
    *,
    base_asset: str,
    quote_asset: str,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    progress: Callable[[CollectedArchive], None] | None = None,
    partial_daily_ok: bool = False,
    gap_tolerant: bool = False,
) -> tuple[CollectedArchive, ...]:
    """Download (or resume) each planned archive; stop at the first failure.

    Archives completed before a failure stay in `data_dir`, fully verified,
    so a rerun resumes without downloading them again. Existing files are
    re-verified and never overwritten. `partial_daily_ok` (TB-006-F only)
    admits 1d monthly archives that cover part of their month.
    """
    if partial_daily_ok and any(x.interval != "1d" or x.granularity != "monthly"
                                for x in planned):
        raise ValueError("partial_daily_ok applies only to 1d monthly archives")
    if gap_tolerant and (partial_daily_ok or any(x.granularity != "monthly" for x in planned)):
        raise ValueError("gap_tolerant applies only to monthly archives, alone")
    if not isinstance(planned, tuple) or not planned:
        raise ValueError("planned archives required")
    if not all(isinstance(x, PlannedArchive) for x in planned):
        raise ValueError("planned must contain PlannedArchive values")
    if not isinstance(data_dir, Path):
        raise ValueError("data_dir must be an explicit Path")
    root = _forbid_temporary(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    staging = root / _STAGING
    staging.mkdir(exist_ok=True)
    results: list[CollectedArchive] = []

    for item in planned:
        final_zip, final_sum = root / item.zip_name, root / item.checksum_name
        final_receipt = root / item.receipt_name
        if final_zip.exists() or final_sum.exists() or final_receipt.exists():
            result = _reverify_existing(
                item, root, base_asset=base_asset, quote_asset=quote_asset,
                partial_daily_ok=partial_daily_ok, gap_tolerant=gap_tolerant,
            )
        else:
            sidecar = _checked_fetch(fetch, item.checksum_url, _CHECKSUM_LIMIT)
            expected = _sidecar_digest(sidecar, item.zip_name)
            raw_zip = _checked_fetch(fetch, item.zip_url, _MAX_ZIP_BYTES)
            digest = hashlib.sha256(raw_zip).hexdigest()
            if not hmac.compare_digest(expected, digest):
                raise ValueError(f"SHA-256 mismatch for downloaded {item.zip_name}")
            downloaded_at = clock()
            stamp = _stamp(downloaded_at)
            stage_zip, stage_sum = staging / item.zip_name, staging / item.checksum_name
            for leftover in (stage_zip, stage_sum):
                leftover.unlink(missing_ok=True)
            try:
                _write_new(stage_zip, raw_zip)
                _write_new(stage_sum, sidecar)
                # Same TB-005-G gate as manual files: content, coverage, units.
                _, candles = _validated_candles(
                    stage_zip, stage_sum, base_asset=base_asset,
                    quote_asset=quote_asset, obtained_at_utc=stamp,
                    partial_daily_ok=partial_daily_ok, gap_tolerant=gap_tolerant,
                )
                receipt = {
                    "schema": RECEIPT_SCHEMA,
                    "zip_url": item.zip_url,
                    "checksum_url": item.checksum_url,
                    "zip_filename": item.zip_name,
                    "zip_bytes": len(raw_zip),
                    "zip_sha256": digest,
                    "checksum_file_sha256": hashlib.sha256(sidecar).hexdigest(),
                    "downloaded_at_utc": stamp,
                    "candles": candles,
                    "transport": "HTTPS_GET_PUBLIC_NO_CREDENTIALS",
                    "checksum_status": "MATCHED_SIDECAR_FROM_SAME_PUBLIC_HOST",
                    "origin_authenticity": "UNSIGNED_SAME_HOST_SIDECAR",
                    "availability_model": "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED",
                }
                if gap_tolerant:
                    parsed = parse_kline_archive(stage_zip, stage_sum, base_asset=base_asset,
                                                 quote_asset=quote_asset)
                    receipt["dropped_candles"] = parsed.dropped
                    receipt["missing_slots"] = parsed.missing_slots
                if partial_daily_ok:
                    receipt["dropped_candles"] = (
                        parse_daily_archive_detailed(stage_zip, stage_sum)[1])
                _write_new(staging / item.receipt_name, (
                    json.dumps(receipt, sort_keys=True, indent=2) + "\n"
                ).encode("utf-8"))
                # Receipt last: a receipt only appears with verified bytes.
                os.replace(stage_zip, final_zip)
                os.replace(stage_sum, final_sum)
                os.replace(staging / item.receipt_name, final_receipt)
            finally:
                for leftover in (stage_zip, stage_sum, staging / item.receipt_name):
                    leftover.unlink(missing_ok=True)
            result = CollectedArchive(
                item, final_zip, final_sum, final_receipt, digest, stamp,
                candles, "DOWNLOADED_VERIFIED",
            )
        results.append(result)
        if progress is not None:
            progress(result)
    try:
        staging.rmdir()
    except OSError:
        pass
    return tuple(results)
