"""TB-005-K: deterministic generated local input for CI, never market evidence.

All data is artificially generated. Public 72h market values are NOT bundled
with code or used in CI. The user will run the real archival study separately.
"""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.external_spot_research import research_local_spot_72h
from trader_binance.multi_archive_spot import (
    LocalArchivePair, combine_checked_spot_archives, write_combined_spot_files,
)

D = Decimal
start = datetime(2025, 1, 2, tzinfo=timezone.utc)
epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
with TemporaryDirectory() as temporary:
    root = Path(temporary)
    sources: list[LocalArchivePair] = []
    for day in range(3):
        date = start + timedelta(days=day)
        name = f"BTCUSDT-1h-{date.date().isoformat()}.zip"
        zip_path = root / name
        sidecar_path = root / (name + ".CHECKSUM")
        text = io.StringIO(newline="")
        out = csv.writer(text, lineterminator="\n")
        for hour in range(24):
            index = day * 24 + hour
            price = D("95000") + D((index * 7) % 15 - 7) * D("500")
            instant = int((date + timedelta(hours=hour) - epoch).total_seconds()) * 1_000_000
            out.writerow((
                str(instant), str(price), str(price), str(price), str(price), "0.1",
                str(instant + 3_600_000_000 - 1), str(price * D("0.1")),
                "10", "0.04", str(price * D("0.04")), "0",
            ))
        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(name.removesuffix(".zip") + ".csv", text.getvalue().encode())
        sidecar_path.write_text(
            hashlib.sha256(zip_path.read_bytes()).hexdigest() + "  " + name + "\n",
            encoding="ascii",
        )
        sources.append(LocalArchivePair(
            zip_path, sidecar_path, "2025-01-10T00:00:00Z",
        ))
    combined = combine_checked_spot_archives(
        tuple(sources), base_asset="BTC", quote_asset="USDT",
    )
    csv_path = root / "data.csv"
    manifest_path = root / "manifest.json"
    custody_path = root / "custody.json"
    write_combined_spot_files(combined, csv_path, manifest_path, custody_path)
    report = research_local_spot_72h(
        csv_path, manifest_path, custody_path,
        expected_csv_sha256=hashlib.sha256(csv_path.read_bytes()).hexdigest(),
    )
    assert len(report["folds"]) == 2
    assert report["candles"] == 72
    print("TB-005-K: GENERATED 72-BAR DEMO, NOT REAL BINANCE MARKET DATA")
    print("Status:", report["status"])
    for fold in report["folds"]:
        print("OOS", fold["ordinal"], "EMA", fold["selected_policy"]["ema_period"],
              "SMA", fold["selected_policy"]["sma_period"],
              "delta", fold["selected_policy_oos"]["net_change_quote"])
    print("Benchmarks, costs and custody available:", bool(json.dumps(report)))
    print("NO VALIDATION OF REAL STRATEGY PROFITABILITY OR OPERATION")
