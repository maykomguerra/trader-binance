"""TB-005-L: public archive collector, long combine and multi-fold research.

No network: a fake in-memory `fetch` serves GENERATED ZIPs/sidecars that
mimic data.binance.vision layout. Not market data, not performance evidence.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import calendar
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import uuid
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.collected_spot_research import research_collected_spot_history
from trader_binance.multi_archive_spot import (
    combine_checked_spot_archives, combine_long_spot_history, write_combined_spot_files,
)
from trader_binance.public_archive_collector import (
    BASE_URL, collect_spot_klines, plan_spot_kline_archives,
)

UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
NOW = datetime(2026, 12, 5, tzinfo=UTC)
CLOCK = lambda: datetime(2026, 12, 5, 12, tzinfo=UTC)  # noqa: E731


def month_zip(year: int, month: int, *, symbol="BTCUSDT", interval="1h") -> tuple[str, bytes]:
    start = datetime(year, month, 1, tzinfo=UTC)
    rows = calendar.monthrange(year, month)[1] * 24
    scale = 1_000_000 if start >= datetime(2025, 1, 1, tzinfo=UTC) else 1_000
    base = int((start - EPOCH).total_seconds()) * scale
    step = 3600 * scale
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    for i in range(rows):
        k = i + month * 1000
        price = Decimal("95000") + Decimal((k * 7) % 23 - 11) * Decimal("150") + Decimal(k % 97)
        writer.writerow((
            str(base + i * step), str(price), str(price + 50), str(price - 50), str(price),
            "1.5", str(base + (i + 1) * step - 1), "142500.0", "10", "0.5", "47500.0", "0",
        ))
    name = f"{symbol}-{interval}-{year:04d}-{month:02d}"
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(name + ".csv", buffer.getvalue())
    return name + ".zip", out.getvalue()


class FakeHost:
    def __init__(self, months):
        self.files: dict[str, bytes] = {}
        self.calls: list[str] = []
        for year, month in months:
            name, raw = month_zip(year, month)
            url = f"{BASE_URL}/monthly/klines/BTCUSDT/1h/{name}"
            self.files[url] = raw
            self.files[url + ".CHECKSUM"] = (
                hashlib.sha256(raw).hexdigest() + "  " + name + "\n"
            ).encode("ascii")

    def __call__(self, url: str, limit: int) -> bytes:
        self.calls.append(url)
        if url not in self.files:
            raise ValueError("HTTP 404 for " + url)
        return self.files[url]


class CollectorTests(unittest.TestCase):
    def setUp(self):
        # Persistent-style scratch OUTSIDE the temp folder (collector refuses temp).
        self.root = Path(__file__).resolve().parent / f".collector-scratch-{uuid.uuid4().hex}"
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.data = self.root / "data"

    def plan(self, first="2025-01", last="2025-02"):
        return plan_spot_kline_archives("BTCUSDT", "1h", first, last, now_utc=NOW)

    def collect(self, host, planned=None):
        return collect_spot_klines(
            planned or self.plan(), self.data, host,
            base_asset="BTC", quote_asset="USDT", clock=CLOCK,
        )

    def test_plan_urls_and_rejections(self):
        planned = self.plan("2024-11", "2025-02")
        self.assertEqual([p.period for p in planned], ["2024-11", "2024-12", "2025-01", "2025-02"])
        self.assertEqual(
            planned[0].zip_url,
            "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2024-11.zip",
        )
        self.assertEqual(planned[0].checksum_url, planned[0].zip_url + ".CHECKSUM")
        daily = plan_spot_kline_archives(
            "BTCUSDT", "1h", "2025-01-30", "2025-02-01", granularity="daily", now_utc=NOW,
        )
        self.assertEqual(daily[-1].zip_url.split("/")[-1], "BTCUSDT-1h-2025-02-01.zip")
        for args in (
            ("btcusdt", "1h", "2025-01", "2025-02"),
            ("BTCUSDT", "7m", "2025-01", "2025-02"),
            ("BTCUSDT", "1h", "2025-03", "2025-02"),
            ("BTCUSDT", "1h", "2026-11", "2026-12"),  # December not closed at NOW
            ("BTCUSDT", "1m", "2025-01", "2025-01"),  # 44,640 rows > budget
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                plan_spot_kline_archives(*args, now_utc=NOW)

    def test_download_verify_store_and_receipts(self):
        host = FakeHost([(2025, 1), (2025, 2)])
        result = self.collect(host)
        self.assertEqual([r.status for r in result], ["DOWNLOADED_VERIFIED"] * 2)
        self.assertEqual([r.candles for r in result], [744, 672])
        self.assertTrue(all(u.startswith(BASE_URL + "/") for u in host.calls))
        receipt = json.loads(result[0].receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["zip_sha256"], result[0].zip_sha256)
        self.assertEqual(receipt["origin_authenticity"], "UNSIGNED_SAME_HOST_SIDECAR")
        self.assertEqual(receipt["downloaded_at_utc"], "2026-12-05T12:00:00Z")
        self.assertFalse((self.data / ".staging").exists())

    def test_resume_does_not_redownload_or_overwrite(self):
        host = FakeHost([(2025, 1), (2025, 2)])
        self.collect(host)
        before = len(host.calls)
        again = self.collect(host)
        self.assertEqual(len(host.calls), before)
        self.assertEqual([r.status for r in again], ["ALREADY_PRESENT_REVERIFIED"] * 2)

    def test_tampered_stored_archive_is_detected_on_resume(self):
        host = FakeHost([(2025, 1), (2025, 2)])
        first = self.collect(host)
        first[0].zip_path.write_bytes(first[0].zip_path.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.collect(host)

    def test_checksum_mismatch_stores_nothing(self):
        host = FakeHost([(2025, 1), (2025, 2)])
        url = self.plan()[1].zip_url
        host.files[url] = host.files[url][:-3] + b"abc"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.collect(host)
        names = sorted(p.name for p in self.data.iterdir() if p.is_file())
        self.assertEqual(len(names), 3)  # only January zip+checksum+receipt
        self.assertTrue(all("2025-01" in n for n in names))

    def test_missing_remote_archive_blocks(self):
        with self.assertRaisesRegex(ValueError, "404"):
            self.collect(FakeHost([(2025, 1)]))

    def test_existing_file_without_receipt_is_refused(self):
        self.data.mkdir()
        (self.data / "BTCUSDT-1h-2025-01.zip").write_bytes(b"manual")
        with self.assertRaisesRegex(ValueError, "without collection receipt"):
            self.collect(FakeHost([(2025, 1), (2025, 2)]))

    def test_temp_folder_destination_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "temp"):
                collect_spot_klines(
                    self.plan(), Path(tmp) / "data", FakeHost([(2025, 1), (2025, 2)]),
                    base_asset="BTC", quote_asset="USDT", clock=CLOCK,
                )

    def test_long_combine_and_tb005i_limit_unchanged(self):
        result = self.collect(FakeHost([(2025, 1), (2025, 2)]))
        pairs = tuple(r.as_local_pair() for r in result)
        with self.assertRaisesRegex(ValueError, "slot budget"):
            combine_checked_spot_archives(pairs, base_asset="BTC", quote_asset="USDT")
        report = combine_long_spot_history(pairs, base_asset="BTC", quote_asset="USDT")
        self.assertEqual(report.candles_count, 1416)
        self.assertEqual([c.first_bar_index for c in report.custody], [0, 744])

    def test_multi_fold_research_on_collected_bundle(self):
        result = self.collect(FakeHost([(2025, 1), (2025, 2)]))
        report = combine_long_spot_history(
            tuple(r.as_local_pair() for r in result), base_asset="BTC", quote_asset="USDT",
        )
        bundle = self.root / "bundle"
        bundle.mkdir()
        paths = (bundle / "combined.csv", bundle / "manifest.json", bundle / "custody.json")
        write_combined_spot_files(report, *paths)
        sha = report.admitted.provenance.sha256_checked
        study = research_collected_spot_history(*paths, expected_csv_sha256=sha)
        self.assertEqual(study["fold_count"], (1416 - 24) // 24)
        self.assertEqual(len(study["folds"]), 58)
        agg = study["descriptive_aggregate_not_compounded"]
        self.assertEqual(agg["positive_folds"] + agg["negative_folds"] + agg["flat_folds"], 58)
        self.assertEqual([s["label"] for s in agg["cost_stress"]], ["adverse", "severe"])
        self.assertEqual(study["archives"], 2)
        # Same report twice: deterministic.
        self.assertEqual(study, research_collected_spot_history(*paths, expected_csv_sha256=sha))
        with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
            research_collected_spot_history(*paths, expected_csv_sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "no tail truncation"):
            research_collected_spot_history(
                *paths, expected_csv_sha256=sha, train_slots=24, oos_slots=25,
            )
        custody = json.loads(paths[2].read_text(encoding="utf-8"))
        custody["archives"][1]["first_bar_index"] = 743
        paths[2].unlink()
        paths[2].write_text(json.dumps(custody), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "not contiguous"):
            research_collected_spot_history(*paths, expected_csv_sha256=sha)


if __name__ == "__main__":
    unittest.main()
