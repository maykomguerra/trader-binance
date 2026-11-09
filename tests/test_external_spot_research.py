"""TB-005-K: real-input-shaped retrospective research using existing engines.

Fixtures are GENERATED (not market results), with ZIPs and sidecars admitted
through TB-005-I then an actual TB-005-F CSV/manifest/custody triple.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import csv
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.external_spot_research import (
    EXPECTED_SLOTS, FIXED_PLAN, STUDY_SCHEMA, research_local_spot_72h,
)
from trader_binance.local_spot_csv import load_local_spot_csv
from trader_binance.multi_archive_spot import (
    LocalArchivePair, combine_checked_spot_archives, write_combined_spot_files,
)
from trader_binance.walk_forward import evaluate_rolling_walk_forward

UTC = timezone.utc
START = datetime(2025, 1, 2, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
D = Decimal


def synthetic_price(index: int, *, third_day_changed: bool = False) -> Decimal:
    if third_day_changed and index >= 48:
        return D("95500") + D((index * 3) % 11 - 5) * D("1200")
    return D("95500") + D((index * 7) % 15 - 7) * D("500") + D(index // 24) * D("300")


class LocalResearch72Tests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.next_id = 0

    def fixture(self, *, third_day_changed=False):
        self.next_id += 1
        root = self.root / str(self.next_id)
        root.mkdir()
        archives = []
        for day in range(3):
            date = START + timedelta(days=day)
            name = "BTCUSDT-1h-" + date.date().isoformat() + ".zip"
            z = root / name
            checksum = root / (name + ".CHECKSUM")
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            for hour in range(24):
                ordinal = day * 24 + hour
                price = synthetic_price(ordinal, third_day_changed=third_day_changed)
                open_at = date + timedelta(hours=hour)
                micro = int((open_at - EPOCH).total_seconds()) * 1_000_000
                writer.writerow((
                    str(micro), str(price), str(price), str(price), str(price),
                    "0.1", str(micro + 3600 * 1_000_000 - 1),
                    str(price * D("0.1")),
                    "10", "0.04", str(price * D("0.04")), "0",
                ))
            with ZipFile(z, "w", compression=ZIP_DEFLATED) as archive:
                archive.writestr(name.removesuffix(".zip") + ".csv",
                                 buffer.getvalue().encode("utf-8"))
            checksum.write_text(
                hashlib.sha256(z.read_bytes()).hexdigest() + "  " + name + "\n",
                encoding="ascii",
            )
            archives.append(LocalArchivePair(z, checksum, "2025-01-10T00:00:00Z"))
        combo = combine_checked_spot_archives(
            tuple(archives), base_asset="BTC", quote_asset="USDT"
        )
        csv_path = root / "combined.csv"
        manifest_path = root / "manifest.json"
        custody_path = root / "custody.json"
        write_combined_spot_files(combo, csv_path, manifest_path, custody_path)
        return csv_path, manifest_path, custody_path, hashlib.sha256(
            csv_path.read_bytes()
        ).hexdigest()

    def run_study(self, source):
        csv_path, manifest, custody, sha = source
        return research_local_spot_72h(csv_path, manifest, custody, expected_csv_sha256=sha)

    def test_all_admitted_records_complete_two_folds_and_one_source_each_day(self):
        result = self.run_study(self.fixture())
        self.assertEqual(result["status"], "COMPLETE_RETROSPECTIVE_EXPLORATORY_ONLY")
        self.assertEqual(result["schema"], STUDY_SCHEMA)
        self.assertEqual(result["candles"], EXPECTED_SLOTS)
        self.assertEqual(result["start_utc"], "2025-01-02T00:00:00Z")
        self.assertEqual(result["end_utc_exclusive"], "2025-01-05T00:00:00Z")
        self.assertEqual(len(result["folds"]), 2)
        self.assertEqual(len(result["zip_sha256_by_day"]), 3)

    def test_fixed_0_001_btc_is_affordable_for_virtual_200_usdt(self):
        r = self.run_study(self.fixture())
        self.assertEqual(r["fixed_base_quantity_btc"], "0.001")
        self.assertEqual(r["initial_virtual_quote_usdt_per_fold"], "200")
        self.assertTrue(all(p["base_quantity_btc"] == "0.001"
                            for p in r["policy_candidates"]))
        self.assertEqual(
            [(p["ema_period"], p["sma_period"]) for p in r["policy_candidates"]],
            [(3, 4), (2, 5), (3, 6)],
        )

    def test_24h_train_and_disjoint_oos_windows(self):
        r = self.run_study(self.fixture())
        self.assertEqual(r["folds"][0]["train_start_utc"], "2025-01-02T00:00:00Z")
        self.assertEqual(r["folds"][0]["oos_start_utc"], "2025-01-03T00:00:00Z")
        self.assertEqual(r["folds"][0]["oos_end_utc_exclusive"],
                         r["folds"][1]["oos_start_utc"])
        self.assertEqual(r["folds"][1]["train_start_utc"],
                         r["folds"][0]["oos_start_utc"])

    def test_original_walkforward_scores_match_adapter_without_new_backtest(self):
        src = self.fixture()
        r = self.run_study(src)
        imported = load_local_spot_csv(src[0], src[1])
        pure = evaluate_rolling_walk_forward(
            imported.evidence, imported.historical_window, FIXED_PLAN,
        )
        self.assertTrue(pure.completed)
        for i, fold in enumerate(pure.folds):
            self.assertEqual(
                r["folds"][i]["selected_policy_oos"]["net_change_quote"],
                str(fold.selected_metrics.net_change_vs_initial_quote),
            )
            self.assertEqual(
                r["folds"][i]["buy_and_hold_same_fixed_quantity_oos"]["net_change_quote"],
                str(fold.buy_and_hold_metrics.net_change_vs_initial_quote),
            )

    def test_both_benchmarks_and_cost_stresses_reported(self):
        r = self.run_study(self.fixture())
        for item in r["folds"]:
            self.assertIn("selected_policy_oos", item)
            self.assertIn("buy_and_hold_same_fixed_quantity_oos", item)
            self.assertEqual(item["stay_in_cash_oos"]["net_change_quote"], "0")
            self.assertEqual([case["label"] for case in item["cost_stress_oos"]],
                             ["adverse", "severe"])
            self.assertEqual(len(item["training_selection_scores"]), 3)

    def test_aggregates_are_descriptive_not_compounded(self):
        r = self.run_study(self.fixture())
        sums = sum(
            (D(f["selected_policy_oos"]["net_change_quote"]) for f in r["folds"]),
            D(0),
        )
        agg = r["descriptive_aggregate_not_compounded"]
        self.assertEqual(D(agg["sum_independent_strategy_change_quote"]), sums)
        self.assertEqual(agg["positive_folds"] + agg["negative_folds"] + agg["flat_folds"], 2)
        self.assertEqual(len(agg["cost_stress"]), 2)

    def test_mutating_later_oos_cannot_rewrite_past_training_or_first_oos(self):
        old = self.run_study(self.fixture())
        new = self.run_study(self.fixture(third_day_changed=True))
        self.assertEqual(old["folds"][0], new["folds"][0])
        self.assertEqual(old["folds"][1]["training_selection_scores"],
                         new["folds"][1]["training_selection_scores"])
        self.assertEqual(old["folds"][1]["selected_policy"],
                         new["folds"][1]["selected_policy"])
        self.assertNotEqual(old["input_csv_sha256"], new["input_csv_sha256"])

    def test_research_output_reproducible_and_json_serializable(self):
        src = self.fixture()
        old = self.run_study(src)
        self.assertEqual(old, self.run_study(src))
        self.assertEqual(old, json.loads(json.dumps(old, sort_keys=True)))
        self.assertTrue(any("NOT_EXTERNALLY_PREREGISTERED" in item
                            for item in old["research_limitations"]))

    def test_reject_expected_sha_tampering_without_scoring(self):
        src = self.fixture()
        with self.assertRaisesRegex(ValueError, "SHA-256 differs"):
            research_local_spot_72h(*src[:3], expected_csv_sha256="0"*64)

    def test_reject_invalid_expected_sha_or_bad_path_types(self):
        src = self.fixture()
        for bad in ("a"*63, "X"*64, "", 123):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                research_local_spot_72h(*src[:3], expected_csv_sha256=bad)
        with self.assertRaises(ValueError):
            research_local_spot_72h(str(src[0]), src[1], src[2],
                                    expected_csv_sha256=src[3])

    def test_reject_custody_mismatch_to_input_csv_or_manifest(self):
        src = self.fixture()
        orig = json.loads(src[2].read_text())
        for key in ("normalized_csv_sha256", "normalized_manifest_sha256"):
            bad = dict(orig)
            bad[key] = "0"*64
            src[2].write_text(json.dumps(bad))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "custody mismatch"):
                self.run_study(src)
        src[2].write_text(json.dumps(orig))

    def test_reject_wrong_custody_indices_status_or_archive_count(self):
        src = self.fixture()
        orig = json.loads(src[2].read_text())
        for field, wrong in (
            ("first_bar_index", 25), ("candles", 23),
            ("origin_authenticity", "VERIFIED_BY_BINANCE"),
        ):
            bad = json.loads(json.dumps(orig))
            bad["archives"][1][field] = wrong
            src[2].write_text(json.dumps(bad))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "custody archive"):
                self.run_study(src)
        bad = json.loads(json.dumps(orig))
        bad["archives"].pop()
        src[2].write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError, "exactly three"):
            self.run_study(src)

    def test_reject_custody_archive_fake_sha_syntax(self):
        src = self.fixture()
        custody = json.loads(src[2].read_text())
        custody["archives"][0]["zip_sha256"] = "not_sha"
        src[2].write_text(json.dumps(custody))
        with self.assertRaisesRegex(ValueError, "invalid: zip_sha256"):
            self.run_study(src)

    def test_local_sha_by_itself_is_not_origin_attestation(self):
        src = self.fixture()
        out = self.run_study(src)
        self.assertEqual(out["source_authenticity"], "UNVERIFIED_USER_DECLARATION")
        self.assertEqual(out["historical_availability_model"],
                         "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED")
        custody = json.loads(src[2].read_text())
        custody["archives"][0]["zip_sha256"] = "0"*64  # syntactically valid claim
        src[2].write_text(json.dumps(custody))
        altered = self.run_study(src)
        self.assertEqual(altered["zip_sha256_by_day"][0], "0"*64)
        self.assertEqual(altered["source_authenticity"], "UNVERIFIED_USER_DECLARATION")

    def test_reject_corrupt_or_duplicate_json_in_custody(self):
        src = self.fixture()
        src[2].write_text('{"a": 1, "a": 2}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.run_study(src)
        src[2].write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "custody JSON"):
            self.run_study(src)

    def test_reject_missing_custody_symlink(self):
        src = self.fixture()
        other = src[2].parent / "custody-alias.json"
        other.symlink_to(src[2])
        with self.assertRaisesRegex(ValueError, "nonsymlink"):
            research_local_spot_72h(src[0], src[1], other,
                                    expected_csv_sha256=src[3])

    def test_reject_missing_candle_but_rehashed_csv(self):
        src = self.fixture()
        rows = src[0].read_text().splitlines()
        src[0].write_text("\n".join(rows[:-1])+"\n", encoding="utf-8")
        new_sha = hashlib.sha256(src[0].read_bytes()).hexdigest()
        with self.assertRaises(ValueError):
            research_local_spot_72h(src[0], src[1], src[2], expected_csv_sha256=new_sha)

    def test_no_modification_to_source_files(self):
        src = self.fixture()
        original = (src[0].read_bytes(), src[1].read_bytes(), src[2].read_bytes())
        self.run_study(src)
        self.assertEqual(original, (src[0].read_bytes(), src[1].read_bytes(),
                                    src[2].read_bytes()))


if __name__ == "__main__":
    unittest.main()
