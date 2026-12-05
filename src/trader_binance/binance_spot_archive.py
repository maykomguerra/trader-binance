"""TB-005-G: offline conversion of public-style Binance Spot kline ZIP archives.

NO network I/O, SDK, credentials, broker integration, execution or orders.
Native daily/monthly ZIP filenames and 12-column headerless klines are
validated against a supplied local .CHECKSUM sidecar, then converted into
TB-005-F normalized CSV + manifest, which are revalidated by the EXISTING
local_spot_csv importer. The sidecar's actual origin is NOT authenticated.
"""
from __future__ import annotations

import calendar
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
from pathlib import Path
import re
import stat
from tempfile import TemporaryDirectory
import zipfile

from .local_spot_csv import (
    ASSUMPTION, COLUMNS, SCHEMA, LocalSpotImport,
    _decode, _number, _time_utc, load_local_spot_csv,
)
from .market import SpotSymbol

_INTERVALS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900,
    "30m": 1800, "1h": 3600, "2h": 7200,
    "4h": 14400, "6h": 21600, "8h": 28800,
    "12h": 43200, "1d": 86400,
}
_ZIP_NAME = re.compile(
    r"(?P<symbol>[A-Z0-9]+)-(?P<interval>1m|3m|5m|15m|30m|1h|2h|4h|6h|8h|12h|1d)-"
    r"(?P<date>[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?)\.zip\Z",
    re.ASCII,
)
_UINT = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)
_MAX_ZIP_BYTES = 2_200_000
_MAX_MEMBER_BYTES = 2_000_000
_MAX_CONVERTED_BYTES = 2_000_000
_MAX_ROWS = 10_000
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MICROS_CHANGE = datetime(2025, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True, slots=True)
class ConvertedBinanceSpotArchive:
    """Fully checked local content, without source-authenticity proof."""

    normalized_csv: bytes
    manifest_json: bytes
    admitted: LocalSpotImport
    zip_sha256: str
    local_checksum_status: str = "MATCHED_SUPPLIED_LOCAL_SIDECAR"
    authenticity: str = "UNVERIFIED_SIDECAR_ORIGIN"


def _read_raw(path: Path, size_limit: int) -> bytes:
    if not isinstance(path, Path) or path.is_symlink() or not path.is_file():
        raise ValueError("archive/checksum must be explicit local nonsymlink files")
    with path.open("rb") as stream:
        data = stream.read(size_limit + 1)
    if not data or len(data) > size_limit:
        raise ValueError("local archive/checksum empty or too large")
    return data


def _unsigned(value: str, label: str, max_chars: int = 20) -> int:
    if not isinstance(value, str) or len(value) > max_chars or not _UINT.fullmatch(value):
        raise ValueError(f"{label} invalid nonnegative integer")
    return int(value)


def _period_bounds(name: str, seconds: int) -> tuple[datetime, datetime, int]:
    try:
        if len(name) == 10:
            opening = date.fromisoformat(name)
            days = 1
        elif len(name) == 7:
            year, month = map(int, name.split("-"))
            opening = date(year, month, 1)
            days = calendar.monthrange(year, month)[1]
        else:
            raise ValueError("date portion invalid")
    except ValueError as exc:
        raise ValueError("invalid date in native archive filename") from exc
    start = datetime(opening.year, opening.month, opening.day, tzinfo=timezone.utc)
    end = start + timedelta(days=days)
    rows = (days * 86400) // seconds
    if (days * 86400) % seconds or not 1 <= rows <= _MAX_ROWS:
        raise ValueError("archive period exceeds normalized offline row budget")
    return start, end, rows


def _checked_local_sidecar(zip_path: Path, checksum_path: Path, raw_zip: bytes) -> str:
    if checksum_path.name != zip_path.name + ".CHECKSUM":
        raise ValueError("checksum must be named exactly ZIP_NAME.CHECKSUM")
    try:
        content = _decode(_read_raw(checksum_path, 256))
    except ValueError as exc:
        raise ValueError("invalid local checksum sidecar") from exc
    lines = content.splitlines()
    if len(lines) != 1:
        raise ValueError("checksum sidecar must have exactly one line")
    # Accept GNU sha256sum format with two spaces or binary-mode asterisk.
    pattern = r"([0-9a-f]{64})[ \t]+(?:\*)?" + re.escape(zip_path.name)
    match = re.fullmatch(pattern, lines[0], flags=re.ASCII)
    if match is None:
        raise ValueError("checksum sidecar filename or SHA-256 syntax invalid")
    digest = hashlib.sha256(raw_zip).hexdigest()
    if not hmac.compare_digest(match.group(1), digest):
        raise ValueError("ZIP SHA-256 mismatch with supplied sidecar")
    return digest


def _extract_single_csv(raw_zip: bytes, expected_csv_name: str) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as archive:
            members = archive.infolist()
            if len(members) != 1:
                raise ValueError("ZIP must contain exactly one CSV member")
            member = members[0]
            if (member.filename != expected_csv_name or member.is_dir()
                or member.flag_bits & 1
                or stat.S_IFMT(member.external_attr >> 16) == stat.S_IFLNK
                or member.file_size > _MAX_MEMBER_BYTES
                or member.compress_size > _MAX_ZIP_BYTES):
                raise ValueError("unsafe ZIP member, name, encryption or inflated size")
            with archive.open(member, "r") as stream:
                data = stream.read(_MAX_MEMBER_BYTES + 1)
            if not data or len(data) > _MAX_MEMBER_BYTES:
                raise ValueError("ZIP CSV member empty or exceeds size limit")
            return data
    except (zipfile.BadZipFile, RuntimeError, EOFError, NotImplementedError) as exc:
        raise ValueError("malformed or unsupported ZIP archive") from exc


def _converted_rows(
    native_csv: bytes,
    *,
    start: datetime,
    seconds: int,
    expected_rows: int,
) -> bytes:
    # The public archive has 12 data fields without a header; no rows may
    # be missing, repeated, out of UTC grid, or use the wrong epoch unit.
    micros = start >= _MICROS_CHANGE
    scale = 1_000_000 if micros else 1_000
    closing_offset = 1
    writer_stream = io.StringIO(newline="")
    writer = csv.writer(writer_stream, lineterminator="\n")
    writer.writerow(COLUMNS)
    reader = csv.reader(io.StringIO(_decode(native_csv), newline=""), strict=True)
    count = 0
    try:
        for values in reader:
            if count >= expected_rows:
                raise ValueError("native CSV exceeds declared full-period coverage")
            if len(values) != 12:
                raise ValueError("native Spot kline must have exactly 12 headerless columns")
            opening_epoch = _unsigned(values[0], "open time")
            closing_epoch = _unsigned(values[6], "inclusive close time")
            required_open = int((start - _EPOCH).total_seconds()) * scale
            required_open += count * seconds * scale
            if opening_epoch != required_open:
                raise ValueError("native timestamps not contiguous, aligned or in correct unit")
            if closing_epoch != opening_epoch + seconds * scale - closing_offset:
                raise ValueError("native closing timestamp/unit inconsistent with interval")
            _unsigned(values[8], "trade count")
            for field in (1, 2, 3, 4):
                _number(values[field], "OHLC", positive=True)
            base = _number(values[5], "base_volume", positive=False)
            quote = _number(values[7], "quote_volume", positive=False)
            taker_base = _number(values[9], "taker_buy_base", positive=False)
            taker_quote = _number(values[10], "taker_buy_quote", positive=False)
            if taker_base > base or taker_quote > quote:
                raise ValueError("taker volume exceeds corresponding total volume")
            if values[11] != "0":
                raise ValueError("native ignored field must be 0")
            stamp = start + timedelta(seconds=seconds * count)
            writer.writerow((
                stamp.strftime("%Y-%m-%dT%H:%M:%SZ"),
                values[1], values[2], values[3], values[4],
                values[5], values[7],
            ))
            count += 1
    except csv.Error as exc:
        raise ValueError("malformed native CSV") from exc
    if count != expected_rows:
        raise ValueError("native CSV does not cover the complete declared period")
    result = writer_stream.getvalue().encode("utf-8")
    if len(result) > _MAX_CONVERTED_BYTES:
        raise ValueError("normalized output exceeds TB-005-F CSV size budget")
    return result


def convert_binance_spot_zip(
    zip_path: Path,
    checksum_path: Path,
    *,
    base_asset: str,
    quote_asset: str,
    obtained_at_utc: str,
) -> ConvertedBinanceSpotArchive:
    """Offline conversion, mandatory checksum; no downloads or user-file writes.

    A matched LOCAL sidecar is not independently authenticated from Binance.
    No claim is made about whether candles were actually received at close.
    """
    if not isinstance(zip_path, Path) or not isinstance(checksum_path, Path):
        raise ValueError("explicit local pathlib.Path values required")
    match = _ZIP_NAME.fullmatch(zip_path.name)
    if match is None:
        raise ValueError("unsupported native ZIP filename/interval")
    pair = SpotSymbol("BINANCE", match.group("symbol"), base_asset, quote_asset)
    seconds = _INTERVALS[match.group("interval")]
    start, end, expected_count = _period_bounds(match.group("date"), seconds)
    obtained = _time_utc(obtained_at_utc, "obtained_at_utc")
    if obtained < end:
        raise ValueError("declared obtain time cannot predate complete archive")
    raw_zip = _read_raw(zip_path, _MAX_ZIP_BYTES)
    digest = _checked_local_sidecar(zip_path, checksum_path, raw_zip)
    member_csv = _extract_single_csv(raw_zip, zip_path.stem + ".csv")
    normalized = _converted_rows(
        member_csv, start=start, seconds=seconds, expected_rows=expected_count,
    )
    manifest = {
        "format_version": SCHEMA,
        "venue": "BINANCE",
        "symbol": pair.symbol,
        "base_asset": pair.base_asset,
        "quote_asset": pair.quote_asset,
        "timeframe_seconds": seconds,
        "start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "row_count": expected_count,
        "csv_sha256": hashlib.sha256(normalized).hexdigest(),
        "declared_provider": "BINANCE_PUBLIC_ARCHIVE_CLAIM_UNVERIFIED",
        "acquisition_reference": "Local " + zip_path.name + " + .CHECKSUM",
        "declared_obtained_at_utc": obtained.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "availability_model": ASSUMPTION,
    }
    serialized = (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")

    # Critically, use the TB-005-F exact parser/replay, not another market gate.
    with TemporaryDirectory() as directory:
        parent = Path(directory)
        csv_file = parent / "normalized.csv"
        manifest_file = parent / "manifest.json"
        csv_file.write_bytes(normalized)
        manifest_file.write_bytes(serialized)
        admitted = load_local_spot_csv(csv_file, manifest_file)

    return ConvertedBinanceSpotArchive(normalized, serialized, admitted, digest)


def write_converted_local(
    report: ConvertedBinanceSpotArchive,
    csv_destination: Path,
    manifest_destination: Path,
) -> None:
    """Optional, explicit outputs; never overwrite; cleanup new files on error."""
    if not isinstance(report, ConvertedBinanceSpotArchive):
        raise ValueError("report must be ConvertedBinanceSpotArchive")
    if not isinstance(csv_destination, Path) or not isinstance(manifest_destination, Path):
        raise ValueError("output paths must be explicit Path values")
    if csv_destination == manifest_destination:
        raise ValueError("output files must be distinct")
    if csv_destination.exists() or manifest_destination.exists():
        raise ValueError("refusing to overwrite existing file")
    created: list[Path] = []
    try:
        for path, data in (
            (csv_destination, report.normalized_csv),
            (manifest_destination, report.manifest_json),
        ):
            with path.open("xb") as handle:
                created.append(path)
                handle.write(data)
    except (OSError, ValueError):
        for path in created:
            path.unlink(missing_ok=True)
        raise
