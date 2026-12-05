"""TB-006-F: list the P4 universe from the PUBLIC archive bucket (names only).

Reads the anonymous S3 listing behind data.binance.vision (the same public
bucket the website renders), to learn WHICH `*USDT` symbols exist, delisted
ones included, and WHICH monthly 1d archives each has up to 2024-12. It never
downloads prices. Requires --allow-public-listing. No keys, account or SDK.

  $env:PYTHONPATH = "src"
  python examples/list_xs_momentum_universe.py --allow-public-listing `
    --out docs/research/data/TB-006-F-UNIVERSE-LISTING.json
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time
import urllib.parse
import urllib.request

from trader_binance.xs_data import build_universe_manifest, months_from_keys, parse_s3_listing

LIST_HOST = "s3-ap-northeast-1.amazonaws.com"
LIST_URL = "https://" + LIST_HOST + "/data.binance.vision"
ROOT = "data/spot/monthly/klines/"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _get(params: dict[str, str]) -> bytes:
    url = LIST_URL + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "trader-binance-listing/0.1"})
    if request.host != LIST_HOST or request.type != "https":
        raise ValueError("refusing non-public-listing URL")
    for attempt in range(5):
        try:
            with _OPENER.open(request, timeout=60) as response:
                return response.read(5_000_001)
        except Exception as exc:  # noqa: BLE001 - retried; network errors vary
            if attempt == 4:
                raise ValueError(f"listing failed for {url}: {exc}") from exc
            time.sleep(2 ** attempt)
    raise AssertionError


def _list_all(prefix: str, delimiter: bool) -> tuple[list[str], list[str]]:
    prefixes, keys, marker = [], [], ""
    while True:
        params = {"prefix": prefix, "marker": marker}
        if delimiter:
            params["delimiter"] = "/"
        page = parse_s3_listing(_get(params))
        prefixes += page.prefixes
        keys += page.keys
        if not page.truncated:
            return prefixes, keys
        marker = page.next_marker or ""


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--allow-public-listing", action="store_true", required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    listed_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prefixes, _ = _list_all(ROOT, delimiter=True)
    symbols = sorted(x[len(ROOT):].rstrip("/") for x in prefixes if x.endswith("USDT/"))
    print(f"{len(symbols)} *USDT symbol folders in the public archive")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    cache = args.out.with_name(args.out.name + ".partial")
    months: dict[str, tuple[str, ...]] = {}
    if cache.is_file():  # resume an interrupted listing
        months = {k: tuple(v) for k, v in json.loads(cache.read_text(encoding="utf-8")).items()}
    for n, symbol in enumerate(symbols, 1):
        if symbol not in months:
            _, keys = _list_all(f"{ROOT}{symbol}/1d/", delimiter=False)
            months[symbol] = months_from_keys(symbol, tuple(keys))
            cache.write_text(json.dumps(months), encoding="utf-8")
        if n % 50 == 0:
            print(f"  {n}/{len(symbols)} listed")
    manifest = build_universe_manifest(
        months, listed_at_utc=listed_at, source=LIST_URL + "?prefix=" + ROOT,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    cache.unlink(missing_ok=True)
    files = sum(len(v) for v in manifest["symbols"].values())
    print(f"included {len(manifest['symbols'])} symbols, {files} monthly archives "
          f"(<= 2024-12); excluded {len(manifest['excluded'])} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
