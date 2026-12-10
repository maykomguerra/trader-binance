"""TB-018-S1: public stablecoin supply series (D-054), pure functions.

Two independent public sources, both anonymous GET without keys:

* PRIMARY  - Coin Metrics Community API v4, metric ``SplyCur`` 1d for
  ``usdt``, ``usdc``, ``usdt_eth``, ``usdt_trx`` (CC BY-NC 4.0).
* SECONDARY - DefiLlama stablecoins API, ``stablecoincharts/all`` for
  USDT (id 1) and USDC (id 2), ``totalCirculating.peggedUSD`` (all chains).

Network access is NOT done here: ``collect_*`` receive an injected ``fetch``
callable (url -> bytes). Raw responses are never stored; only their SHA-256
goes to the manifest. Rows after ``WINDOW_END`` are dropped before writing.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlencode, urlsplit

CM_HOST = "community-api.coinmetrics.io"
LLAMA_HOST = "stablecoins.llama.fi"
ALLOWED_HOSTS = (CM_HOST, LLAMA_HOST)
CM_ASSETS = ("usdt", "usdc", "usdt_eth", "usdt_trx")
LLAMA_IDS = {"usdt": 1, "usdc": 2}
WINDOW_START = date(2019, 1, 1)
WINDOW_END = date(2024, 12, 31)

Fetch = Callable[[str], bytes]


def check_url(url: str) -> None:
    """Only https to the two public hosts; no credentials in the URL."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
        raise ValueError(f"refusing URL outside the TB-018 public hosts: {url}")
    if parts.username or parts.password or parts.port:
        raise ValueError("refusing URL with credentials or port")
    if "api_key" in parts.query.lower():
        raise ValueError("refusing URL with an API key")


def check_window(first: date, last: date) -> None:
    if first < WINDOW_START or last > WINDOW_END or first > last:
        raise ValueError(
            f"TB-018-S1 window is {WINDOW_START}..{WINDOW_END}; got {first}..{last} (D-054)"
        )


def cm_first_url(first: date, last: date, assets: Iterable[str] = CM_ASSETS) -> str:
    check_window(first, last)
    query = urlencode({
        "assets": ",".join(assets), "metrics": "SplyCur", "frequency": "1d",
        "start_time": first.isoformat(), "end_time": last.isoformat(),
        "page_size": "10000", "paging_from": "start",
    })
    return f"https://{CM_HOST}/v4/timeseries/asset-metrics?{query}"


def llama_url(asset: str) -> str:
    return f"https://{LLAMA_HOST}/stablecoincharts/all?stablecoin={LLAMA_IDS[asset]}"


@dataclass(frozen=True)
class RawFetch:
    url: str
    sha256: str
    bytes: int


def _day(value: date) -> bool:
    return WINDOW_START <= value <= WINDOW_END


def parse_cm_page(payload: bytes) -> tuple[list[tuple[str, date, float]], str | None]:
    """Rows (asset, day, SplyCur) and the next page URL (or None)."""
    doc = json.loads(payload)
    if "data" not in doc:
        raise ValueError(f"Coin Metrics response without data: {str(doc)[:200]}")
    rows = []
    for item in doc["data"]:
        value = item.get("SplyCur")
        if value in (None, ""):
            continue
        day = date.fromisoformat(item["time"][:10])
        rows.append((item["asset"], day, float(value)))
    return rows, doc.get("next_page_url")


def collect_cm(fetch: Fetch, first: date, last: date, max_pages: int = 50
               ) -> tuple[dict[str, dict[date, float]], list[RawFetch]]:
    url: str | None = cm_first_url(first, last)
    series: dict[str, dict[date, float]] = {a: {} for a in CM_ASSETS}
    raws: list[RawFetch] = []
    for _ in range(max_pages):
        if url is None:
            break
        check_url(url)
        payload = fetch(url)
        raws.append(RawFetch(url, hashlib.sha256(payload).hexdigest(), len(payload)))
        rows, url = parse_cm_page(payload)
        for asset, day, value in rows:
            if asset in series and _day(day) and first <= day <= last:
                if day in series[asset] and series[asset][day] != value:
                    raise ValueError(f"conflicting duplicate {asset} {day}")
                series[asset][day] = value
    else:
        if url is not None:
            raise ValueError("Coin Metrics pagination did not end within max_pages")
    return series, raws


def parse_llama_chart(payload: bytes) -> dict[date, float]:
    doc = json.loads(payload)
    if not isinstance(doc, list):
        raise ValueError(f"DefiLlama chart is not a list: {str(doc)[:200]}")
    out: dict[date, float] = {}
    for item in doc:
        day = datetime.fromtimestamp(int(item["date"]), tz=timezone.utc).date()
        total = item.get("totalCirculating") or {}
        if "peggedUSD" not in total:
            raise ValueError(f"DefiLlama row without totalCirculating.peggedUSD: {item}")
        if _day(day):
            out[day] = float(total["peggedUSD"])
    return out


def collect_llama(fetch: Fetch, first: date, last: date
                  ) -> tuple[dict[str, dict[date, float]], list[RawFetch]]:
    check_window(first, last)
    series: dict[str, dict[date, float]] = {}
    raws: list[RawFetch] = []
    for asset in LLAMA_IDS:
        url = llama_url(asset)
        check_url(url)
        payload = fetch(url)
        raws.append(RawFetch(url, hashlib.sha256(payload).hexdigest(), len(payload)))
        series[asset] = {d: v for d, v in parse_llama_chart(payload).items() if first <= d <= last}
    return series, raws


def write_series_csv(path: Path, series: dict[str, dict[date, float]]) -> str:
    """Long CSV (day, asset, supply), sorted; returns its SHA-256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["day", "asset", "supply"])
        for asset in sorted(series):
            for day in sorted(series[asset]):
                writer.writerow([day.isoformat(), asset, repr(series[asset][day])])
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_series_csv(path: Path) -> dict[str, dict[date, float]]:
    out: dict[str, dict[date, float]] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            day = date.fromisoformat(row["day"])
            if not _day(day):
                raise ValueError(f"row outside the TB-018-S1 window: {row}")
            out.setdefault(row["asset"], {})[day] = float(row["supply"])
    return out


def manifest(source: str, raws: list[RawFetch], csv_name: str, csv_sha: str,
             first: date, last: date, collected_at: datetime) -> dict:
    return {
        "study": "TB-018-S1", "decision": "D-054", "source": source,
        "window": [first.isoformat(), last.isoformat()],
        "collected_at_utc": collected_at.astimezone(timezone.utc).isoformat(),
        "raw_responses": [{"url": r.url, "sha256": r.sha256, "bytes": r.bytes} for r in raws],
        "csv": {"name": csv_name, "sha256": csv_sha},
        "notes": ["raw responses not stored; data stays outside Git (CC BY-NC 4.0 for Coin Metrics)"],
    }


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]
