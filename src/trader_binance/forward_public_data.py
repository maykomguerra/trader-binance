"""TB-016-A: public Spot 1h candles for FORWARD paper trading (no network I/O here).

The forward window starts after the last judge month (D-050, D-052):
candles that open on or after 2026-11-01 00:00 UTC. Only BTCUSDT and
ETHUSDT, only anonymous files of data.binance.vision:

- complete months: ``spot/monthly/klines/SYMBOL/1h/SYMBOL-1h-YYYY-MM.zip``;
- the month still running (or a month whose monthly file is not published
  yet): ``spot/daily/klines/SYMBOL/1h/SYMBOL-1h-YYYY-MM-DD.zip``.

Warmup (D-052, Owner card 2026-12-10): the monthly files of 2026-09 and
2026-10 may be collected ONLY with ``seen_warmup=True``. They were already
opened in the TB-RES-003 judge (D-046) and feed only the daily indicators
(SMA 50, ATR 20) before the first forward tick; they are never evaluated.
Nothing before 2026-09 is ever planned or read here.

Files go to ``data_dir/spot_1h_forward/SYMBOL/`` (never the research
folder), are checked against their ``.CHECKSUM`` sidecar, parsed with the
TB-010-A strict 1h rules and moved in with a receipt (receipt last). Re-runs
re-verify and never download twice. The caller injects
``fetch(url, max_bytes)``; it must raise ``ArchiveNotFound`` on HTTP 404 (a
file not published yet), which is recorded, not fatal.
"""
from __future__ import annotations

import calendar
import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable

from .binance_spot_archive import _read_raw
from .market import Candle, SpotSymbol
from .public_archive_collector import _forbid_temporary, _sidecar_digest, _stamp, _write_new
from .tb010_public_data import (
    ARCHIVE_ROOT, ArchiveNotFound, HourBar, _csv_rows, _fetch, parse_hourly_rows,
)

FORWARD_FROM = date(2026, 11, 1)        # first forward day (after the judge, D-050)
SEEN_WARMUP_FROM = date(2026, 9, 1)     # D-052: warmup only, already opened (D-046)
SEEN_WARMUP_MONTHS = ("2026-09", "2026-10")
SYMBOLS = ("BTCUSDT", "ETHUSDT")
FOLDER = "spot_1h_forward"
RECEIPT_SCHEMA = "TB-016-FORWARD-FILE-RECEIPT/v1"
DATASET_SCHEMA = "TB-016-FORWARD-CANDLES/v1"
_MAX_ZIP = 2_200_000
_CHECKSUM_LIMIT = 256
_STAGING = ".staging"
_HOUR = timedelta(hours=1)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MONTH = re.compile(r"[0-9]{4}-[0-9]{2}\Z", re.ASCII)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)

Fetch = Callable[[str, int], bytes]


def _ms(t: datetime) -> int:
    return int((t - _EPOCH).total_seconds() * 1000)


@dataclass(frozen=True, slots=True)
class ForwardFile:
    symbol: str
    period: str  # YYYY-MM (monthly) or YYYY-MM-DD (daily)

    def __post_init__(self) -> None:
        if self.symbol not in SYMBOLS:
            raise ValueError(f"forward symbols are {SYMBOLS}")
        if _MONTH.fullmatch(self.period):
            first = date.fromisoformat(self.period + "-01")
        elif _DAY.fullmatch(self.period):
            first = date.fromisoformat(self.period)
        else:
            raise ValueError("period must be YYYY-MM or YYYY-MM-DD")
        allowed = (first >= FORWARD_FROM
                   or (self.monthly and self.period in SEEN_WARMUP_MONTHS))
        if not allowed:
            raise ValueError("before 2026-11-01 only the monthly warmup files "
                             f"{SEEN_WARMUP_MONTHS} are allowed (D-052)")

    @property
    def monthly(self) -> bool:
        return len(self.period) == 7

    @property
    def seen_warmup(self) -> bool:
        return self.period in SEEN_WARMUP_MONTHS

    @property
    def zip_name(self) -> str:
        return f"{self.symbol}-1h-{self.period}.zip"

    @property
    def zip_url(self) -> str:
        freq = "monthly" if self.monthly else "daily"
        return f"{ARCHIVE_ROOT}spot/{freq}/klines/{self.symbol}/1h/{self.zip_name}"

    @property
    def checksum_url(self) -> str:
        return self.zip_url + ".CHECKSUM"

    def bounds(self) -> tuple[datetime, datetime]:
        if self.monthly:
            y, m = map(int, self.period.split("-"))
            start = datetime(y, m, 1, tzinfo=timezone.utc)
            return start, start + timedelta(days=calendar.monthrange(y, m)[1])
        start = datetime.combine(date.fromisoformat(self.period), datetime.min.time(),
                                 tzinfo=timezone.utc)
        return start, start + timedelta(days=1)


@dataclass(frozen=True, slots=True)
class ForwardResult:
    item: ForwardFile
    status: str  # DOWNLOADED_VERIFIED | ALREADY_PRESENT_REVERIFIED | MISSING_UPSTREAM
    candles: int = 0
    zip_sha256: str = ""
    dropped: tuple[tuple[str, int], ...] = ()


def _month_days(month: str) -> list[str]:
    y, m = map(int, month.split("-"))
    return [f"{month}-{d:02d}" for d in range(1, calendar.monthrange(y, m)[1] + 1)]


def plan_forward_months(through: date, *, seen_warmup: bool = False) -> tuple[str, ...]:
    """Months to collect up to the month of `through` (inclusive)."""
    if not isinstance(through, date) or through < FORWARD_FROM:
        raise ValueError("through must be a date on or after 2026-11-01")
    months = list(SEEN_WARMUP_MONTHS) if seen_warmup else []
    y, m = FORWARD_FROM.year, FORWARD_FROM.month
    while (y, m) <= (through.year, through.month):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return tuple(months)


def parse_forward(item: ForwardFile, zip_path: Path, checksum_path: Path
                  ) -> tuple[tuple[HourBar, ...], dict[str, int]]:
    if zip_path.name != item.zip_name:
        raise ValueError(f"expected {item.zip_name}")
    lo, hi = item.bounds()
    # every file from 2025 on uses microsecond timestamps
    return parse_hourly_rows(_csv_rows(zip_path, checksum_path), _ms(lo), _ms(hi), micros=True)


def _collect_one(item: ForwardFile, folder: Path, fetch: Fetch,
                 clock: Callable[[], datetime]) -> ForwardResult:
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
        bars, dropped = parse_forward(item, zip_path, sum_path)
        return ForwardResult(item, "ALREADY_PRESENT_REVERIFIED", len(bars), digest,
                             tuple(sorted(dropped.items())))
    try:
        sidecar = _fetch(fetch, item.checksum_url, _CHECKSUM_LIMIT)
    except ArchiveNotFound:
        return ForwardResult(item, "MISSING_UPSTREAM")
    expected = _sidecar_digest(sidecar, item.zip_name)
    raw = _fetch(fetch, item.zip_url, _MAX_ZIP)
    digest = hashlib.sha256(raw).hexdigest()
    if not hmac.compare_digest(expected, digest):
        raise ValueError(f"SHA-256 mismatch for downloaded {item.zip_name}")
    staging = folder / _STAGING
    staging.mkdir(exist_ok=True)
    stage_zip, stage_sum = staging / item.zip_name, staging / sum_path.name
    stage_receipt = staging / receipt_path.name
    for leftover in (stage_zip, stage_sum, stage_receipt):
        leftover.unlink(missing_ok=True)
    try:
        _write_new(stage_zip, raw)
        _write_new(stage_sum, sidecar)
        bars, dropped = parse_forward(item, stage_zip, stage_sum)
        receipt = {
            "schema": RECEIPT_SCHEMA, "zip_url": item.zip_url,
            "checksum_url": item.checksum_url, "zip_sha256": digest, "zip_bytes": len(raw),
            "downloaded_at_utc": _stamp(clock()), "candles": len(bars), "dropped": dropped,
            "transport": "HTTPS_GET_PUBLIC_NO_CREDENTIALS",
            "origin_authenticity": "UNSIGNED_SAME_HOST_SIDECAR",
            "availability_model": "ASSUMED_AT_TIMESTAMP_NOT_OBSERVED",
            "period_class": ("SEEN_WARMUP_ONLY_D-052" if item.seen_warmup
                             else "FORWARD_PAPER_TB-016"),
            "usage": "SPOT_PAPER_DECISIONS_SIMULATED",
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
    return ForwardResult(item, "DOWNLOADED_VERIFIED", len(bars), digest,
                         tuple(sorted(dropped.items())))


def collect_forward(data_dir: Path, through: date, fetch: Fetch, *,
                    symbols: Iterable[str] = SYMBOLS, seen_warmup: bool = False,
                    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                    progress: Callable[[ForwardResult], None] | None = None,
                    ) -> tuple[ForwardResult, ...]:
    """Collect every month up to the month of `through`: the monthly file when
    the month is over and published, otherwise its daily files up to
    `through`. A day after `through` is never requested."""
    today = clock().astimezone(timezone.utc).date()
    if through >= today:
        raise ValueError("through must be a day already closed (before today UTC)")
    root = _forbid_temporary(Path(data_dir))
    results: list[ForwardResult] = []

    def record(result: ForwardResult) -> ForwardResult:
        results.append(result)
        if progress is not None:
            progress(result)
        return result

    for symbol in symbols:
        folder = root / FOLDER / symbol
        folder.mkdir(parents=True, exist_ok=True)
        for month in plan_forward_months(through, seen_warmup=seen_warmup):
            month_over = date.fromisoformat(_month_days(month)[-1]) <= through
            if month_over:
                got = record(_collect_one(ForwardFile(symbol, month), folder, fetch, clock))
                if got.status != "MISSING_UPSTREAM" or got.item.seen_warmup:
                    continue
            for day in _month_days(month):
                if date.fromisoformat(day) > through:
                    break
                record(_collect_one(ForwardFile(symbol, day), folder, fetch, clock))
    return tuple(results)


# --------------------------------------------------------------- loading


def _verified(folder: Path, item: ForwardFile) -> bool:
    zip_path = folder / item.zip_name
    receipt_path = folder / (item.zip_name + ".receipt.json")
    if not receipt_path.is_file():
        if zip_path.exists():
            raise ValueError(f"{item.zip_name} exists without receipt")
        return False
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(_read_raw(zip_path, _MAX_ZIP)).hexdigest()
    if receipt.get("schema") != RECEIPT_SCHEMA or receipt.get("zip_sha256") != digest:
        raise ValueError(f"{item.zip_name} does not match its receipt")
    return True


def candle_line(c: Candle) -> str:
    return "|".join((c.pair.symbol, str(_ms(c.open_time)), str(c.open), str(c.high),
                     str(c.low), str(c.close), str(c.base_volume), str(c.quote_volume)))


def candles_digest(candles: dict[str, tuple[Candle, ...]], through: datetime) -> str:
    """SHA-256 of the candle CONTENT closing at or before `through` (a monthly
    file replacing its daily files gives the same digest)."""
    h = hashlib.sha256(DATASET_SCHEMA.encode())
    for symbol in sorted(candles):
        for c in candles[symbol]:
            if c.close_time <= through:
                h.update((candle_line(c) + "\n").encode())
    return h.hexdigest()


def load_forward_candles(data_dir: Path, symbols: Iterable[tuple[str, str, str]], *,
                         seen_warmup: bool, through: date
                         ) -> tuple[dict[str, tuple[Candle, ...]], date | None]:
    """Read the verified forward files (monthly preferred, else daily) up to
    `through`. Returns the candles and the last UTC day for which EVERY symbol
    has its files (None if none); later candles are not returned. A missing
    file in the middle stops the series there (no silent gap)."""
    out: dict[str, tuple[Candle, ...]] = {}
    last_days: list[date | None] = []
    for symbol, base, quote in symbols:
        folder = Path(data_dir) / FOLDER / symbol
        pair = SpotSymbol("BINANCE", symbol, base, quote)
        series: list[Candle] = []
        last: date | None = None
        stop = False
        for month in plan_forward_months(through, seen_warmup=seen_warmup):
            if stop:
                break
            monthly = ForwardFile(symbol, month)
            if _verified(folder, monthly):
                items = [monthly]
            else:
                if monthly.seen_warmup:
                    raise ValueError(f"missing warmup file {monthly.zip_name} (D-052)")
                items = [ForwardFile(symbol, d) for d in _month_days(month)
                         if date.fromisoformat(d) <= through]
            for item in items:
                if item is not monthly and not _verified(folder, item):
                    stop = True
                    break
                bars, _dropped = parse_forward(item, folder / item.zip_name,
                                               folder / (item.zip_name + ".CHECKSUM"))
                for b in bars:
                    opened = datetime.fromtimestamp(b.open_ms / 1000, tz=timezone.utc)
                    series.append(Candle(pair, _HOUR, opened, opened + _HOUR, b.open, b.high,
                                         b.low, b.close, b.base_volume, b.quote_volume,
                                         "data.binance.vision/spot_1h_forward",
                                         f"{symbol}:1h:{b.open_ms}", True))
                _lo, hi = item.bounds()
                last = min((hi - timedelta(days=1)).date(), through)
        out[symbol] = tuple(series)
        last_days.append(last if series else None)
    last_common = None if any(d is None for d in last_days) else min(last_days)  # type: ignore[type-var]
    if last_common is not None:
        cut = datetime.combine(last_common + timedelta(days=1), datetime.min.time(),
                               tzinfo=timezone.utc)
        out = {s: tuple(c for c in v if c.close_time <= cut) for s, v in out.items()}
    return out, last_common
