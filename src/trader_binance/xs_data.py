"""TB-006-F: point-in-time multi-symbol daily data for the P4 portfolio study.

Pure, offline helpers (no network I/O here; CI forbids it in `src/`):

- `parse_s3_listing`: parse ONE page of the public archive's bucket listing
  (names only, never prices), as fetched by the example CLI.
- `classify_base`: exclusion rules FIXED in the TB-006-F pre-registration
  (stablecoins/fiat/gold and leveraged tokens). Nothing else is excluded.
- `parse_daily_archive`: like the TB-005-G converter but for a universe that
  lists and delists: a monthly 1d archive may cover only PART of its month
  (listing/delisting month or exchange gap). Rows must still be aligned to
  the UTC day grid, strictly increasing, inside the month, in milliseconds,
  and the ZIP must match its `.CHECKSUM`. Missing days are allowed and
  later handled by the listing-epoch rule.
- `load_universe`: read every collected archive of a universe manifest and
  return per-symbol daily bars plus a dataset SHA-256 for the ledger.

The 2025 holdout is SEALED: any month from 2025-01 on is refused.
"""
from __future__ import annotations

import calendar
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import re

from .binance_spot_archive import _checked_local_sidecar, _extract_single_csv, _read_raw
from .local_spot_csv import _decode, _number

QUOTE = "USDT"
SEALED_MONTH = "2025-01"
UNIVERSE_SCHEMA = "TB-006-F-UNIVERSE-LISTING/v1"
_MONTH_RE = re.compile(r"[0-9]{4}-[0-9]{2}\Z", re.ASCII)
_SYMBOL_RE = re.compile(r"[A-Z0-9]{2,20}\Z", re.ASCII)
_UINT = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_DAY_MS = 86_400_000
_MAX_ZIP_BYTES = 200_000

# Pre-registration TB-006-F, "Exclusões fixadas antes dos dados".
STABLE_FIAT_GOLD = frozenset({
    "USDC", "BUSD", "TUSD", "PAX", "USDP", "DAI", "FDUSD", "USDS", "USDSB",
    "UST", "USTC", "SUSD", "USDE", "USD1", "RLUSD", "XUSD", "BFUSD", "AEUR",
    "EUR", "EURI", "GBP", "AUD", "BKRW", "PAXG", "XAUT",
})
_LEVERAGED_SUFFIXES = ("DOWN", "BULL", "BEAR", "UP")


def classify_base(base: str, all_bases: frozenset[str]) -> str | None:
    """Return the exclusion reason, or None if the base asset is eligible."""
    if base in STABLE_FIAT_GOLD or "USD" in base:
        return "STABLE_FIAT_OR_GOLD"
    for suffix in _LEVERAGED_SUFFIXES:
        if base.endswith(suffix):
            stem = base[: -len(suffix)]
            if stem == "" or stem in all_bases:
                return "LEVERAGED_TOKEN"
    return None


@dataclass(frozen=True, slots=True)
class ListingPage:
    prefixes: tuple[str, ...]
    keys: tuple[str, ...]
    truncated: bool
    next_marker: str | None


def parse_s3_listing(xml_bytes: bytes) -> ListingPage:
    """Regex parse of a ListBucketResult page (no XML entity expansion)."""
    if not isinstance(xml_bytes, bytes) or len(xml_bytes) > 5_000_000:
        raise ValueError("listing page must be bytes below 5 MB")
    text = xml_bytes.decode("utf-8")
    if "<ListBucketResult" not in text or "<!ENTITY" in text or "<!DOCTYPE" in text:
        raise ValueError("not a plain S3 ListBucketResult page")
    prefixes = tuple(re.findall(r"<CommonPrefixes><Prefix>([^<]*)</Prefix></CommonPrefixes>", text))
    keys = tuple(re.findall(r"<Key>([^<]*)</Key>", text))
    truncated = "<IsTruncated>true</IsTruncated>" in text
    marker = re.search(r"<NextMarker>([^<]*)</NextMarker>", text)
    next_marker = marker.group(1) if marker else (keys[-1] if truncated and keys else None)
    if truncated and next_marker is None:
        raise ValueError("truncated listing without a continuation marker")
    return ListingPage(prefixes, keys, truncated, next_marker)


def months_from_keys(symbol: str, keys: tuple[str, ...]) -> tuple[str, ...]:
    """Months (YYYY-MM, before the sealed 2025) that have BOTH zip and CHECKSUM."""
    head = f"data/spot/monthly/klines/{symbol}/1d/{symbol}-1d-"
    zips, sums = set(), set()
    for key in keys:
        if not key.startswith(head):
            continue
        tail = key[len(head):]
        if tail.endswith(".zip.CHECKSUM"):
            sums.add(tail[:-13])
        elif tail.endswith(".zip"):
            zips.add(tail[:-4])
    both = {m for m in zips & sums if _MONTH_RE.fullmatch(m) and m < SEALED_MONTH}
    return tuple(sorted(both))


def build_universe_manifest(
    symbol_months: dict[str, tuple[str, ...]], *, listed_at_utc: str, source: str,
) -> dict[str, object]:
    """Deterministic manifest: included symbols with months, excluded with reason."""
    usdt = sorted(s for s in symbol_months if s.endswith(QUOTE) and len(s) > len(QUOTE))
    # Names outside [A-Z0-9] only appeared after 2024; with no pre-2025 month
    # they are irrelevant, otherwise the manifest is refused.
    odd = [s for s in usdt if not _SYMBOL_RE.fullmatch(s)]
    if any(symbol_months[s] for s in odd):
        raise ValueError(f"unexpected symbol names with pre-2025 data: {odd}")
    usdt = [s for s in usdt if _SYMBOL_RE.fullmatch(s)]
    bases = frozenset(s[: -len(QUOTE)] for s in usdt)
    included: dict[str, list[str]] = {}
    excluded: dict[str, str] = {}
    for symbol in usdt:
        reason = classify_base(symbol[: -len(QUOTE)], bases)
        if reason is not None:
            excluded[symbol] = reason
        elif symbol_months[symbol]:
            included[symbol] = list(symbol_months[symbol])
    return {
        "schema": UNIVERSE_SCHEMA,
        "source": source,
        "listed_at_utc": listed_at_utc,
        "interval": "1d",
        "granularity": "monthly",
        "last_month_inclusive": "2024-12",
        "symbols": included,
        "excluded": excluded,
        "note": "Names and month availability only; no prices. 2025 SEALED.",
    }


def read_universe_manifest(path: Path) -> dict[str, tuple[str, ...]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema") != UNIVERSE_SCHEMA:
        raise ValueError("unknown universe manifest schema")
    out: dict[str, tuple[str, ...]] = {}
    for symbol, months in data["symbols"].items():
        if not _SYMBOL_RE.fullmatch(symbol) or not symbol.endswith(QUOTE):
            raise ValueError(f"bad symbol {symbol!r} in manifest")
        for month in months:
            if not _MONTH_RE.fullmatch(month) or month >= SEALED_MONTH:
                raise ValueError(f"{symbol}: month {month!r} invalid or SEALED (2025+)")
        out[symbol] = tuple(months)
    return out


@dataclass(frozen=True, slots=True)
class DailyBar:
    day: date  # UTC open date of the daily candle
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    quote_volume: Decimal


def _uint(value: str, label: str) -> int:
    if len(value) > 20 or not _UINT.fullmatch(value):
        raise ValueError(f"{label} must be an unsigned integer")
    return int(value)


def parse_daily_archive(zip_path: Path, checksum_path: Path) -> tuple[DailyBar, ...]:
    """Checksum-verified monthly 1d archive; partial months allowed (see module doc)."""
    return parse_daily_archive_detailed(zip_path, checksum_path)[0]


# Data-quality rules (TB-006-F, fixed before any result was seen). A dropped
# candle is treated exactly like a MISSING day: the symbol is not eligible
# while it lies inside the 30-day window, 7+ missing days start a new
# listing epoch, and a held position without a candle is sold by the
# pre-registered forced exit (last complete close, +200 bps).
ANOMALIES = (
    "TRUNCATED_CANDLE",      # closes before the end of its UTC day (halt, delisting)
    "ZERO_VOLUME_CANDLE",    # quote volume 0: nothing traded, price not tradable
    "NON_POSITIVE_PRICE",    # an OHLC field <= 0
    "INCONSISTENT_OHLC",     # low above open/close or high below them
    "GHOST_ROW_AFTER_TRUNCATION",  # malformed row AFTER a truncated candle
)


def parse_daily_archive_detailed(
    zip_path: Path, checksum_path: Path,
) -> tuple[tuple[DailyBar, ...], dict[str, int]]:
    """(usable daily bars, {anomaly: dropped candles}).

    Integrity problems still REFUSE the archive: checksum, ZIP layout, column
    count, unparsable numbers, timestamps off the UTC day grid or not in
    milliseconds, duplicates/out of order, candles outside the month. Data
    problems in a single candle (see ANOMALIES) drop that candle only.
    """
    match = re.fullmatch(r"([A-Z0-9]+)-1d-([0-9]{4}-[0-9]{2})\.zip", zip_path.name, re.ASCII)
    if match is None:
        raise ValueError("expected SYMBOL-1d-YYYY-MM.zip")
    month = match.group(2)
    if month >= SEALED_MONTH:
        raise ValueError("2025+ archives are SEALED for TB-006-F")
    raw = _read_raw(zip_path, _MAX_ZIP_BYTES)
    _checked_local_sidecar(zip_path, checksum_path, raw)
    member = _extract_single_csv(raw, zip_path.stem + ".csv")
    year, mon = map(int, month.split("-"))
    first = date(year, mon, 1)
    last = date(year, mon, calendar.monthrange(year, mon)[1])
    bars: list[DailyBar] = []
    dropped = {name: 0 for name in ANOMALIES}
    previous = -1
    rows = 0
    truncated_seen = False
    try:
        for values in csv.reader(io.StringIO(_decode(member), newline=""), strict=True):
            if len(values) != 12:
                raise ValueError("native Spot kline must have exactly 12 headerless columns")
            rows += 1
            try:
                opening = _uint(values[0], "open time")
                closing = _uint(values[6], "close time")
                if opening % _DAY_MS or not opening < closing <= opening + _DAY_MS - 1:
                    raise ValueError("timestamps not on the UTC day grid or not in milliseconds")
                if opening <= previous:
                    raise ValueError("timestamps not strictly increasing")
                day = (_EPOCH + timedelta(milliseconds=opening)).date()
                if not first <= day <= last:
                    raise ValueError("candle outside the archive month")
                ohlc = [_number(values[i], "OHLC", positive=False) for i in (1, 2, 3, 4)]
                volume = _number(values[7], "quote_volume", positive=False)
            except (ValueError, OverflowError) as exc:
                # After a truncated candle (halt/delisting) the archive may carry
                # ghost rows (e.g. KLAYUSDT 2024-10: microseconds, close before
                # open). Those are dropped; before any truncation it is an
                # integrity failure and the archive is refused.
                if not truncated_seen:
                    raise ValueError(str(exc)) from exc
                dropped["GHOST_ROW_AFTER_TRUNCATION"] += 1
                continue
            previous = opening
            o, h, low, c = ohlc
            if closing != opening + _DAY_MS - 1:
                dropped["TRUNCATED_CANDLE"] += 1
                truncated_seen = True
            elif min(ohlc) <= 0:
                dropped["NON_POSITIVE_PRICE"] += 1
            elif not (low <= min(o, c) and h >= max(o, c)):
                dropped["INCONSISTENT_OHLC"] += 1
            elif volume == 0:
                dropped["ZERO_VOLUME_CANDLE"] += 1
            else:
                bars.append(DailyBar(day, o, h, low, c, volume))
    except csv.Error as exc:
        raise ValueError("malformed native CSV") from exc
    if rows == 0:
        raise ValueError("archive has no candles")
    return tuple(bars), {k: v for k, v in dropped.items() if v}


def load_universe(
    data_dir: Path, symbol_months: dict[str, tuple[str, ...]],
    anomalies: dict[str, dict[str, int]] | None = None,
) -> tuple[dict[str, tuple[DailyBar, ...]], str]:
    """Read data_dir/SYMBOL/SYMBOL-1d-YYYY-MM.zip(+.CHECKSUM) for every listed month.

    Returns bars per symbol and the SHA-256 of the sorted (file, zip SHA-256)
    list, which identifies the dataset in the research ledger.
    """
    series: dict[str, tuple[DailyBar, ...]] = {}
    digest_lines: list[str] = []
    for symbol in sorted(symbol_months):
        bars: list[DailyBar] = []
        for month in symbol_months[symbol]:
            name = f"{symbol}-1d-{month}.zip"
            zip_path = data_dir / symbol / name
            sidecar = data_dir / symbol / (name + ".CHECKSUM")
            if not zip_path.is_file() or not sidecar.is_file():
                raise ValueError(f"missing collected archive {symbol}/{name}; run the collector")
            got, dropped = parse_daily_archive_detailed(zip_path, sidecar)
            bars.extend(got)
            if dropped and anomalies is not None:
                anomalies[name] = dropped
            digest_lines.append(f"{name} {hashlib.sha256(zip_path.read_bytes()).hexdigest()}")
        for a, b in zip(bars, bars[1:]):
            if b.day <= a.day:
                raise ValueError(f"{symbol}: months overlap or are out of order")
        series[symbol] = tuple(bars)
    dataset = hashlib.sha256("\n".join(sorted(digest_lines)).encode("ascii")).hexdigest()
    return series, dataset
