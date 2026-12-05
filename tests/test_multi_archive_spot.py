"""TB-005-I: strict multi-file Spot source custody and replay integration.

All ZIPs and sidecars are fabricated inside tempfile; not Binance market data.
"""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZIP_DEFLATED

from trader_binance.holdout_research import DeclaredStress, HoldoutPlan
from trader_binance.local_spot_csv import ASSUMPTION, load_local_spot_csv
from trader_binance.multi_archive_spot import (
    LocalArchivePair, combine_checked_spot_archives, write_combined_spot_files,
)
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.replay import ReplayStatus, query_historical
from trader_binance.strategy_research import AlignmentResearchPolicy
from trader_binance.walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward


D = Decimal
UTC = timezone.utc
START = datetime(2025, 1, 2, tzinfo=UTC)
OBTAINED = "2025-02-04T00:00:00Z"


def native_bytes(start: datetime, count: int, interval: int, *, offset: int = 0) -> bytes:
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    base = int((start - epoch).total_seconds()) * 1_000_000
    step = interval * 1_000_000
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    for i in range(count):
        price = str(100 + (i + offset) % 13)
        opening = base + i * step
        writer.writerow((
            str(opening), price, price, price, price, "0.1",
            str(opening + step - 1), "10.0", "4", "0.02", "2.0", "0",
        ))
    return stream.getvalue().encode("utf-8")


class MultiArchiveTests(unittest.TestCase):
    def setUp(self):
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def put(self, name: str, start: datetime, count: int, seconds: int,
            *, offset: int = 0, checksum_override=None, obtained=OBTAINED) -> LocalArchivePair:
        zip_path = self.root / name
        check_path = self.root / (name + ".CHECKSUM")
        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                name.removesuffix(".zip") + ".csv",
                native_bytes(start, count, seconds, offset=offset),
            )
        raw = zip_path.read_bytes()
        sidecar = (
            (hashlib.sha256(raw).hexdigest() + "  " + name + "\n").encode("ascii")
            if checksum_override is None else checksum_override
        )
        check_path.write_bytes(sidecar)
        return LocalArchivePair(zip_path, check_path, obtained)

    def three_days(self):
        return tuple(
            self.put(
                "BTCUSDT-1h-" + (START + timedelta(days=i)).date().isoformat() + ".zip",
                START + timedelta(days=i), 24, 3600, offset=24*i,
            )
            for i in range(3)
        )

    def combine(self, archives=None):
        return combine_checked_spot_archives(
            self.three_days() if archives is None else archives,
            base_asset="BTC", quote_asset="USDT",
        )

    def test_three_consecutive_1h_days_are_admitted_as_72_bars(self):
        out = self.combine()
        self.assertEqual(out.candles_count, 72)
        self.assertEqual(out.admitted.historical_window.start, START)
        self.assertEqual(out.admitted.historical_window.end,
                         START + timedelta(days=3))
        self.assertIs(query_historical(out.admitted.evidence,
                                     out.admitted.historical_window).status,
                      ReplayStatus.SATISFIED)
        self.assertEqual(out.admitted.evidence[24].candle.open_time,
                         START + timedelta(days=1))

    def test_four_archives_cross_month_boundary_utc(self):
        day = datetime(2025, 1, 30, tzinfo=UTC)
        sources = tuple(
            self.put("BTCUSDT-1h-" + (day+timedelta(days=i)).date().isoformat() + ".zip",
                     day+timedelta(days=i), 24, 3600)
            for i in range(4)
        )
        result = self.combine(sources)
        self.assertEqual(result.candles_count, 96)
        self.assertEqual(result.admitted.historical_window.end,
                         datetime(2025, 2, 3, tzinfo=UTC))

    def test_complete_custody_has_one_digest_and_range_per_file(self):
        inputs = self.three_days()
        result = self.combine(inputs)
        doc = json.loads(result.custody_json)
        self.assertEqual(doc["bundle_version"], "TB-SPOT-ARCHIVE-BUNDLE/v1")
        self.assertEqual(doc["source_authenticity"], "UNVERIFIED_LOCAL_SIDECARS")
        self.assertEqual(doc["row_count"], 72)
        self.assertEqual(doc["normalized_csv_sha256"],
                         hashlib.sha256(result.normalized_csv).hexdigest())
        self.assertEqual(doc["normalized_manifest_sha256"],
                         hashlib.sha256(result.manifest_json).hexdigest())
        self.assertEqual(len(doc["archives"]), 3)
        for i, item in enumerate(result.custody):
            self.assertEqual(item.zip_filename, inputs[i].zip_path.name)
            self.assertEqual(item.zip_sha256,
                             hashlib.sha256(inputs[i].zip_path.read_bytes()).hexdigest())
            self.assertEqual(item.checksum_file_sha256,
                             hashlib.sha256(inputs[i].checksum_path.read_bytes()).hexdigest())
            self.assertEqual((item.first_bar_index, item.next_bar_index),
                             (i*24, (i+1)*24))
            self.assertEqual(item.candles, 24)
            self.assertEqual(item.origin_authenticity, "UNVERIFIED_SIDECAR_ORIGIN")

    def test_revalidates_combined_csv_via_existing_tb005f_importer(self):
        out = self.combine()
        csv_dest, man_dest = self.root/"data.csv", self.root/"data.json"
        custody = self.root/"data.custody.json"
        write_combined_spot_files(out, csv_dest, man_dest, custody)
        self.assertEqual(out.admitted, load_local_spot_csv(csv_dest, man_dest))
        self.assertEqual(custody.read_bytes(), out.custody_json)
        self.assertEqual(json.loads(man_dest.read_text())["availability_model"], ASSUMPTION)
        self.assertEqual(json.loads(man_dest.read_text())["row_count"], 72)

    def test_asof_closes_before_future_day_without_lookahead(self):
        from trader_binance.replay import HistoricalWindow
        out = self.combine()
        window = out.admitted.historical_window
        first = HistoricalWindow(window.pair, window.timeframe, window.start,
                                 window.start + timedelta(days=1),
                                 window.start + timedelta(days=1), 24)
        self.assertIs(query_historical(out.admitted.evidence, first).status,
                      ReplayStatus.SATISFIED)
        not_yet = replace(window, as_of=window.start + timedelta(days=1))
        self.assertIs(query_historical(out.admitted.evidence, not_yet).status,
                      ReplayStatus.INSUFFICIENT)

    def test_72_bar_history_feeds_existing_two_fold_walkforward(self):
        out = self.combine()
        policies = (
            AlignmentResearchPolicy(3, 4, D("0.5")),
            AlignmentResearchPolicy(2, 5, D("0.5")),
        )
        policy = RollingWalkForwardPlan(
            HoldoutPlan(24, 24, policies, D("200"),
                        CostAssumptions(D("10"), D("5")),
                        (DeclaredStress("adverse", CostAssumptions(D("30"), D("20"))),),
                        ), 2,
        )
        result = evaluate_rolling_walk_forward(
            out.admitted.evidence, out.admitted.historical_window, policy,
        )
        self.assertIs(result.status, SimulationStatus.COMPLETE)
        self.assertEqual(len(result.folds), 2)
        self.assertEqual(result.aggregate.folds, 2)
        self.assertEqual(result.folds[0].report.holdout_window.end,
                         result.folds[1].report.holdout_window.start)

    def test_out_of_order_archives_are_rejected_not_sorted(self):
        inputs = self.three_days()
        with self.assertRaisesRegex(ValueError, "reversed|overlapping"):
            self.combine((inputs[1], inputs[0], inputs[2]))

    def test_middle_day_missing_blocks_all_results(self):
        inputs = self.three_days()
        with self.assertRaisesRegex(ValueError, "gap"):
            self.combine((inputs[0], inputs[2]))

    def test_duplicate_archive_names_fail_even_if_path_differs(self):
        inputs = self.three_days()
        with self.assertRaisesRegex(ValueError, "duplicate archive"):
            self.combine((inputs[0], inputs[0]))

    def test_duplicate_date_in_new_archive_same_range_blocks(self):
        a = self.three_days()
        with self.assertRaises(ValueError):
            self.combine((a[0], a[1], a[1]))

    def test_mixed_timeframes_rejected(self):
        a = self.three_days()
        day = START + timedelta(days=3)
        different = self.put("BTCUSDT-1d-2025-01-05.zip", day, 1, 86400)
        with self.assertRaisesRegex(ValueError, "timeframe"):
            self.combine((a[0], a[1], a[2], different))

    def test_mixed_pairs_rejected(self):
        a = self.three_days()
        day = START + timedelta(days=3)
        other = self.put("ETHUSDT-1h-2025-01-05.zip", day, 24, 3600)
        with self.assertRaises(ValueError):
            self.combine((a[0], a[1], a[2], other))

    def test_monthly_daily_overlap_rejected(self):
        month_start = datetime(2025, 1, 1, tzinfo=UTC)
        month = self.put("BTCUSDT-1d-2025-01.zip", month_start, 31, 86400)
        day = self.put("BTCUSDT-1d-2025-01-02.zip",
                       month_start + timedelta(days=1), 1, 86400)
        with self.assertRaisesRegex(ValueError, "overlapping"):
            self.combine((month, day))

    def test_bad_checksum_on_last_archive_blocks_no_partial_output(self):
        a = self.three_days()
        a[2].checksum_path.write_text("0"*64 + "  " + a[2].zip_path.name + "\n")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.combine(a)
        self.assertEqual(sorted(p.name for p in self.root.iterdir() if p.suffix == ".json"), [])

    def test_wrong_checksum_file_name_fails_existing_tb005g(self):
        a = self.three_days()
        altered = LocalArchivePair(a[2].zip_path, a[0].checksum_path, OBTAINED)
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.combine(a[:2] + (altered,))

    def test_mutating_last_archive_updates_custody_but_not_first_two(self):
        inputs = self.three_days()
        original = self.combine(inputs)
        new_last = self.put("BTCUSDT-1h-2025-01-04.zip",
                            START + timedelta(days=2), 24, 3600, offset=500)
        new = self.combine(inputs[:2] + (new_last,))
        self.assertEqual(new.custody[:2], original.custody[:2])
        self.assertNotEqual(new.custody[2].zip_sha256, original.custody[2].zip_sha256)
        self.assertNotEqual(new.normalized_csv, original.normalized_csv)
        self.assertEqual(new.custody[2].origin_authenticity, "UNVERIFIED_SIDECAR_ORIGIN")

    def test_pair_unchanged_after_combined_conversion(self):
        inputs = self.three_days()
        before = [(x.zip_path.read_bytes(), x.checksum_path.read_bytes())
                  for x in inputs]
        self.combine(inputs)
        self.assertEqual(before, [(x.zip_path.read_bytes(), x.checksum_path.read_bytes())
                                  for x in inputs])

    def test_ordered_inputs_are_reproducible(self):
        inputs = self.three_days()
        self.assertEqual(self.combine(inputs), self.combine(inputs))

    def test_reject_non_tuple_empty_single_or_too_many_files(self):
        a = self.three_days()
        for bad in ([], (), (a[0],), tuple(a[0] for _ in range(13))):
            with self.subTest(size=len(bad)), self.assertRaises(ValueError):
                self.combine(bad)

    def test_reject_invalid_source_types_and_paths(self):
        with self.assertRaises(ValueError):
            LocalArchivePair("archive.zip", Path("c.CHECKSUM"), OBTAINED)
        a = self.three_days()
        with self.assertRaises(ValueError):
            self.combine((a[0], "not an archive"))

    def test_over_budget_monthly_hourly_rejected_not_truncated(self):
        month = self.put("BTCUSDT-1h-2025-01.zip",
                         datetime(2025, 1, 1, tzinfo=UTC), 744, 3600)
        day = self.put("BTCUSDT-1h-2025-02-01.zip",
                       datetime(2025, 2, 1, tzinfo=UTC), 24, 3600)
        with self.assertRaisesRegex(ValueError, "slot budget"):
            self.combine((month, day))

    def test_reject_missing_or_malformed_source_file(self):
        a = self.three_days()
        a[2].zip_path.unlink()
        with self.assertRaises(ValueError):
            self.combine(a)

    def test_write_never_overwrites_existing_file(self):
        out = self.combine()
        first = self.root/"existing.csv"
        first.write_text("PRIVATE")
        other = self.root/"new.json"
        third = self.root/"custody.json"
        with self.assertRaisesRegex(ValueError, "overwrite"):
            write_combined_spot_files(out, first, other, third)
        self.assertEqual(first.read_text(), "PRIVATE")
        self.assertFalse(other.exists())

    def test_write_failure_on_final_path_cleans_partial_files(self):
        out = self.combine()
        first = self.root/"staged.csv"
        second = self.root/"staged.manifest.json"
        third = self.root/"nonexistent"/"custody.json"
        with self.assertRaises(OSError):
            write_combined_spot_files(out, first, second, third)
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())

    def test_immutable_source_and_result(self):
        out = self.combine()
        with self.assertRaises(FrozenInstanceError):
            out.candles_count = 13  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            out.custody[0].zip_sha256 = "0"*64  # type: ignore[misc]

    def test_declarations_per_file_preserved_and_max_into_manifest(self):
        sources = list(self.three_days())
        sources[0] = replace(sources[0], obtained_at_utc="2025-02-02T00:00:00Z")
        sources[2] = replace(sources[2], obtained_at_utc="2025-02-05T00:00:00Z")
        out = self.combine(tuple(sources))
        self.assertEqual(out.custody[0].declared_obtained_at_utc,
                         datetime(2025, 2, 2, tzinfo=UTC))
        self.assertEqual(json.loads(out.manifest_json)["declared_obtained_at_utc"],
                         "2025-02-05T00:00:00Z")

    def test_each_bad_obtain_time_causes_total_block(self):
        src = list(self.three_days())
        src[2] = replace(src[2], obtained_at_utc="2025-01-04T12:00:00+00:00")
        with self.assertRaises(ValueError):
            self.combine(tuple(src))

    def test_source_authenticity_not_proven_by_consistent_sidecars(self):
        out = self.combine()
        self.assertEqual(out.admitted.provenance.origin_authenticity,
                         "UNVERIFIED_USER_DECLARATION")
        self.assertEqual(json.loads(out.custody_json)["source_authenticity"],
                         "UNVERIFIED_LOCAL_SIDECARS")
        self.assertTrue(all(x.checksum_status == "MATCHED_SUPPLIED_LOCAL_SIDECAR"
                            for x in out.custody))


if __name__ == "__main__":
    unittest.main()
