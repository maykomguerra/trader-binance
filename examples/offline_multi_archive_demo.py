"""TB-005-I: three synthetic daily public-style Spot archives in temp files.

Test pipeline ZIP+CHECKSUM -> per-file TB-005-G -> combined TB-005-F -> replay.
No Binance files are downloaded, no account access, no actual trading.
"""
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from trader_binance.local_spot_csv import load_local_spot_csv
from trader_binance.multi_archive_spot import (
    LocalArchivePair, combine_checked_spot_archives, write_combined_spot_files,
)
from trader_binance.replay import ReplayStatus, query_historical
from trader_binance.strategy_research import AlignmentResearchPolicy
from trader_binance.holdout_research import HoldoutPlan, DeclaredStress
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward

D = Decimal
START = datetime(2025, 1, 2, tzinfo=timezone.utc)
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
SCALE = 1_000_000

with TemporaryDirectory() as directory:
    root = Path(directory)
    archives: list[LocalArchivePair] = []
    for day in range(3):
        date = START + day * timedelta(days=1)
        name = "BTCUSDT-1h-" + date.date().isoformat() + ".zip"
        path = root / name
        check = root / (name + ".CHECKSUM")
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator="\n")
        for hour in range(24):
            candle = date + hour * HOUR
            timestamp = int((candle - EPOCH).total_seconds()) * SCALE
            price = str(100 + (day * 24 + hour) % 13)
            writer.writerow((
                str(timestamp), price, price, price, price, "0.1",
                str(timestamp + 3600 * SCALE - 1),
                "10.0", "4", "0.02", "2.0", "0",
            ))
        with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(name.removesuffix(".zip") + ".csv",
                             stream.getvalue().encode("utf-8"))
        check.write_text(
            hashlib.sha256(path.read_bytes()).hexdigest() +
            "  " + name + "\n", encoding="ascii",
        )
        archives.append(LocalArchivePair(path, check, "2025-02-04T00:00:00Z"))
    combined = combine_checked_spot_archives(
        tuple(archives), base_asset="BTC", quote_asset="USDT",
    )
    csv_path = root / "combined.csv"
    manifest_path = root / "combined.json"
    custody_path = root / "combined.custody.json"
    write_combined_spot_files(combined, csv_path, manifest_path, custody_path)
    reread = load_local_spot_csv(csv_path, manifest_path)
    status = query_historical(reread.evidence, reread.historical_window).status
    if status is not ReplayStatus.SATISFIED:
        raise AssertionError("offline combined replay must be admitted")
    policy = RollingWalkForwardPlan(
        HoldoutPlan(
            24, 24, (
                AlignmentResearchPolicy(3, 4, D("0.5")),
                AlignmentResearchPolicy(2, 5, D("0.5")),
            ), D("200"), CostAssumptions(D("10"), D("5")),
            (DeclaredStress("adverse", CostAssumptions(D("30"), D("20"))),),
        ), 2,
    )
    folds = evaluate_rolling_walk_forward(
        reread.evidence, reread.historical_window, policy,
    )
    if not folds.completed or len(folds.folds) != 2:
        raise AssertionError("72 offline candles must supply two OOS folds")
    print("TB-005-I: THREE SYNTHETIC DAILY ZIPS OFFLINE (NOT REAL BINANCE DATA)")
    print("Archives:", len(combined.custody), "| Candles:", combined.candles_count)
    print("TB-005-A replay:", status.value)
    print("TB-005-E walk-forward completed folds:", len(folds.folds))
    print("Custody per file:", len(combined.custody),
          "| source authenticities:",
          "/".join(sorted({i.origin_authenticity for i in combined.custody})))
    print("HISTORICAL RECEIPTS STILL ASSUMED; NO REAL STRATEGY RESULTS")
