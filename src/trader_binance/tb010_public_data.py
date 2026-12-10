"""TB-010-A: public data for the AI discovery program (no network I/O here).

Three public datasets of data.binance.vision, all read-only and anonymous:

- ``spot_1h``: Spot klines 1h, monthly files. Keeps the taker-buy volume
  columns (order-flow feature never used before). Partial months are
  admitted (listing, delisting, exchange gaps); anomalous candles are dropped
  and counted, like the TB-006-F daily reader.
- ``um_funding``: USD-M futures funding rate, monthly files. Used ONLY as
  market information for Spot decisions; futures are never traded (D-001).
- ``um_metrics``: USD-M futures metrics (open interest, long/short ratios),
  daily files, 5-minute rows. Same restriction.
- ``um_1h`` and ``um_mark_1h`` (TB-RES-003, D-039): USD-M perpetual klines
  and mark price klines 1h, monthly files. Historical DATA ONLY for the
  offline funding-carry study; nothing is traded (D-001 unchanged).

The caller injects ``fetch(url, max_bytes) -> bytes``; it must raise
``ArchiveNotFound`` for HTTP 404 so missing upstream files (a symbol without
futures, a period before the dataset existed) are recorded, not fatal.

Every file is checked against its ``.CHECKSUM`` sidecar, parsed by the strict
reader of its kind, and only then moved into the data directory with a
receipt. Re-runs re-verify and never download twice.

The TB-010 judge period is SEALED: any period from 2025-01 on is refused.
Each record carries ``available_ms``: the earliest time it may be used by a
decision (bar close, funding calc time, metrics create time). Availability
is ASSUMED from the timestamp, not observed.
"""
from __future__ import annotations

import calendar
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import io
import json
import os
from pathlib import Path
import re
from typing import Callable

from .binance_spot_archive import _checked_local_sidecar, _extract_single_csv, _read_raw
from .local_spot_csv import _decode
from .public_archive_collector import _forbid_temporary, _sidecar_digest, _stamp, _write_new

ARCHIVE_ROOT = "https://data.binance.vision/data/"
SEALED_FROM = "2025-01"
# Judge period (TB-010 section 6): opened ONLY with ``judge=True``, for the
# Owner-approved single judge run of TB-RES-003 (D-046, card of 2026-12-07).
# Never later than JUDGE_LAST; nothing after it may be planned or read.
JUDGE_LAST = "2026-10"  # Owner, card 2026-12-07: 2026-11 not yet published
JUDGE_KINDS = ("spot_1h", "um_funding", "um_1h", "um_mark_1h")
RECEIPT_SCHEMA = "TB-010-PUBLIC-FILE-RECEIPT/v1"
KINDS = ("spot_1h", "um_funding", "um_metrics", "um_1h", "um_mark_1h")
UM_KLINE_KINDS = ("um_1h", "um_mark_1h")
_SYMBOL = re.compile(r"[A-Z0-9]{2,24}\Z", re.ASCII)
_MONTH = re.compile(r"[0-9]{4}-[0-9]{2}\Z", re.ASCII)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)
_UINT = re.compile(r"(?:0|[1-9][0-9]{0,19})\Z", re.ASCII)
_SIGNED = re.compile(r"-?[0-9]{1,30}(?:\.[0-9]{1,30})?(?:[eE]-?[0-9]{1,3})?\Z", re.ASCII)
_HOUR_MS = 3_600_000
_CLOSE_OVERRUN_MS = 5_000
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MAX_ZIP = 2_200_000
_CHECKSUM_LIMIT = 256
_STAGING = ".staging"

FUNDING_HEADER = ("calc_time", "funding_interval_hours", "last_funding_rate")
# Header of the USD-M kline and mark price kline archives (newer files carry it,
# older ones are headerless). Any other first row that is not a number is refused.
UM_KLINE_HEADER = (
    "open_time", "open", "high", "low", "close", "volume", "close_time",
    "quote_volume", "count", "taker_buy_volume", "taker_buy_quote_volume", "ignore",
)
UM_ANOMALIES = ("TRUNCATED_CANDLE", "NON_POSITIVE_PRICE", "INCONSISTENT_OHLC",
                "OFF_GRID_CANDLE", "DUPLICATE_OR_OUT_OF_ORDER")
METRICS_HEADER = (
    "create_time", "symbol", "sum_open_interest", "sum_open_interest_value",
    "count_toptrader_long_short_ratio", "sum_toptrader_long_short_ratio",
    "count_long_short_ratio", "sum_taker_long_short_vol_ratio",
)
HOURLY_ANOMALIES = (
    "TRUNCATED_CANDLE", "ZERO_VOLUME_CANDLE", "NON_POSITIVE_PRICE",
    "INCONSISTENT_OHLC", "GHOST_ROW_AFTER_TRUNCATION",
    # Same rule as TB-009-E (kline_archive.MAINTENANCE_GHOST): on the grid,
    # after the previous row, inside the month, close time BEFORE open time,
    # zero volume and zero trades (exchange maintenance, e.g. 2020-12-21).
    "ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN",
    # After the 2018-02-08/09 exchange halt, BTCUSDT 1h opened 43 candles at
    # xx:08:14.789 (off the hour grid). Such a candle (milliseconds, inside
    # the month, after the previous row, close after open and at most 1 h
    # later) is dropped and counted like a missing hour.
    "OFF_GRID_CANDLE",
)

Fetch = Callable[[str, int], bytes]


class ArchiveNotFound(ValueError):
    """The public host answered 404: the file does not exist upstream."""


@dataclass(frozen=True, slots=True)
class PublicFile:
    kind: str
    symbol: str
    period: str  # YYYY-MM (spot_1h, um_funding) or YYYY-MM-DD (um_metrics)

    @property
    def zip_name(self) -> str:
        middle = {"spot_1h": "1h", "um_funding": "fundingRate", "um_metrics": "metrics",
                  "um_1h": "1h", "um_mark_1h": "1h"}[self.kind]
        return f"{self.symbol}-{middle}-{self.period}.zip"

    @property
    def zip_url(self) -> str:
        path = {
            "spot_1h": f"spot/monthly/klines/{self.symbol}/1h",
            "um_funding": f"futures/um/monthly/fundingRate/{self.symbol}",
            "um_metrics": f"futures/um/daily/metrics/{self.symbol}",
            "um_1h": f"futures/um/monthly/klines/{self.symbol}/1h",
            "um_mark_1h": f"futures/um/monthly/markPriceKlines/{self.symbol}/1h",
        }[self.kind]
        return f"{ARCHIVE_ROOT}{path}/{self.zip_name}"

    @property
    def checksum_url(self) -> str:
        return self.zip_url + ".CHECKSUM"


@dataclass(frozen=True, slots=True)
class HourBar:
    open_ms: int
    available_ms: int  # close time + 1 ms
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    base_volume: Decimal
    quote_volume: Decimal
    trades: int
    taker_buy_base: Decimal
    taker_buy_quote: Decimal


@dataclass(frozen=True, slots=True)
class PerpBar:
    open_ms: int
    available_ms: int  # close time + 1 ms
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True, slots=True)
class FundingRecord:
    available_ms: int  # calc_time
    interval_hours: int
    rate: Decimal  # signed


@dataclass(frozen=True, slots=True)
class MetricsRecord:
    available_ms: int  # create_time (assumed publication time)
    open_interest: Decimal | None
    open_interest_value: Decimal | None
    top_trader_account_ratio: Decimal | None
    top_trader_position_ratio: Decimal | None
    long_short_account_ratio: Decimal | None
    taker_buy_sell_volume_ratio: Decimal | None


@dataclass(frozen=True, slots=True)
class FileResult:
    planned: PublicFile
    status: str  # DOWNLOADED_VERIFIED | ALREADY_PRESENT_REVERIFIED | MISSING_UPSTREAM
    records: int = 0
    zip_sha256: str = ""
    dropped: tuple[tuple[str, int], ...] = ()


# ---------------------------------------------------------------- planning


def _months(first: str, last: str) -> list[str]:
    if not _MONTH.fullmatch(first) or not _MONTH.fullmatch(last):
        raise ValueError("months must be YYYY-MM")
    y, m = map(int, first.split("-"))
    ly, lm = map(int, last.split("-"))
    if not (1 <= m <= 12 and 1 <= lm <= 12):
        raise ValueError("invalid month number")
    out: list[str] = []
    while (y, m) <= (ly, lm):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _limit(kind: str, judge: bool) -> str:
    """First refused month: 2025-01 normally; the month after JUDGE_LAST in
    judge mode (only for JUDGE_KINDS)."""
    if not judge:
        return SEALED_FROM
    if kind not in JUDGE_KINDS:
        raise ValueError(f"judge mode is only for {JUDGE_KINDS}")
    y, m = map(int, JUDGE_LAST.split("-"))
    return f"{y + (m == 12):04d}-{m % 12 + 1:02d}"


def plan_public_files(
    kind: str, symbol: str, first_month: str, last_month: str, *, judge: bool = False,
) -> tuple[PublicFile, ...]:
    """Monthly files, or every day of the months for ``um_metrics``.

    Refuses the sealed judge period (2025-01 onwards).
    """
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    if not isinstance(symbol, str) or not _SYMBOL.fullmatch(symbol):
        raise ValueError("symbol must be uppercase like BTCUSDT")
    months = _months(first_month, last_month)
    if not months:
        raise ValueError("first month must not be after last month")
    if months[-1] >= _limit(kind, judge):
        raise ValueError("2025+ is SEALED for the TB-010 judge; refusing to plan it"
                         if not judge else f"judge mode ends at {JUDGE_LAST}")
    if kind != "um_metrics":
        return tuple(PublicFile(kind, symbol, m) for m in months)
    days: list[PublicFile] = []
    for m in months:
        y, mo = map(int, m.split("-"))
        for d in range(1, calendar.monthrange(y, mo)[1] + 1):
            days.append(PublicFile(kind, symbol, f"{y:04d}-{mo:02d}-{d:02d}"))
    return tuple(days)


def _period_of(item: PublicFile) -> str:
    return item.period[:7]


# ----------------------------------------------------------------- parsing


def _uint(value: str, label: str) -> int:
    if not _UINT.fullmatch(value):
        raise ValueError(f"{label} must be an unsigned integer")
    return int(value)


def _dec(value: str, label: str, *, signed: bool = False) -> Decimal:
    if not _SIGNED.fullmatch(value) or (value.startswith("-") and not signed):
        raise ValueError(f"{label} invalid decimal: {value!r}")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{label} invalid decimal") from exc
    if not number.is_finite():
        raise ValueError(f"{label} not finite")
    return number


def _opt(value: str, label: str) -> Decimal | None:
    return None if value == "" else _dec(value, label)


def _csv_rows(zip_path: Path, checksum_path: Path) -> list[list[str]]:
    raw = _read_raw(zip_path, _MAX_ZIP)
    _checked_local_sidecar(zip_path, checksum_path, raw)
    member = _extract_single_csv(raw, zip_path.stem + ".csv")
    try:
        return list(csv.reader(io.StringIO(_decode(member), newline=""), strict=True))
    except csv.Error as exc:
        raise ValueError("malformed CSV") from exc


def _check_period(item: PublicFile, zip_path: Path, judge: bool = False) -> None:
    if zip_path.name != item.zip_name:
        raise ValueError(f"expected {item.zip_name}")
    if _period_of(item) >= _limit(item.kind, judge):
        raise ValueError("2025+ is SEALED for the TB-010 judge" if not judge
                         else f"judge mode ends at {JUDGE_LAST}")


def _month_bounds_ms(month: str) -> tuple[int, int]:
    y, m = map(int, month.split("-"))
    start = datetime(y, m, 1, tzinfo=timezone.utc)
    end = start + timedelta(days=calendar.monthrange(y, m)[1])
    return (int((start - _EPOCH).total_seconds() * 1000),
            int((end - _EPOCH).total_seconds() * 1000))


def parse_hourly(item: PublicFile, zip_path: Path, checksum_path: Path,
                 *, judge: bool = False) -> tuple[tuple[HourBar, ...], dict[str, int]]:
    """Spot 1h monthly archive: 12 headerless columns, partial month ok.

    Times are milliseconds up to 2024-12. From 2025-01 (judge mode only) the
    public Spot archives use MICROSECONDS (same change handled by
    ``binance_spot_archive``); they are required there, checked to be whole
    milliseconds at the open and converted, so every downstream rule is
    unchanged."""
    if item.kind != "spot_1h":
        raise ValueError("not a spot_1h file")
    _check_period(item, zip_path, judge)
    lo, hi = _month_bounds_ms(item.period)
    return parse_hourly_rows(_csv_rows(zip_path, checksum_path), lo, hi,
                             micros=item.period >= SEALED_FROM)


def parse_hourly_rows(rows: list[list[str]], lo: int, hi: int, *, micros: bool
                      ) -> tuple[tuple[HourBar, ...], dict[str, int]]:
    """Rows of a Spot 1h archive covering [lo, hi) ms (a month, or a day for
    the forward daily files of TB-016-A); same strict rules as `parse_hourly`."""
    bars: list[HourBar] = []
    dropped = {name: 0 for name in HOURLY_ANOMALIES}
    previous, truncated = -1, False
    if not rows:
        raise ValueError("archive has no candles")
    for values in rows:
        try:
            if len(values) != 12:
                raise ValueError("Spot kline must have exactly 12 headerless columns")
            opening = _uint(values[0], "open time")
            closing = _uint(values[6], "close time")
            if micros:
                if opening < 10**15 or closing < 10**15 or opening % 1000:
                    raise ValueError("2025+ Spot archive must use microsecond timestamps")
                opening, closing = opening // 1000, closing // 1000
            if (closing < opening and opening % _HOUR_MS == 0 and opening > previous
                    and lo <= opening < hi and values[8] == "0"
                    and _dec(values[5], "volume") == 0 and _dec(values[7], "quote volume") == 0):
                dropped["ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN"] += 1
                continue
            if (opening % _HOUR_MS and opening > previous and lo <= opening < hi
                    and opening < closing <= opening + _HOUR_MS + _CLOSE_OVERRUN_MS):
                previous = opening
                dropped["OFF_GRID_CANDLE"] += 1
                continue
            # A complete candle may carry a close stamp up to 5 s past the hour
            # (BTCUSDT 2017-09 +1 ms; VENUSDT 2018-07 +1 s; nine symbols on
            # 2021-12-24 04:00 UTC +0.1 to +2.4 s). Accepted as complete; its
            # availability is close time + 1 ms (TB-011-A), so a decision at the
            # end of the hour may not use it.
            if opening % _HOUR_MS or not opening < closing <= opening + _HOUR_MS + _CLOSE_OVERRUN_MS:
                raise ValueError("timestamps not on the UTC hour grid or not in milliseconds")
            if opening <= previous:
                raise ValueError("timestamps not strictly increasing")
            if not lo <= opening < hi:
                raise ValueError("candle outside the archive period")
            o, h, low, c = (_dec(values[i], "OHLC") for i in (1, 2, 3, 4))
            base, quote = _dec(values[5], "volume"), _dec(values[7], "quote volume")
            trades = _uint(values[8], "trades")
            tb_base, tb_quote = _dec(values[9], "taker buy base"), _dec(values[10], "taker buy quote")
        except ValueError:
            if not truncated:
                raise
            dropped["GHOST_ROW_AFTER_TRUNCATION"] += 1
            continue
        previous = opening
        if closing < opening + _HOUR_MS - 1:
            dropped["TRUNCATED_CANDLE"] += 1
            truncated = True
        elif min(o, h, low, c) <= 0:
            dropped["NON_POSITIVE_PRICE"] += 1
        elif not (low <= min(o, c) and h >= max(o, c)):
            dropped["INCONSISTENT_OHLC"] += 1
        elif quote == 0:
            dropped["ZERO_VOLUME_CANDLE"] += 1
        else:
            bars.append(HourBar(opening, max(opening + _HOUR_MS, closing + 1), o, h, low, c,
                                base, quote, trades, tb_base, tb_quote))
    return tuple(bars), {k: v for k, v in dropped.items() if v}


def parse_funding(item: PublicFile, zip_path: Path, checksum_path: Path,
                  *, judge: bool = False) -> tuple[FundingRecord, ...]:
    """USD-M funding monthly archive; header optional, rate is signed."""
    if item.kind != "um_funding":
        raise ValueError("not a um_funding file")
    _check_period(item, zip_path, judge)
    rows = _csv_rows(zip_path, checksum_path)
    if rows and tuple(rows[0]) == FUNDING_HEADER:
        rows = rows[1:]
    elif rows and not _UINT.fullmatch(rows[0][0] if rows[0] else ""):
        raise ValueError(f"unexpected funding header {rows[0]!r}")
    lo, hi = _month_bounds_ms(item.period)
    out: list[FundingRecord] = []
    previous = -1
    for values in rows:
        if len(values) != 3:
            raise ValueError("funding row must have 3 columns")
        at = _uint(values[0], "calc_time")
        if not lo <= at < hi or at <= previous:
            raise ValueError("funding time outside month or not increasing")
        previous = at
        out.append(FundingRecord(at, _uint(values[1], "funding_interval_hours"),
                                 _dec(values[2], "last_funding_rate", signed=True)))
    if not out:
        raise ValueError("funding archive has no rows")
    return tuple(out)


def parse_um_hourly(item: PublicFile, zip_path: Path, checksum_path: Path,
                    *, judge: bool = False) -> tuple[tuple[PerpBar, ...], dict[str, int]]:
    """USD-M perpetual (``um_1h``) or mark price (``um_mark_1h``) 1h archive.

    Header optional but, when present, must be exactly ``UM_KLINE_HEADER``.
    Volume is NOT checked (mark price klines carry zero volume). Parseable
    rows that break the hour grid, the order or OHLC consistency are dropped
    and counted; structural errors (column count, non-numbers, outside the
    month) stop the read.
    """
    if item.kind not in UM_KLINE_KINDS:
        raise ValueError("not a um_1h / um_mark_1h file")
    _check_period(item, zip_path, judge)
    rows = _csv_rows(zip_path, checksum_path)
    if rows and tuple(rows[0]) == UM_KLINE_HEADER:
        rows = rows[1:]
    elif rows and not _UINT.fullmatch(rows[0][0] if rows[0] else ""):
        raise ValueError(f"unexpected USD-M kline header {rows[0]!r}; update UM_KLINE_HEADER "
                         "only after checking the upstream format")
    if not rows:
        raise ValueError("archive has no candles")
    lo, hi = _month_bounds_ms(item.period)
    dropped = {name: 0 for name in UM_ANOMALIES}
    bars: list[PerpBar] = []
    previous = -1
    for values in rows:
        if len(values) != 12:
            raise ValueError("USD-M kline must have exactly 12 columns")
        opening = _uint(values[0], "open time")
        closing = _uint(values[6], "close time")
        if not lo <= opening < hi:
            raise ValueError("candle outside the archive month")
        if opening <= previous:
            dropped["DUPLICATE_OR_OUT_OF_ORDER"] += 1
            continue
        o, h, low, c = (_dec(values[i], "OHLC", signed=True) for i in (1, 2, 3, 4))
        previous = opening
        if opening % _HOUR_MS or not opening < closing <= opening + _HOUR_MS + _CLOSE_OVERRUN_MS:
            dropped["OFF_GRID_CANDLE"] += 1
        elif closing < opening + _HOUR_MS - 1:
            dropped["TRUNCATED_CANDLE"] += 1
        elif min(o, h, low, c) <= 0:
            dropped["NON_POSITIVE_PRICE"] += 1
        elif not (low <= min(o, c) and h >= max(o, c)):
            dropped["INCONSISTENT_OHLC"] += 1
        else:
            bars.append(PerpBar(opening, max(opening + _HOUR_MS, closing + 1), o, h, low, c))
    return tuple(bars), {k: v for k, v in dropped.items() if v}


def _time_ms(value: str) -> int:
    if _UINT.fullmatch(value):
        return int(value)
    try:
        moment = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"create_time invalid: {value!r}") from exc
    return int((moment - _EPOCH).total_seconds() * 1000)


def parse_metrics(item: PublicFile, zip_path: Path, checksum_path: Path
                  ) -> tuple[MetricsRecord, ...]:
    """USD-M daily metrics archive; header required and checked by name."""
    if item.kind != "um_metrics":
        raise ValueError("not a um_metrics file")
    _check_period(item, zip_path)
    rows = _csv_rows(zip_path, checksum_path)
    if not rows or tuple(rows[0]) != METRICS_HEADER:
        raise ValueError(f"unexpected metrics header {rows[0] if rows else None!r}; "
                         "update METRICS_HEADER only after checking the upstream format")
    day = date.fromisoformat(item.period)
    lo = int((datetime(day.year, day.month, day.day, tzinfo=timezone.utc) - _EPOCH)
             .total_seconds() * 1000)
    hi = lo + 24 * _HOUR_MS
    out: list[MetricsRecord] = []
    previous = -1
    for values in rows[1:]:
        if len(values) != len(METRICS_HEADER):
            raise ValueError("metrics row has wrong column count")
        if values[1] != item.symbol:
            raise ValueError("metrics row for another symbol")
        at = _time_ms(values[0])
        # A file may carry the first row of the next day (00:00:00); keep it.
        if not lo <= at <= hi or at <= previous:
            raise ValueError("metrics time outside day or not increasing")
        previous = at
        out.append(MetricsRecord(at, *(_opt(values[i], METRICS_HEADER[i]) for i in range(2, 8))))
    return tuple(out)


def parse_file(item: PublicFile, zip_path: Path, checksum_path: Path, *, judge: bool = False
               ) -> tuple[int, dict[str, int]]:
    """(records, dropped anomalies) using the strict reader of the file's kind."""
    if item.kind == "spot_1h":
        bars, dropped = parse_hourly(item, zip_path, checksum_path, judge=judge)
        return len(bars), dropped
    if item.kind == "um_funding":
        return len(parse_funding(item, zip_path, checksum_path, judge=judge)), {}
    if item.kind in UM_KLINE_KINDS:
        bars, dropped = parse_um_hourly(item, zip_path, checksum_path, judge=judge)
        return len(bars), dropped
    return len(parse_metrics(item, zip_path, checksum_path)), {}


# -------------------------------------------------------------- collection


def _fetch(fetch: Fetch, url: str, limit: int) -> bytes:
    if not url.startswith(ARCHIVE_ROOT):
        raise AssertionError("collector may only request the public archive host")
    data = fetch(url, limit)
    if not isinstance(data, bytes) or not data or len(data) > limit:
        raise ValueError(f"empty or oversized response for {url}")
    return data


def collect_public_files(
    planned: tuple[PublicFile, ...],
    data_dir: Path,
    fetch: Fetch,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    progress: Callable[[FileResult], None] | None = None,
    judge: bool = False,
) -> tuple[FileResult, ...]:
    """Download or re-verify each file into data_dir/KIND/SYMBOL/.

    A 404 (``ArchiveNotFound``) is recorded as MISSING_UPSTREAM and the run
    continues; any other failure stops the run, leaving verified files in
    place so a rerun resumes.
    """
    if not isinstance(planned, tuple) or not all(isinstance(x, PublicFile) for x in planned):
        raise ValueError("planned must be a tuple of PublicFile")
    root = _forbid_temporary(data_dir)
    results: list[FileResult] = []
    for item in planned:
        if _period_of(item) >= _limit(item.kind, judge):
            raise ValueError("2025+ is SEALED for the TB-010 judge" if not judge
                             else f"judge mode ends at {JUDGE_LAST}")
        folder = root / item.kind / item.symbol
        folder.mkdir(parents=True, exist_ok=True)
        zip_path = folder / item.zip_name
        sum_path = folder / (item.zip_name + ".CHECKSUM")
        receipt_path = folder / (item.zip_name + ".receipt.json")
        if zip_path.exists() or sum_path.exists() or receipt_path.exists():
            if not receipt_path.is_file():
                raise ValueError(f"{item.zip_name} exists without receipt; move it out")
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            digest = hashlib.sha256(_read_raw(zip_path, _MAX_ZIP)).hexdigest()
            if (receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("zip_sha256") != digest
                    or receipt.get("zip_url") != item.zip_url):
                raise ValueError(f"{item.zip_name} does not match its receipt")
            records, dropped = parse_file(item, zip_path, sum_path, judge=judge)
            result = FileResult(item, "ALREADY_PRESENT_REVERIFIED", records, digest,
                                tuple(sorted(dropped.items())))
        else:
            try:
                sidecar = _fetch(fetch, item.checksum_url, _CHECKSUM_LIMIT)
            except ArchiveNotFound:
                result = FileResult(item, "MISSING_UPSTREAM")
                results.append(result)
                if progress is not None:
                    progress(result)
                continue
            expected = _sidecar_digest(sidecar, item.zip_name)
            raw = _fetch(fetch, item.zip_url, _MAX_ZIP)
            digest = hashlib.sha256(raw).hexdigest()
            if not hmac.compare_digest(expected, digest):
                raise ValueError(f"SHA-256 mismatch for downloaded {item.zip_name}")
            staging = folder / _STAGING
            staging.mkdir(exist_ok=True)
            stage_zip = staging / item.zip_name
            stage_sum = staging / (item.zip_name + ".CHECKSUM")
            stage_receipt = staging / receipt_path.name
            for leftover in (stage_zip, stage_sum, stage_receipt):
                leftover.unlink(missing_ok=True)
            try:
                _write_new(stage_zip, raw)
                _write_new(stage_sum, sidecar)
                records, dropped = parse_file(item, stage_zip, stage_sum, judge=judge)
                receipt = {
                    "schema": RECEIPT_SCHEMA,
                    "kind": item.kind,
                    "zip_url": item.zip_url,
                    "checksum_url": item.checksum_url,
                    "zip_sha256": digest,
                    "zip_bytes": len(raw),
                    "downloaded_at_utc": _stamp(clock()),
                    "records": records,
                    "dropped": dropped,
                    "transport": "HTTPS_GET_PUBLIC_NO_CREDENTIALS",
                    "origin_authenticity": "UNSIGNED_SAME_HOST_SIDECAR",
                    "availability_model": "ASSUMED_AT_TIMESTAMP_NOT_OBSERVED",
                    "period_class": "JUDGE_OPENED_BY_OWNER" if judge else "RESEARCH",
                    "usage": ("SPOT_DECISIONS" if item.kind == "spot_1h"
                              else "HISTORICAL_DATA_ONLY_OFFLINE_CARRY_STUDY"
                              if item.kind in UM_KLINE_KINDS
                              else "INFORMATION_ONLY_NO_FUTURES_TRADING"),
                }
                _write_new(stage_receipt, (json.dumps(receipt, sort_keys=True, indent=2)
                                           + "\n").encode("utf-8"))
                os.replace(stage_zip, zip_path)
                os.replace(stage_sum, sum_path)
                os.replace(stage_receipt, receipt_path)  # receipt last
            finally:
                for leftover in (stage_zip, stage_sum, stage_receipt):
                    leftover.unlink(missing_ok=True)
                try:
                    staging.rmdir()
                except OSError:
                    pass
            result = FileResult(item, "DOWNLOADED_VERIFIED", records, digest,
                                tuple(sorted(dropped.items())))
        results.append(result)
        if progress is not None:
            progress(result)
    return tuple(results)


# ------------------------------------------------- hourly universe selection


def select_liquid_symbol_months(
    monthly_quote_volume: dict[str, dict[str, Decimal]], top_n: int,
) -> dict[str, tuple[str, ...]]:
    """Symbol-months to COLLECT at 1h: top-N by quote volume in month M-1 or M.

    Collection must cover every symbol a causal study could pick from its
    trailing volume, so the union of the previous and the current month is
    taken. Which symbols a study actually trades is decided later, causally,
    by the study itself. Sealed months are refused.
    """
    if not isinstance(top_n, int) or top_n < 1:
        raise ValueError("top_n must be a positive integer")
    months = sorted({m for per in monthly_quote_volume.values() for m in per})
    if months and months[-1] >= SEALED_FROM:
        raise ValueError("2025+ is SEALED for the TB-010 judge")
    top: dict[str, set[str]] = {}
    for month in months:
        ranked = sorted(((v.get(month, Decimal(0)), s) for s, v in monthly_quote_volume.items()
                         if v.get(month, Decimal(0)) > 0), key=lambda x: (-x[0], x[1]))
        top[month] = {s for _, s in ranked[:top_n]}
    chosen: dict[str, set[str]] = {}
    for i, month in enumerate(months):
        picked = top[month] | (top[months[i - 1]] if i else set())
        for symbol in picked:
            if monthly_quote_volume[symbol].get(month, Decimal(0)) > 0:
                chosen.setdefault(symbol, set()).add(month)
    return {s: tuple(sorted(ms)) for s, ms in sorted(chosen.items())}
