"""TB-005-G synthetic-only native ZIP and checksum demonstration, fully offline."""
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from trader_binance.binance_spot_archive import (
    convert_binance_spot_zip, write_converted_local,
)
from trader_binance.local_spot_csv import load_local_spot_csv
from trader_binance.replay import ReplayStatus, query_historical

start = datetime(2025, 1, 2, tzinfo=timezone.utc)
seconds = 3600
scale = 1_000_000
epoch_seconds = int((start - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds())
archive_name = "BTCUSDT-1h-2025-01-02.zip"
stream = io.StringIO(newline="")
writer = csv.writer(stream, lineterminator="\n")
for i in range(24):
    opening = (epoch_seconds + seconds * i) * scale
    closing = opening + seconds * scale - 1
    price = str(100 + i)
    writer.writerow((
        str(opening), price, price, price, price,
        "0.12345678", str(closing), "12.34567890",
        "10", "0.04300000", "4.00100000", "0",
    ))

with TemporaryDirectory() as directory:
    root = Path(directory)
    archive = root / archive_name
    sidecar = root / (archive_name + ".CHECKSUM")
    csv_output = root / "normalized.csv"
    manifest_output = root / "manifest.json"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
        z.writestr(archive.stem + ".csv", stream.getvalue().encode("utf-8"))
    sidecar.write_text(
        hashlib.sha256(archive.read_bytes()).hexdigest() +
        "  " + archive.name + "\n", encoding="ascii",
    )
    result = convert_binance_spot_zip(
        archive, sidecar, base_asset="BTC", quote_asset="USDT",
        obtained_at_utc="2025-01-04T00:00:00Z",
    )
    write_converted_local(result, csv_output, manifest_output)
    imported = load_local_spot_csv(csv_output, manifest_output)
    status = query_historical(imported.evidence, imported.historical_window).status
    if status is not ReplayStatus.SATISFIED:
        raise AssertionError("synthetic conversion must be replay admissible")
    print("TB-005-G: ZIP LOCAL FICTICIO, NO INTERNET, NO EXCHANGE ACCESS")
    print("Rows converted:", imported.candles_count)
    print("Replay status:", status.value)
    print("ZIP checksum:", result.local_checksum_status)
    print("Origin authenticity:", result.authenticity)
    print("Receipt availability:", imported.provenance.availability_assumption)
    print("NO REAL BINANCE ARCHIVE WAS DOWNLOADED BY THIS EXAMPLE")
