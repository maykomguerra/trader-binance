"""TB-018-S1 (D-054): collect PUBLIC stablecoin supply series, 2019-2024 only.

Anonymous HTTPS GET to two public APIs, no key, cookie, account, exchange or
order: Coin Metrics Community (primary, CC BY-NC 4.0) and DefiLlama
stablecoins (secondary, for gate 0 only). Requires --allow-public-download.
Raw responses are not stored (only SHA-256 in the manifest); the CSVs stay
outside Git. Rows after 2024-12-31 are dropped.

  $env:PYTHONPATH = "src;."
  python examples/collect_stablecoin_supply.py --allow-public-download `
    --data-dir C:\\TraderBinanceData\\tb018
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import time
import urllib.error
import urllib.request

from research.tb018.supply import (
    WINDOW_END, WINDOW_START, check_url, collect_cm, collect_llama, manifest, write_series_csv,
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # never follow to another host
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)
_MAX_BYTES = 64 * 1024 * 1024


def https_get(url: str) -> bytes:
    """Anonymous GET with <= 1 request/s and up to 4 retries with backoff."""
    check_url(url)
    request = urllib.request.Request(
        url, headers={"User-Agent": "trader-binance-public-research/0.1",
                      "Accept": "application/json"},
    )
    delay = 2.0
    for attempt in range(5):
        time.sleep(1.0)
        try:
            with _OPENER.open(request, timeout=90) as response:
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status} for {url}")
                payload = response.read(_MAX_BYTES + 1)
                if len(payload) > _MAX_BYTES:
                    raise ValueError(f"response too large for {url}")
                return payload
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 4:
                raise ValueError(f"network error for {url}: {exc}") from exc
            time.sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--allow-public-download", action="store_true", required=True,
                   help="explicit opt-in for anonymous HTTPS to the two public APIs")
    p.add_argument("--data-dir", type=Path, required=True, help="folder outside Git")
    p.add_argument("--from", dest="first", default=WINDOW_START.isoformat())
    p.add_argument("--to", dest="last", default=WINDOW_END.isoformat())
    args = p.parse_args()
    first, last = date.fromisoformat(args.first), date.fromisoformat(args.last)
    args.data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    for source, collect, name in (
        ("coinmetrics_community", collect_cm, "primary-coinmetrics.csv"),
        ("defillama", collect_llama, "secondary-defillama.csv"),
    ):
        series, raws = collect(https_get, first, last)
        sha = write_series_csv(args.data_dir / name, series)
        doc = manifest(source, raws, name, sha, first, last, now)
        (args.data_dir / f"{name}.manifest.json").write_text(
            json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        counts = {a: len(v) for a, v in series.items()}
        print(f"TB-018-S1 {source}: {counts} rows -> {name} sha256={sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
