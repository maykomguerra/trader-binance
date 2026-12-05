"""TB-005-I: assemble consecutive checked local Spot archives for causal research.

All sources remain local and UNAUTHENTICATED. Reuses TB-005-G ZIP converter
and TB-005-F normalized admission/replay; does not implement another parser,
exchange client, trader, optimizer, risk authority, or historical clock.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .binance_spot_archive import convert_binance_spot_zip, _read_raw
from .local_spot_csv import (
    ASSUMPTION, COLUMNS, SCHEMA, LocalSpotImport, load_local_spot_csv,
)

_MAX_ARCHIVES = 12
_MAX_RESEARCH_SLOTS = 512  # TB-005-I default research bundle
# TB-005-L long collected history: bounded by TB-005-F rows (10,000) / bytes.
_MAX_LONG_ARCHIVES = 400
_MAX_LONG_SLOTS = 10_000
_MAX_COMBINED_BYTES = 2_000_000
_BUNDLE_SCHEMA = "TB-SPOT-ARCHIVE-BUNDLE/v1"
_HEADER = (",".join(COLUMNS) + "\n").encode("ascii")


@dataclass(frozen=True, slots=True)
class LocalArchivePair:
    """User-explicit local files and an UNVERIFIED obtaining-time claim."""

    zip_path: Path
    checksum_path: Path
    obtained_at_utc: str

    def __post_init__(self) -> None:
        if not isinstance(self.zip_path, Path) or not isinstance(self.checksum_path, Path):
            raise ValueError("each source needs explicit local Path values")
        if not isinstance(self.obtained_at_utc, str):
            raise ValueError("each source needs an explicit obtaining time")


@dataclass(frozen=True, slots=True)
class ArchiveCustody:
    ordinal: int
    zip_filename: str
    checksum_filename: str
    zip_sha256: str
    checksum_file_sha256: str
    normalized_part_sha256: str
    first_bar_index: int  # inclusive
    next_bar_index: int  # exclusive
    start_utc: datetime
    end_utc: datetime
    candles: int
    declared_obtained_at_utc: datetime
    checksum_status: str = "MATCHED_SUPPLIED_LOCAL_SIDECAR"
    origin_authenticity: str = "UNVERIFIED_SIDECAR_ORIGIN"


@dataclass(frozen=True, slots=True)
class CombinedSpotHistory:
    """Complete sealed output. Sum of file histories is not source attestation."""

    admitted: LocalSpotImport
    normalized_csv: bytes
    manifest_json: bytes
    custody_json: bytes
    custody: tuple[ArchiveCustody, ...]

    @property
    def candles_count(self) -> int:
        return self.admitted.candles_count


def _stamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def combine_checked_spot_archives(
    sources: tuple[LocalArchivePair, ...],
    *,
    base_asset: str,
    quote_asset: str,
) -> CombinedSpotHistory:
    """Combine 2..12 EXPLICIT chronological archives; reject any uncertainty.

    No directory scanning, download, sorting, gaps, overlapped dates or
    partial results. One invalid archive blocks the complete combined import.
    Every local sidecar is checked by TB-005-G; none is independently signed.
    Returned receipts use the *assumption* of availability at candle close.
    """
    return _combine(
        sources, base_asset=base_asset, quote_asset=quote_asset,
        max_archives=_MAX_ARCHIVES, max_slots=_MAX_RESEARCH_SLOTS,
        provider="BINANCE_MULTI_PUBLIC_ARCHIVES_UNVERIFIED",
    )


def combine_long_spot_history(
    sources: tuple[LocalArchivePair, ...],
    *,
    base_asset: str,
    quote_asset: str,
) -> CombinedSpotHistory:
    """TB-005-L: same checks as TB-005-I for 2..400 archives / 10,000 candles.

    Intended for months of collected public archives. Every archive is still
    re-verified by TB-005-G and the whole series by TB-005-F.
    """
    return _combine(
        sources, base_asset=base_asset, quote_asset=quote_asset,
        max_archives=_MAX_LONG_ARCHIVES, max_slots=_MAX_LONG_SLOTS,
        provider="BINANCE_COLLECTED_PUBLIC_ARCHIVES_SIDECAR_UNSIGNED",
    )


def _combine(
    sources: tuple[LocalArchivePair, ...],
    *,
    base_asset: str,
    quote_asset: str,
    max_archives: int,
    max_slots: int,
    provider: str,
) -> CombinedSpotHistory:
    if (not isinstance(sources, tuple)
        or not 2 <= len(sources) <= max_archives
        or not all(isinstance(item, LocalArchivePair) for item in sources)):
        raise ValueError(
            f"sources must be a bounded tuple of 2..{max_archives} LocalArchivePair"
        )
    if len({item.zip_path.name for item in sources}) != len(sources):
        raise ValueError("duplicate archive names are not allowed")

    pieces: list[bytes] = []
    custody: list[ArchiveCustody] = []
    total = 0
    prior_end: datetime | None = None
    pair = None
    timeframe = None
    obtained_dates: list[datetime] = []

    for ordinal, source in enumerate(sources, start=1):
        # Existing converter checks full native period, 12 columns, ZIP members,
        # per-file SHA-256, UTF-8, timestamp precision, and TB-005-F replay.
        result = convert_binance_spot_zip(
            source.zip_path, source.checksum_path,
            base_asset=base_asset, quote_asset=quote_asset,
            obtained_at_utc=source.obtained_at_utc,
        )
        part = result.admitted
        window = part.historical_window
        if pair is None:
            pair = window.pair
            timeframe = window.timeframe
        elif window.pair != pair or window.timeframe != timeframe:
            raise ValueError("archives must use exactly one Spot pair and timeframe")
        if prior_end is not None:
            if window.start < prior_end:
                raise ValueError("overlapping or reversed archive time windows")
            if window.start > prior_end:
                raise ValueError("missing archive period/gap between consecutive windows")
        if total + part.candles_count > max_slots:
            raise ValueError("combined history exceeds TB-005-E research slot budget")
        if not result.normalized_csv.startswith(_HEADER):
            raise AssertionError("TB-005-G output violated normalized CSV contract")
        payload = result.normalized_csv[len(_HEADER):]
        if not payload.endswith(b"\n"):
            raise AssertionError("TB-005-G output missing terminal newline")
        pieces.append(payload)
        obtained_dates.append(part.provenance.declared_obtained_at_utc)
        custody.append(ArchiveCustody(
            ordinal=ordinal,
            zip_filename=source.zip_path.name,
            checksum_filename=source.checksum_path.name,
            zip_sha256=result.zip_sha256,
            checksum_file_sha256=hashlib.sha256(
                _read_raw(source.checksum_path, 256)
            ).hexdigest(),
            normalized_part_sha256=hashlib.sha256(result.normalized_csv).hexdigest(),
            first_bar_index=total,
            next_bar_index=total + part.candles_count,
            start_utc=window.start,
            end_utc=window.end,
            candles=part.candles_count,
        # the source has its own declared obtained_at, NOT a verified timestamp
            declared_obtained_at_utc=part.provenance.declared_obtained_at_utc,
        ))
        total += part.candles_count
        prior_end = window.end

    assert pair is not None and timeframe is not None and prior_end is not None
    normalized = _HEADER + b"".join(pieces)
    if len(normalized) > _MAX_COMBINED_BYTES:
        raise ValueError("combined normalized CSV exceeds TB-005-F byte budget")
    initial = custody[0].start_utc
    manifest = {
        "format_version": SCHEMA,
        "venue": pair.venue,
        "symbol": pair.symbol,
        "base_asset": pair.base_asset,
        "quote_asset": pair.quote_asset,
        "timeframe_seconds": int(timeframe.total_seconds()),
        "start_utc": _stamp(initial),
        "end_utc": _stamp(prior_end),
        "row_count": total,
        "csv_sha256": hashlib.sha256(normalized).hexdigest(),
        "declared_provider": provider,
        "acquisition_reference": f"{len(sources)} local ZIP+CHECKSUM pairs; see custody file",
        "declared_obtained_at_utc": _stamp(max(obtained_dates)),
        "availability_model": ASSUMPTION,
    }
    manifest_bytes = (json.dumps(
        manifest, sort_keys=True, separators=(",", ":")
    ) + "\n").encode("utf-8")
    manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
    custody_document = {
        "bundle_version": _BUNDLE_SCHEMA,
        "symbol": pair.symbol,
        "timeframe_seconds": int(timeframe.total_seconds()),
        "start_utc": _stamp(initial),
        "end_utc": _stamp(prior_end),
        "row_count": total,
        "normalized_csv_sha256": manifest["csv_sha256"],
        "normalized_manifest_sha256": manifest_sha,
        "availability_model": ASSUMPTION,
        "source_authenticity": "UNVERIFIED_LOCAL_SIDECARS",
        "archives": [
            {
                "ordinal": record.ordinal,
                "zip_filename": record.zip_filename,
                "checksum_filename": record.checksum_filename,
                "zip_sha256": record.zip_sha256,
                "checksum_file_sha256": record.checksum_file_sha256,
                "normalized_part_sha256": record.normalized_part_sha256,
                "first_bar_index": record.first_bar_index,
                "next_bar_index": record.next_bar_index,
                "start_utc": _stamp(record.start_utc),
                "end_utc": _stamp(record.end_utc),
                "candles": record.candles,
                "declared_obtained_at_utc": _stamp(record.declared_obtained_at_utc),
                "checksum_status": record.checksum_status,
                "origin_authenticity": record.origin_authenticity,
            }
            for record in custody
        ],
    }
    custody_bytes = (json.dumps(
        custody_document, sort_keys=True, separators=(",", ":")
    ) + "\n").encode("utf-8")
    # Reuse TB-005-F final gate: no independent trading/replay implementation.
    with TemporaryDirectory() as temp:
        root = Path(temp)
        csv_path = root / "combined.csv"
        manifest_path = root / "combined.json"
        csv_path.write_bytes(normalized)
        manifest_path.write_bytes(manifest_bytes)
        admitted = load_local_spot_csv(csv_path, manifest_path)

    if admitted.candles_count != total:
        raise AssertionError("combined replay does not agree with per-file coverage")
    return CombinedSpotHistory(
        admitted, normalized, manifest_bytes, custody_bytes, tuple(custody),
    )


def write_combined_spot_files(
    report: CombinedSpotHistory,
    csv_destination: Path,
    manifest_destination: Path,
    custody_destination: Path,
) -> None:
    """Only three explicit output paths; fail without replacing existing files."""
    if not isinstance(report, CombinedSpotHistory):
        raise ValueError("report must be a CombinedSpotHistory")
    paths = (csv_destination, manifest_destination, custody_destination)
    if not all(isinstance(x, Path) for x in paths) or len(set(paths)) != 3:
        raise ValueError("three distinct explicit output Paths required")
    if any(path.exists() for path in paths):
        raise ValueError("refuse to overwrite output files")
    written: list[Path] = []
    try:
        for path, data in zip(
            paths,
            (report.normalized_csv, report.manifest_json, report.custody_json),
        ):
            with path.open("xb") as stream:
                written.append(path)
                stream.write(data)
    except OSError:
        for path in written:
            path.unlink(missing_ok=True)
        raise
