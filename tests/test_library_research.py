"""TB-006-B: end-to-end P1 library study on a GENERATED daily collected bundle.

Fake in-memory host (no network) serving data.binance.vision-shaped 1d ZIPs.
Not market data and not performance evidence.
"""
from datetime import datetime, timezone
import calendar
import csv
import hashlib
import io
import math
from pathlib import Path
import shutil
import unittest
import uuid
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.library_research import (
    active_variants,
    registered_variants,
    research_strategy_library,
)
from trader_binance.multi_archive_spot import combine_long_spot_history, write_combined_spot_files
from trader_binance.public_archive_collector import (
    BASE_URL, collect_spot_klines, plan_spot_kline_archives,
)
from trader_binance.research_ledger import count_variants, read_trials

UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
CLOCK = lambda: datetime(2026, 12, 5, 12, tzinfo=UTC)  # noqa: E731


def daily_zip(year, month, day0):
    start = datetime(year, month, 1, tzinfo=UTC)
    rows = calendar.monthrange(year, month)[1]
    scale = 1_000_000 if year >= 2025 else 1_000  # Binance switched to microseconds
    base = int((start - EPOCH).total_seconds()) * scale
    step = 86_400 * scale
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    for i in range(rows):
        k = day0 + i
        price = round(20000 * math.exp(0.002 * k) * (1 + 0.05 * math.sin(k / 9)), 2)
        writer.writerow((str(base + i * step), f"{price:.2f}", f"{price * 1.01:.2f}",
                         f"{price * 0.99:.2f}", f"{price:.2f}", "1.5",
                         str(base + (i + 1) * step - 1), "1.0", "10", "0.5", "0.5", "0"))
    name = f"BTCUSDT-1d-{year:04d}-{month:02d}"
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(name + ".csv", buffer.getvalue())
    return name + ".zip", out.getvalue(), rows


class DailyHost:
    def __init__(self, months):
        self.files = {}
        day = 0
        for year, month in months:
            name, raw, rows = daily_zip(year, month, day)
            day += rows
            url = f"{BASE_URL}/monthly/klines/BTCUSDT/1d/{name}"
            self.files[url] = raw
            self.files[url + ".CHECKSUM"] = (
                hashlib.sha256(raw).hexdigest() + "  " + name + "\n").encode("ascii")

    def __call__(self, url, limit):
        if url not in self.files:
            raise ValueError("HTTP 404 for " + url)
        return self.files[url]


class LibraryResearchTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent / f".library-scratch-{uuid.uuid4().hex}"
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root, True)

    def bundle(self, first, last):
        months = []
        y, m = map(int, first.split("-"))
        while f"{y:04d}-{m:02d}" <= last:
            months.append((y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        planned = plan_spot_kline_archives("BTCUSDT", "1d", first, last,
                                           now_utc=datetime(2026, 12, 5, tzinfo=UTC))
        result = collect_spot_klines(planned, self.root / "data", DailyHost(months),
                                     base_asset="BTC", quote_asset="USDT", clock=CLOCK)
        report = combine_long_spot_history(tuple(r.as_local_pair() for r in result),
                                           base_asset="BTC", quote_asset="USDT")
        folder = self.root / f"bundle-{first}"
        folder.mkdir()
        paths = (folder / "combined.csv", folder / "manifest.json", folder / "custody.json")
        write_combined_spot_files(report, *paths)
        return paths, report.admitted.provenance.sha256_checked

    def test_study_report_gates_and_ledger(self):
        paths, sha = self.bundle("2023-01", "2024-06")
        ledger = self.root / "trials.jsonl"
        p2 = ("rsi_reversion", "bollinger_reversion", "book_reversion")
        with self.assertRaisesRegex(ValueError, "no ACTIVE family"):
            research_strategy_library(*paths, expected_csv_sha256=sha, ledger_path=ledger)
        with self.assertRaisesRegex(ValueError, "unregistered"):
            research_strategy_library(*paths, expected_csv_sha256=sha,
                                      reproduce_families=("new_idea",))
        study = research_strategy_library(*paths, expected_csv_sha256=sha, ledger_path=ledger,
                                          reproduce_families=p2)
        self.assertEqual(study["segments"], 2)
        self.assertEqual(study["context_slots"], 365)
        self.assertEqual(study["trials_for_deflation"], 28)  # ledger + all pre-registered (P4 incl.)
        self.assertEqual(active_variants(), ())
        self.assertEqual(len(study["variants"]), len(registered_variants(p2)))
        self.assertEqual({r["family"] for r in study["variants"]},
                         {"rsi_reversion", "bollinger_reversion", "book_reversion"})
        self.assertEqual(study["quote_asset"], "USDT")
        for row in study["variants"]:
            self.assertIn(row["verdict"], {"REJECTED", "PENDING_SEALED_HOLDOUT"})
            self.assertEqual(row["gates"]["10_sealed_2025_holdout"], "NOT_EVALUATED")
        records = read_trials(ledger)
        self.assertEqual(count_variants(records), 9)
        again = research_strategy_library(*paths, expected_csv_sha256=sha, ledger_path=ledger,
                                          reproduce_families=p2)
        self.assertEqual(again["trials_for_deflation"], 28)  # same variants: N unchanged
        self.assertEqual(len(read_trials(ledger)), 18)

    def test_sealed_2025_is_refused(self):
        paths, sha = self.bundle("2023-12", "2025-01")
        with self.assertRaisesRegex(ValueError, "SEALED"):
            research_strategy_library(*paths, expected_csv_sha256=sha)


if __name__ == "__main__":
    unittest.main()
