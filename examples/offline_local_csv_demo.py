"""TB-005-F deterministic local-file demonstration; creates temp synthetic files.

Does not fetch any market data or touch the user's filesystem outside a
disposable temp directory; source authenticity explicitly unverified.
"""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from trader_binance.local_spot_csv import ASSUMPTION, COLUMNS, SCHEMA, load_local_spot_csv
from trader_binance.replay import ReplayStatus, query_historical

start = datetime(2026, 11, 8, 23, 58, tzinfo=timezone.utc)
minute = timedelta(minutes=1)
buffer = io.StringIO(newline="")
writer = csv.writer(buffer, lineterminator="\n")
writer.writerow(COLUMNS)
for i, price in enumerate(("100", "110", "120", "130")):
    instant = (start + i * minute).strftime("%Y-%m-%dT%H:%M:%SZ")
    writer.writerow((instant, price, price, price, price, "0.50000001", "50.000001"))
raw = buffer.getvalue().encode("utf-8")
end = start + 4 * minute
manifest = {
    "format_version": SCHEMA,
    "venue": "BINANCE",
    "symbol": "BTCUSDT",
    "base_asset": "BTC",
    "quote_asset": "USDT",
    "timeframe_seconds": 60,
    "start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
    "end_utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
    "row_count": 4,
    "csv_sha256": hashlib.sha256(raw).hexdigest(),
    "declared_provider": "SYNTHETIC_DEMO_NOT_BINANCE",
    "acquisition_reference": "generated inside tempfile for TB-005-F tests",
    "declared_obtained_at_utc": "2026-11-09T01:00:00Z",
    "availability_model": ASSUMPTION,
}
with TemporaryDirectory() as temp:
    csv_path = Path(temp) / "candles.csv"
    manifest_path = Path(temp) / "manifest.json"
    csv_path.write_bytes(raw)
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    result = load_local_spot_csv(csv_path, manifest_path)
    admissible = query_historical(result.evidence, result.historical_window)
    if admissible.status is not ReplayStatus.SATISFIED:
        raise AssertionError("local synthetic CSV must be replay-admitted")
    print("TB-005-F: CSV LOCAL SINTETICO, SEM DOWNLOAD, SEM BINANCE OU ORDENS")
    print("Import status: STRUCTURE_AND_HASH_OK", "candles:", result.candles_count)
    print("Replay:", admissible.status.value)
    print("First close Decimal:", admissible.bars[0].close)
    print("Last close Decimal:", admissible.bars[-1].close)
    print("Origin authenticity:", result.provenance.origin_authenticity)
    print("Historical availability:", result.provenance.availability_assumption)
    print("HASH CHECK != AUTHENTICITY PROOF; NOT A REAL MARKET DATA TEST")
