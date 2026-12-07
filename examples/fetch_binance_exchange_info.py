"""TB-008-A: read PUBLIC Binance Spot exchangeInfo and write verified filters (D-044).

Network access, read-only: anonymous HTTPS GET to https://data-api.binance.vision
(market-data-only host), paths /api/v3/time and /api/v3/exchangeInfo only.
No API key, request signing, account, SDK, streaming, private endpoint or order.
Requires --allow-public-market-data.

Example (PowerShell, from repository root):
  $env:PYTHONPATH = "src"
  python examples/fetch_binance_exchange_info.py --allow-public-market-data `
    --symbols BTCUSDT ETHUSDT --out C:\\TraderBinanceData\\exchange-info\\2026-12-07

Writes, into a NEW folder (never overwrites): exchange_info.raw.json (bytes as
received), verified_filters.json (TB-VERIFIED-SPOT-FILTERS/v1) and
diff_report.json (declared x exchange). Exit code 2 if the declared file is
looser than the exchange on any field or a symbol is missing.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trader_binance.exchange_info import (  # noqa: E402
    PUBLIC_HOST, build_verified_document, compare_with_declared, parse_exchange_info,
)
from trader_binance.paper_broker import load_declared_filters  # noqa: E402

ALLOWED_PATHS = ("/api/v3/time", "/api/v3/exchangeInfo")
MAX_BYTES = 2_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow to another host
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def check_url(url: str) -> None:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc != PUBLIC_HOST or parts.path not in ALLOWED_PATHS:
        raise ValueError(f"refusing URL outside the public read-only allowlist: {url}")


def https_get(url: str, max_bytes: int = MAX_BYTES) -> bytes:
    """Anonymous GET; no cookies, auth headers or redirects."""
    check_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": "trader-binance-tb008a/0.1"})
    try:
        with _OPENER.open(request, timeout=30) as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status} for {url}")
            body = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"network error for {url}: {exc.reason}") from exc
    if len(body) > max_bytes:
        raise ValueError(f"response larger than {max_bytes} bytes for {url}")
    return body


def exchange_info_url(symbols: list[str]) -> str:
    query = urllib.parse.urlencode({"symbols": json.dumps(symbols, separators=(",", ":"))})
    return f"https://{PUBLIC_HOST}/api/v3/exchangeInfo?{query}"


def run(symbols: list[str], out: Path, declared_path: Path, fetch=https_get,
        now=lambda: datetime.now(timezone.utc)) -> int:
    if out.exists():
        raise ValueError(f"output folder already exists, refusing to overwrite: {out}")
    declared = load_declared_filters(declared_path)
    before = time.time()
    server_time = json.loads(fetch(f"https://{PUBLIC_HOST}/api/v3/time"))["serverTime"]
    after = time.time()
    skew_ms = int(server_time - (before + after) * 500)
    url = exchange_info_url(symbols)
    raw = fetch(url)
    received = now()
    snapshot = parse_exchange_info(raw, symbols)
    report = compare_with_declared(declared, snapshot)
    report["clock_skew_ms_server_minus_local"] = skew_ms
    report["source_url"] = url
    verified = None if snapshot.missing_symbols else build_verified_document(
        snapshot, declared, source_url=url, received_at=received)
    out.mkdir(parents=True)
    (out / "exchange_info.raw.json").write_bytes(raw)
    (out / "diff_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if verified is not None:
        (out / "verified_filters.json").write_text(json.dumps(verified, indent=2) + "\n",
                                                   encoding="utf-8")
    print(f"TB-008-A: exchangeInfo sha256={snapshot.raw_sha256} serverTime={snapshot.server_time_ms}"
          f" clock_skew_ms={skew_ms}")
    for verdict, count in report["counts"].items():
        print(f"  {verdict}: {count}")
    for row in report["rows"]:
        if row["verdict"] != "EQUAL":
            print(f"  {row['symbol']} {row['field']}: declared={row['declared']}"
                  f" exchange={row['exchange']} -> {row['verdict']}")
    print("READ-ONLY. Verified filters do not authorize any order.")
    return 0 if report["ok"] else 2


def main() -> int:
    p = argparse.ArgumentParser(description="Public read-only Binance Spot exchangeInfo (D-044)")
    p.add_argument("--allow-public-market-data", action="store_true", required=True,
                   help=f"explicit opt-in for anonymous HTTPS GET to {PUBLIC_HOST}")
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True, help="new folder for the evidence")
    p.add_argument("--declared", type=Path,
                   default=ROOT / "config" / "binance_spot_filters_declared.json")
    args = p.parse_args()
    try:
        return run(args.symbols, args.out, args.declared)
    except ValueError as exc:
        print(f"TB-008-A BLOCKED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
