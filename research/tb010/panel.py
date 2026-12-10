"""TB-010-B: hourly panel from the collected public files (offline, numpy).

Reads ``data_dir/spot_1h/SYMBOL/*.zip`` and ``data_dir/um_funding/SYMBOL/*.zip``
with the strict TB-010-A readers (checksum + format), places every symbol on
one global UTC hour grid and returns float arrays with NaN where an hour is
missing. Nothing from 2025 on can be read (the readers refuse it).

Per-symbol arrays are cached as ``.npz`` next to the data, keyed by the
SHA-256 of the source ZIPs, so a second run does not re-parse Decimals.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

import numpy as np

from trader_binance.tb010_public_data import PublicFile, parse_funding, parse_hourly

HOUR_MS = 3_600_000
FIELDS = ("open", "high", "low", "close", "quote_volume", "taker_buy_quote", "trades")


@dataclass(frozen=True)
class Panel:
    """Global hour grid × symbols. ``grid_ms[t]`` is the OPEN time of hour t;
    a decision taken at hour t uses data up to ``grid_ms[t] + 1 h``."""

    symbols: tuple[str, ...]
    grid_ms: np.ndarray                 # int64, shape (T,)
    data: dict[str, np.ndarray]         # field -> float64 (T, S), NaN = missing
    funding_ms: tuple[np.ndarray, ...]  # per symbol, int64 available times
    funding_rate: tuple[np.ndarray, ...]
    dataset_sha256: str
    # bool (T, S): the hour's close stamp is after the hour (available_ms >
    # open + 1 h), so a decision at the end of that hour cannot use it.
    late: np.ndarray | None = None

    def col(self, symbol: str) -> int:
        return self.symbols.index(symbol)


def _zip_items(folder: Path, kind: str, symbol: str) -> list[tuple[PublicFile, Path, Path]]:
    out = []
    for zip_path in sorted(folder.glob(f"{symbol}-*.zip")):
        period = zip_path.stem.split("-", 2)[2] if kind == "um_funding" else zip_path.stem[len(symbol) + 4:]
        item = PublicFile(kind, symbol, period)
        if item.zip_name != zip_path.name:
            raise ValueError(f"unexpected file name {zip_path.name}")
        out.append((item, zip_path, zip_path.with_name(zip_path.name + ".CHECKSUM")))
    return out


def _digest(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.name.encode())
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()


def _load_symbol_hours(data_dir: Path, symbol: str, judge: bool = False
                       ) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    folder = data_dir / "spot_1h" / symbol
    items = _zip_items(folder, "spot_1h", symbol)
    digest = _digest([z for _, z, _ in items])
    cache = folder / f".tb011a-{digest[:16]}.npz"
    if cache.is_file():
        stored = np.load(cache)
        return stored["open_ms"], stored["values"], stored["late"], digest
    open_ms: list[int] = []
    late: list[bool] = []
    rows: list[tuple[float, ...]] = []
    for item, z, s in items:
        bars, _ = parse_hourly(item, z, s, judge=judge)
        for b in bars:
            open_ms.append(b.open_ms)
            late.append(b.available_ms > b.open_ms + HOUR_MS)
            rows.append((float(b.open), float(b.high), float(b.low), float(b.close),
                         float(b.quote_volume), float(b.taker_buy_quote), float(b.trades)))
    ms = np.asarray(open_ms, dtype=np.int64)
    values = np.asarray(rows, dtype=np.float64).reshape(-1, len(FIELDS))
    if ms.size and np.any(np.diff(ms) <= 0):
        raise ValueError(f"{symbol}: hours overlap or out of order across files")
    flags = np.asarray(late, dtype=bool)
    np.savez(cache, open_ms=ms, values=values, late=flags)
    return ms, values, flags, digest


def _load_funding(data_dir: Path, symbol: str, judge: bool = False
                  ) -> tuple[np.ndarray, np.ndarray, str]:
    folder = data_dir / "um_funding" / symbol
    if not folder.is_dir():
        return np.zeros(0, np.int64), np.zeros(0), ""
    items = _zip_items(folder, "um_funding", symbol)
    at: list[int] = []
    rate: list[float] = []
    for item, z, s in items:
        for r in parse_funding(item, z, s, judge=judge):
            at.append(r.available_ms)
            rate.append(float(r.rate))
    order = np.argsort(np.asarray(at, dtype=np.int64), kind="stable")
    return (np.asarray(at, dtype=np.int64)[order], np.asarray(rate)[order],
            _digest([z for _, z, _ in items]))


def load_panel(data_dir: Path, symbols: list[str] | None = None,
               start_ms: int | None = None, *, judge: bool = False) -> Panel:
    """``judge=True`` only for an Owner-approved judge run (2025-01..2026-11)."""
    hourly_root = data_dir / "spot_1h"
    names = sorted(p.name for p in hourly_root.iterdir() if p.is_dir()) if symbols is None else sorted(symbols)
    loaded = {}
    digests = []
    for s in names:
        ms, values, late, d = _load_symbol_hours(data_dir, s, judge)
        if ms.size:
            loaded[s] = (ms, values, late)
            digests.append(f"spot_1h {s} {d}")
    if not loaded:
        raise ValueError("no hourly data found")
    first = min(int(v[0][0]) for v in loaded.values())
    last = max(int(v[0][-1]) for v in loaded.values())
    if start_ms is not None:
        first = max(first, start_ms - start_ms % HOUR_MS)
    grid = np.arange(first, last + HOUR_MS, HOUR_MS, dtype=np.int64)
    syms = tuple(sorted(loaded))
    data = {f: np.full((grid.size, len(syms)), np.nan) for f in FIELDS}
    late_grid = np.zeros((grid.size, len(syms)), dtype=bool)
    f_ms, f_rate = [], []
    for j, s in enumerate(syms):
        ms, values, late = loaded[s]
        keep = ms >= first
        idx = (ms[keep] - first) // HOUR_MS
        for k, f in enumerate(FIELDS):
            data[f][idx, j] = values[keep, k]
        late_grid[idx, j] = late[keep]
        fm, fr, fd = _load_funding(data_dir, s, judge)
        f_ms.append(fm)
        f_rate.append(fr)
        if fd:
            digests.append(f"um_funding {s} {fd}")
    dataset = hashlib.sha256("\n".join(sorted(digests)).encode()).hexdigest()
    return Panel(syms, grid, data, tuple(f_ms), tuple(f_rate), dataset, late_grid)
