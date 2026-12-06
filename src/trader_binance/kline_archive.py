"""TB-009-E: gap-tolerant reader of monthly Spot kline archives (any interval).

Same integrity and data-quality rules as the TB-006-F daily reader
(`xs_data.parse_daily_archive_detailed`), generalized to 15m/1h/4h/1d:

- REFUSED (integrity): checksum mismatch, ZIP layout, column count,
  unparsable numbers, open time off the interval grid or not in
  milliseconds, duplicates/out of order, candles outside the month.
- DROPPED (one candle, counted): truncated candle, ghost row after a
  truncation, non-positive price, inconsistent OHLC, zero quote volume.
- MISSING slots (exchange outages, typical in 2018-2019) are allowed and
  COUNTED; candles are never invented. Downstream code splits the history
  into contiguous runs, so no indicator ever spans a gap.

The 2025 holdout is SEALED: any archive month from 2025-01 on is refused.
Local file I/O only; no network. Origin authenticity is NOT established
(UNVERIFIED_SIDECAR_ORIGIN; availability ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED).
"""
from __future__ import annotations

import calendar
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
import re

from .binance_spot_archive import (
    _INTERVALS, _MAX_ZIP_BYTES, _checked_local_sidecar, _extract_single_csv, _read_raw,
)
from .local_spot_csv import _decode, _number
from .market import Candle, SpotSymbol
from .replay import CandleReceipt
from .xs_data import ANOMALIES, SEALED_MONTH

_UINT = re.compile(r"(?:0|[1-9][0-9]*)\Z", re.ASCII)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_NAME = re.compile(r"([A-Z0-9]{2,20})-([0-9]+[mhd])-([0-9]{4}-[0-9]{2})\.zip\Z", re.ASCII)
SOURCE = "BINANCE_PUBLIC_ARCHIVE"


def _uint(value: str, label: str) -> int:
    if len(value) > 20 or not _UINT.fullmatch(value):
        raise ValueError(f"{label} must be an unsigned integer")
    return int(value)


# TB-009-E data-quality rule, added after BTCUSDT-15m-2020-12 (row of
# 2020-12-21 14:00 UTC, exchange maintenance): a row on the interval grid,
# strictly after the previous row and inside the month, with close time
# BEFORE its open time, zero base and quote volume and zero trades, carries
# no traded price. It is dropped and counted, like a missing slot. Decided
# from the row's format only (no return was looked at). Any other timestamp
# defect still refuses the archive.
MAINTENANCE_GHOST = "ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN"


def _maintenance_ghost(values: list[str], opening: int, closing: int, step_ms: int,
                       previous: int, first: datetime, end: datetime) -> bool:
    if opening % step_ms or closing >= opening or opening <= previous:
        return False
    if not first <= _EPOCH + timedelta(milliseconds=opening) < end:
        return False
    try:
        zero = (_number(values[5], "base_volume", positive=False) == 0
                and _number(values[7], "quote_volume", positive=False) == 0
                and _uint(values[8], "trades") == 0)
    except (ValueError, OverflowError):
        return False
    return zero


@dataclass(frozen=True, slots=True)
class MonthlyKlines:
    symbol: str
    interval: str
    month: str
    candles: tuple[Candle, ...]
    dropped: dict[str, int]
    missing_slots: int
    zip_sha256: str


def parse_kline_archive(
    zip_path: Path, checksum_path: Path, *, base_asset: str, quote_asset: str,
) -> MonthlyKlines:
    match = _NAME.fullmatch(zip_path.name)
    if match is None:
        raise ValueError("expected SYMBOL-INTERVAL-YYYY-MM.zip")
    symbol, interval, month = match.groups()
    if interval not in _INTERVALS:
        raise ValueError(f"unsupported interval {interval}")
    if month >= SEALED_MONTH:
        raise ValueError("2025+ archives are SEALED (D-014/D-023)")
    pair = SpotSymbol("BINANCE", symbol, base_asset, quote_asset)
    step_ms = _INTERVALS[interval] * 1000
    step = timedelta(milliseconds=step_ms)
    raw = _read_raw(zip_path, _MAX_ZIP_BYTES)
    _checked_local_sidecar(zip_path, checksum_path, raw)
    member = _extract_single_csv(raw, zip_path.stem + ".csv")
    year, mon = map(int, month.split("-"))
    first = datetime(year, mon, 1, tzinfo=timezone.utc)
    end = first + timedelta(days=calendar.monthrange(year, mon)[1])
    expected = int((end - first) / step)
    candles: list[Candle] = []
    dropped = {name: 0 for name in ANOMALIES + (MAINTENANCE_GHOST,)}
    previous, rows, truncated_seen = -1, 0, False
    try:
        for values in csv.reader(io.StringIO(_decode(member), newline=""), strict=True):
            if len(values) != 12:
                raise ValueError("native Spot kline must have exactly 12 headerless columns")
            rows += 1
            try:
                opening = _uint(values[0], "open time")
                closing = _uint(values[6], "close time")
                if _maintenance_ghost(values, opening, closing, step_ms, previous, first, end):
                    dropped[MAINTENANCE_GHOST] += 1
                    continue
                if opening % step_ms or not opening < closing <= opening + step_ms - 1:
                    raise ValueError("timestamps not on the interval grid or not in milliseconds")
                if opening <= previous:
                    raise ValueError("timestamps not strictly increasing")
                start = _EPOCH + timedelta(milliseconds=opening)
                if not first <= start < end:
                    raise ValueError("candle outside the archive month")
                ohlc = [_number(values[i], "OHLC", positive=False) for i in (1, 2, 3, 4)]
                base_volume = _number(values[5], "base_volume", positive=False)
                volume = _number(values[7], "quote_volume", positive=False)
            except (ValueError, OverflowError) as exc:
                if not truncated_seen:
                    raise ValueError(str(exc)) from exc
                dropped["GHOST_ROW_AFTER_TRUNCATION"] += 1
                continue
            previous = opening
            o, h, low, c = ohlc
            if closing != opening + step_ms - 1:
                dropped["TRUNCATED_CANDLE"] += 1
                truncated_seen = True
            elif min(ohlc) <= 0:
                dropped["NON_POSITIVE_PRICE"] += 1
            elif not (low <= min(o, c) and h >= max(o, c)):
                dropped["INCONSISTENT_OHLC"] += 1
            elif volume == 0:
                dropped["ZERO_VOLUME_CANDLE"] += 1
            else:
                candles.append(Candle(
                    pair, step, start, start + step, o, h, low, c, base_volume, volume,
                    SOURCE, f"{symbol}-{interval}-{opening}", True,
                ))
    except csv.Error as exc:
        raise ValueError("malformed native CSV") from exc
    if rows == 0:
        raise ValueError("archive has no candles")
    return MonthlyKlines(symbol, interval, month, tuple(candles),
                         {k: v for k, v in dropped.items() if v},
                         expected - len(candles), hashlib.sha256(raw).hexdigest())


def contiguous_runs(candles: tuple[Candle, ...]) -> tuple[tuple[Candle, ...], ...]:
    """Split ordered candles at every gap; each run has no missing slot."""
    runs: list[list[Candle]] = []
    for c in candles:
        if runs and runs[-1][-1].close_time == c.open_time:
            runs[-1].append(c)
        elif runs and c.open_time <= runs[-1][-1].open_time:
            raise ValueError("candles must be strictly increasing")
        else:
            runs.append([c])
    return tuple(tuple(r) for r in runs)


def as_receipts(candles: tuple[Candle, ...]) -> tuple[CandleReceipt, ...]:
    """Historical model: each candle assumed available at its close (D-009)."""
    return tuple(CandleReceipt(c, c.close_time, c.close_time) for c in candles)


def dataset_sha256(months: tuple[MonthlyKlines, ...]) -> str:
    """Fingerprint of the exact archives used (for the research ledger)."""
    h = hashlib.sha256()
    for m in sorted(months, key=lambda x: (x.symbol, x.interval, x.month)):
        h.update(f"{m.symbol}|{m.interval}|{m.month}|{m.zip_sha256}\n".encode("ascii"))
    return h.hexdigest()


def load_months(
    data_dir: Path, symbol: str, interval: str, months: tuple[str, ...], *,
    base_asset: str, quote_asset: str,
) -> tuple[MonthlyKlines, ...]:
    out = []
    for month in months:
        name = f"{symbol}-{interval}-{month}.zip"
        out.append(parse_kline_archive(data_dir / name, data_dir / (name + ".CHECKSUM"),
                                       base_asset=base_asset, quote_asset=quote_asset))
    return tuple(out)
