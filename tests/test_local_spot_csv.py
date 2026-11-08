"""TB-005-F: hostile local CSV/manifest admission, replay, and research integration.

Only tempfile synthetic fixtures; never a network call or finance API.
Adapt data-quality/fingerprint failure cases from CODEX Trader by using the
existing Trader Binance Spot Decimal/UTC model and TB-005-A replay.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from trader_binance.holdout_research import DeclaredStress, HoldoutPlan
from trader_binance.local_spot_csv import (
    ASSUMPTION, COLUMNS, SCHEMA, load_local_spot_csv,
)
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.replay import HistoricalWindow, ReplayStatus, query_historical
from trader_binance.strategy_research import AlignmentResearchPolicy
from trader_binance.walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward

D = Decimal
ORIGIN = datetime(2026, 11, 8, 23, 54, tzinfo=timezone.utc)
CLOSES = ("100", "110", "120", "130")


def rows(closes=CLOSES):
    result = []
    for i, close in enumerate(closes):
        time = (ORIGIN + i * timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        result.append((time, close, close, close, close, "0.123456789", "12.34567890"))
    return result


def csv_bytes(data=None):
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    writer.writerows(rows() if data is None else data)
    return out.getvalue().encode("utf-8")


def manifest(data: bytes, count=4, *, start=ORIGIN):
    end = start + count * timedelta(minutes=1)
    return {
        "format_version": SCHEMA,
        "venue": "BINANCE",
        "symbol": "BTCUSDT",
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "timeframe_seconds": 60,
        "start_utc": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end_utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "row_count": count,
        "csv_sha256": hashlib.sha256(data).hexdigest(),
        "declared_provider": "USER_CLAIMS_EXTERNAL_ARCHIVE",
        "acquisition_reference": "No independent attestation; local example",
        "declared_obtained_at_utc": "2026-11-10T00:00:00Z",
        "availability_model": ASSUMPTION,
    }


def write_files(directory: Path, data=None, changes=None, *, count=4):
    raw = csv_bytes() if data is None else data
    info = manifest(raw, count)
    if changes is not None:
        info.update(changes)
    csv_path = directory / "candles.csv"
    manifest_path = directory / "manifest.json"
    csv_path.write_bytes(raw)
    manifest_path.write_text(json.dumps(info, sort_keys=True), encoding="utf-8")
    return csv_path, manifest_path


class LocalSpotCsvTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def sample(self, data=None, changes=None, *, count=4):
        paths = write_files(self.root, data=data, changes=changes, count=count)
        return load_local_spot_csv(*paths)

    def test_valid_local_csv_feeds_existing_replay(self):
        value = self.sample()
        self.assertEqual(value.candles_count, 4)
        self.assertEqual(value.historical_window.expected_slots, 4)
        self.assertEqual(query_historical(value.evidence, value.historical_window).status,
                         ReplayStatus.SATISFIED)
        self.assertEqual(value.evidence[1].candle.close, D("110"))
        self.assertEqual(value.evidence[0].candle.base_volume, D("0.123456789"))
        self.assertEqual(value.evidence[0].candle.quote_volume, D("12.34567890"))

    def test_provenance_is_declared_but_not_authenticated(self):
        value = self.sample()
        self.assertEqual(value.provenance.origin_authenticity, "UNVERIFIED_USER_DECLARATION")
        self.assertEqual(value.provenance.availability_assumption, ASSUMPTION)
        self.assertEqual(value.provenance.declared_provider, "USER_CLAIMS_EXTERNAL_ARCHIVE")
        self.assertEqual(value.provenance.sha256_checked,
                         hashlib.sha256(csv_bytes()).hexdigest())
        self.assertNotEqual(value.provenance.sha256_checked, "0" * 64)

    def test_mutating_both_csv_and_manifest_does_not_claim_authenticity(self):
        modified = list(rows())
        modified[1] = tuple(["2026-11-08T23:55:00Z"] + ["111"] * 4 +
                            ["0.123456789", "12.34567890"])
        result = self.sample(csv_bytes(modified))
        self.assertEqual(result.evidence[1].candle.close, D("111"))
        self.assertEqual(result.provenance.origin_authenticity, "UNVERIFIED_USER_DECLARATION")

    def test_sha_mismatch_fails_before_data_projection(self):
        csv_path, manifest_path = write_files(self.root)
        csv_path.write_bytes(csv_path.read_bytes() + b"x")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            load_local_spot_csv(csv_path, manifest_path)

    def test_bad_sha_syntax_and_unknown_version_rejected(self):
        for changes in ({"csv_sha256": "FF" * 32}, {"csv_sha256": 24},
                        {"format_version": "TB-SPOT-CSV/v2"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.sample(changes=changes)

    def test_rows_are_canonical_decimal_never_float_or_exponent(self):
        for invalid in ("1e2", "+100", "-1", "NaN", "Infinity", " 100",
                        "0100", ".5", "1.", "", "1_000"):
            modified = list(rows())
            modified[2] = (modified[2][0], invalid, *modified[2][2:])
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                self.sample(csv_bytes(modified))

    def test_reject_bad_ohlc_and_negative_volume(self):
        variants = [
            ("110", "110", "120", "110", "0.1", "1"),
            ("110", "100", "110", "110", "0.1", "1"),
            ("110", "110", "110", "110", "-1", "1"),
        ]
        for numbers in variants:
            modified = list(rows())
            modified[1] = (modified[1][0], *numbers)
            with self.subTest(numbers=numbers), self.assertRaises(ValueError):
                self.sample(csv_bytes(modified))

    def test_optional_quote_volume_can_be_empty(self):
        modified = list(rows())
        modified[1] = (*modified[1][:6], "")
        result = self.sample(csv_bytes(modified))
        self.assertIsNone(result.evidence[1].candle.quote_volume)

    def test_noncanonical_or_wrong_header_rejected(self):
        valid = csv_bytes()
        for changed in (valid.replace(b"open_time_utc", b"timestamp", 1),
                        b"\xef\xbb\xbf" + valid,
                        valid.replace(b"quote_volume", b"quoteVolume", 1)):
            with self.subTest(data=changed[:40]), self.assertRaisesRegex(ValueError, "header"):
                self.sample(changed)

    def test_out_of_order_repeated_and_missing_slots_rejected(self):
        sample = list(rows())
        variants = [
            sample[1:2] + sample[:1] + sample[2:],
            sample[:2] + sample[1:2] + sample[3:],
            sample[:1] + sample[2:],
        ]
        for index, data in enumerate(variants):
            with self.subTest(case=index), self.assertRaises(ValueError):
                self.sample(csv_bytes(data))

    def test_extra_row_and_missing_row_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "more rows"):
            self.sample(csv_bytes(rows() + [rows()[-1]]))
        with self.assertRaisesRegex(ValueError, "row count"):
            self.sample(csv_bytes(rows()[:3]))

    def test_csv_wrong_column_count_or_blank_rows_rejected(self):
        a = csv_bytes()
        for bad in (a + b"\n", a + b"bad,entry\n"):
            with self.assertRaises(ValueError):
                self.sample(bad)

    def test_reject_malformed_utf8_and_nul(self):
        original = csv_bytes()
        for bad in (original + b"\xff", original.replace(b"110", b"\x00", 1)):
            with self.assertRaisesRegex(ValueError, "UTF-8|NUL"):
                self.sample(bad)

    def test_manifest_duplicate_key_rejected(self):
        a, b = write_files(self.root)
        text = b.read_text()
        b.write_text(text[:-1] + ',"row_count":4}')
        with self.assertRaisesRegex(ValueError, "duplicate"):
            load_local_spot_csv(a, b)

    def test_manifest_unknown_or_missing_fields_rejected(self):
        a, b = write_files(self.root)
        info = json.loads(b.read_text())
        del info["declared_provider"]
        b.write_text(json.dumps(info))
        with self.assertRaisesRegex(ValueError, "fields"):
            load_local_spot_csv(a, b)
        info["declared_provider"] = "KNOWN"
        info["unexpected"] = "extra"
        b.write_text(json.dumps(info))
        with self.assertRaisesRegex(ValueError, "fields"):
            load_local_spot_csv(a, b)

    def test_manifest_time_range_count_and_timezone_rejected(self):
        for change in (
            {"start_utc": "2026-11-08T23:54:00+00:00"},
            {"start_utc": "2026-11-08T23:54:30Z"},
            {"end_utc": "2026-11-08T23:59:00Z"},
            {"declared_obtained_at_utc": "2026-11-08T23:50:00Z"},
            {"row_count": 0}, {"row_count": True},
            {"timeframe_seconds": 0}, {"timeframe_seconds": 60.0},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.sample(changes=change)

    def test_must_explicitly_accept_hypothetical_close_availability(self):
        for value in ("REAL_BINANCE", "", "OBSERVED", None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "assumption"):
                self.sample(changes={"availability_model": value})

    def test_invalid_pair_or_source_claim_is_rejected(self):
        for change in (
            {"symbol": "ETHUSDT"},
            {"venue": "binance"},
            {"declared_provider": ""},
            {"declared_provider": "NUL\x00invalid"},
            {"acquisition_reference": " "},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.sample(changes=change)

    def test_cannot_read_same_file_or_untrusted_paths(self):
        a, b = write_files(self.root)
        with self.assertRaises(ValueError):
            load_local_spot_csv(a, a)
        with self.assertRaises(ValueError):
            load_local_spot_csv(str(a), b)
        with self.assertRaises(ValueError):
            load_local_spot_csv(a, str(b))

    def test_reject_symlinks_and_missing_files(self):
        a, b = write_files(self.root)
        symlink = self.root / "indirect.csv"
        symlink.symlink_to(a)
        with self.assertRaisesRegex(ValueError, "nonsymlink"):
            load_local_spot_csv(symlink, b)
        a.unlink()
        with self.assertRaisesRegex(ValueError, "nonsymlink"):
            load_local_spot_csv(a, b)

    def test_reject_oversize_manifest_and_csv(self):
        a, b = write_files(self.root)
        b.write_bytes(b"x" * 8193)
        with self.assertRaisesRegex(ValueError, "size"):
            load_local_spot_csv(a, b)
        write_files(self.root)
        a.write_bytes(b"x" * 2_000_001)
        with self.assertRaisesRegex(ValueError, "size"):
            load_local_spot_csv(a, b)

    def test_reproducible_identifiers_and_evidence(self):
        first = self.sample()
        second = self.sample()
        self.assertEqual(first, second)
        self.assertEqual(len({x.candle.source_event_id for x in first.evidence}), 4)
        self.assertTrue(all(x.candle.source == "LOCAL_CSV_UNVERIFIED" for x in first.evidence))

    def test_asof_before_historical_close_does_not_admit_later_rows(self):
        imported = self.sample()
        cut = replace(imported.historical_window,
                      as_of=ORIGIN + timedelta(minutes=2))
        self.assertIs(query_historical(imported.evidence, cut).status,
                      ReplayStatus.INSUFFICIENT)

    def test_import_does_not_modify_source_files(self):
        a, b = write_files(self.root)
        before = (a.read_bytes(), b.read_bytes())
        load_local_spot_csv(a, b)
        self.assertEqual((a.read_bytes(), b.read_bytes()), before)

    def test_48_local_rows_feed_existing_walk_forward_without_adapter(self):
        prices = (
            "100", "100", "100", "102", "106", "110", "108", "101", "95", "96", "102", "110",
            "110", "108", "105", "99", "95", "100", "108", "112", "105", "98", "95", "101",
            "101", "110", "115", "120", "115", "108", "100", "93", "95", "105", "110", "112",
            "112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112",
        )
        data = csv_bytes(rows(prices))
        imported = self.sample(data, {"row_count": 48,
                                      "end_utc": "2026-11-09T00:42:00Z"}, count=48)
        candidates = (
            AlignmentResearchPolicy(3, 4, D("1")),
            AlignmentResearchPolicy(2, 5, D("1")),
        )
        plan = RollingWalkForwardPlan(
            HoldoutPlan(
                12, 12, candidates, D("200"), CostAssumptions(D("10"), D("5")),
                (DeclaredStress("severe", CostAssumptions(D("40"), D("35"))),),
            ), 3,
        )
        assessment = evaluate_rolling_walk_forward(
            imported.evidence, imported.historical_window, plan
        )
        self.assertIs(assessment.status, SimulationStatus.COMPLETE)
        self.assertEqual(len(assessment.folds), 3)
        self.assertEqual(imported.provenance.origin_authenticity, "UNVERIFIED_USER_DECLARATION")


if __name__ == "__main__":
    unittest.main()
