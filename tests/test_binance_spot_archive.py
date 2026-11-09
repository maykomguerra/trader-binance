"""TB-005-G: adversarial local Binance-style ZIP + sidecar conversion tests.

No download, no broker, no SDK, no actual source authentication.
Fixtures follow public Spot klines documentation; tests are NOT market evidence.
"""
import csv
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from trader_binance.binance_spot_archive import (
    convert_binance_spot_zip, write_converted_local,
)
from trader_binance.local_spot_csv import load_local_spot_csv, ASSUMPTION
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.holdout_research import DeclaredStress, HoldoutPlan
from trader_binance.replay import ReplayStatus, query_historical
from trader_binance.strategy_research import AlignmentResearchPolicy, evaluate_alignment_research


def native_rows(start, count, seconds, *, unit, price_base=100):
    epoch = int((start - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds())
    scale = 1_000_000 if unit == "us" else 1000
    rows = []
    for i in range(count):
        price = str(price_base + i)
        opening = str(epoch * scale + i * seconds * scale)
        closing = str(epoch * scale + (i + 1) * seconds * scale - 1)
        rows.append((
            opening, price, price, price, price,
            "0.12345678", closing, "12.34567890",
            "10", "0.04300000", "4.00100000", "0",
        ))
    return rows


def native_csv(rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def zip_bytes(name, csvdata, *, extra=None, member_name=None):
    out = io.BytesIO()
    with ZipFile(out, mode="w", compression=ZIP_DEFLATED) as z:
        z.writestr(member_name or name.replace(".zip", ".csv"), csvdata)
        if extra is not None:
            z.writestr("extra.txt", extra)
    return out.getvalue()


class PublicSpotArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.start = datetime(2025, 1, 2, tzinfo=timezone.utc)
        self.name = "BTCUSDT-1h-2025-01-02.zip"
        self.rows = native_rows(self.start, 24, 3600, unit="us")

    def fixture(self, *, data=None, name=None, zip_data=None,
                sidecar=None, member_name=None, extra=None):
        name = self.name if name is None else name
        raw = zip_bytes(name, native_csv(self.rows) if data is None else data,
                        member_name=member_name, extra=extra) if zip_data is None else zip_data
        path = self.folder / name
        path.write_bytes(raw)
        check = self.folder / (name + ".CHECKSUM")
        check.write_bytes((
            (hashlib.sha256(raw).hexdigest() + "  " + name + "\n").encode("ascii")
            if sidecar is None else sidecar
        ))
        return path, check

    def convert(self, **kwargs):
        z, check = self.fixture(**kwargs)
        return convert_binance_spot_zip(
            z, check, base_asset="BTC", quote_asset="USDT",
            obtained_at_utc="2025-01-04T00:00:00Z",
        )

    def test_2025_spot_microseconds_to_utc_decimal_and_tb005f(self):
        report = self.convert()
        self.assertEqual(report.admitted.candles_count, 24)
        self.assertEqual(report.admitted.historical_window.start, self.start)
        self.assertEqual(report.admitted.historical_window.end,
                         self.start + timedelta(days=1))
        self.assertEqual(report.admitted.evidence[1].candle.close, Decimal("101"))
        self.assertEqual(report.admitted.evidence[1].candle.base_volume,
                         Decimal("0.12345678"))
        self.assertEqual(report.admitted.evidence[1].candle.quote_volume,
                         Decimal("12.34567890"))
        self.assertEqual(report.admitted.evidence[0].candle.source, "LOCAL_CSV_UNVERIFIED")
        self.assertEqual(query_historical(
            report.admitted.evidence, report.admitted.historical_window
        ).status, ReplayStatus.SATISFIED)

    def test_checksums_have_no_independent_source_authenticity(self):
        report = self.convert()
        self.assertEqual(report.local_checksum_status, "MATCHED_SUPPLIED_LOCAL_SIDECAR")
        self.assertEqual(report.authenticity, "UNVERIFIED_SIDECAR_ORIGIN")
        self.assertEqual(report.admitted.provenance.origin_authenticity,
                         "UNVERIFIED_USER_DECLARATION")
        self.assertEqual(report.admitted.provenance.availability_assumption,
                         ASSUMPTION)
        self.assertEqual(json.loads(report.manifest_json)["declared_provider"],
                         "BINANCE_PUBLIC_ARCHIVE_CLAIM_UNVERIFIED")
        self.assertEqual(hashlib.sha256(report.normalized_csv).hexdigest(),
                         json.loads(report.manifest_json)["csv_sha256"])

    def test_2024_milliseconds_and_inclusive_end(self):
        date = datetime(2024, 12, 31, tzinfo=timezone.utc)
        name = "BTCUSDT-1h-2024-12-31.zip"
        z, c = self.fixture(
            name=name,
            data=native_csv(native_rows(date, 24, 3600, unit="ms")),
        )
        report = convert_binance_spot_zip(
            z, c, base_asset="BTC", quote_asset="USDT",
            obtained_at_utc="2025-01-02T00:00:00Z",
        )
        self.assertEqual(report.admitted.candles_count, 24)
        self.assertEqual(report.admitted.historical_window.start, date)

    def test_monthly_leap_year_february_1d_29_bars(self):
        start = datetime(2024, 2, 1, tzinfo=timezone.utc)
        name = "BTCUSDT-1d-2024-02.zip"
        z, c = self.fixture(
            name=name, data=native_csv(native_rows(start, 29, 86400, unit="ms")),
        )
        report = convert_binance_spot_zip(
            z, c, base_asset="BTC", quote_asset="USDT",
            obtained_at_utc="2024-03-04T00:00:00Z",
        )
        self.assertEqual(report.admitted.candles_count, 29)
        self.assertEqual(report.admitted.historical_window.end,
                         datetime(2024, 3, 1, tzinfo=timezone.utc))

    def test_2025_monthly_hourly_micros(self):
        start = datetime(2025, 2, 1, tzinfo=timezone.utc)
        z, c = self.fixture(
            name="BTCUSDT-1h-2025-02.zip",
            data=native_csv(native_rows(start, 28*24, 3600, unit="us")),
        )
        report = convert_binance_spot_zip(
            z, c, base_asset="BTC", quote_asset="USDT",
            obtained_at_utc="2025-03-02T00:00:00Z",
        )
        self.assertEqual(report.admitted.candles_count, 672)

    def test_daily_1m_can_admit_1440_rows(self):
        start = self.start
        z, c = self.fixture(
            name="BTCUSDT-1m-2025-01-02.zip",
            data=native_csv(native_rows(start, 1440, 60, unit="us")),
        )
        report = convert_binance_spot_zip(
            z, c, base_asset="BTC", quote_asset="USDT",
            obtained_at_utc="2025-01-04T00:00:00Z",
        )
        self.assertEqual(report.admitted.candles_count, 1440)

    def test_2025_millisecond_open_times_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "timestamps"):
            self.convert(data=native_csv(native_rows(self.start, 24, 3600, unit="ms")))

    def test_2024_microsecond_open_times_fail_closed(self):
        start = datetime(2024, 12, 31, tzinfo=timezone.utc)
        z, c = self.fixture(name="BTCUSDT-1h-2024-12-31.zip",
            data=native_csv(native_rows(start, 24, 3600, unit="us")))
        with self.assertRaisesRegex(ValueError, "timestamps"):
            convert_binance_spot_zip(z, c, base_asset="BTC",
                quote_asset="USDT", obtained_at_utc="2025-01-02T00:00:00Z")

    def test_corrupt_local_zip_checksum_rejected(self):
        z, c = self.fixture()
        z.write_bytes(z.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            convert_binance_spot_zip(z, c, base_asset="BTC", quote_asset="USDT",
                                     obtained_at_utc="2025-01-04T00:00:00Z")

    def test_sidecar_modified_together_with_zip_is_not_authenticated(self):
        changed = list(self.rows)
        row = list(changed[2])
        row[1:5] = ["999", "999", "999", "999"]
        changed[2] = tuple(row)
        report = self.convert(data=native_csv(changed))
        self.assertEqual(report.admitted.evidence[2].candle.close, Decimal(999))
        self.assertEqual(report.authenticity, "UNVERIFIED_SIDECAR_ORIGIN")

    def test_wrong_filename_or_digest_sidecar_rejected(self):
        cases = [
            b"0"*64 + b"  BTCUSDT-1h-2025-01-02.zip\n",
            b"0"*64 + b"  wrong.zip\n",
            b"this is not a checksum\n",
            b"0"*64 + b"  BTCUSDT-1h-2025-01-02.zip\n" +
                b"0"*64 + b"  BTCUSDT-1h-2025-01-02.zip\n",
        ]
        for sidecar in cases:
            with self.subTest(sidecar=sidecar[:35]), self.assertRaises(ValueError):
                self.convert(sidecar=sidecar)

    def test_reject_zip_with_extra_member(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.convert(extra=b"extra")

    def test_reject_zip_wrong_csv_member_name_or_path_traversal(self):
        for name in ("../BTCUSDT-1h-2025-01-02.csv", "nested/BTCUSDT-1h-2025-01-02.csv",
                     "ETHUSDT-1h-2025-01-02.csv"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "unsafe ZIP"):
                self.convert(member_name=name)

    def test_reject_symlink_zip_member(self):
        output = io.BytesIO()
        with ZipFile(output, "w") as archive:
            member = ZipInfo("BTCUSDT-1h-2025-01-02.csv")
            member.create_system = 3
            member.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(member, native_csv(self.rows))
        with self.assertRaisesRegex(ValueError, "unsafe ZIP"):
            self.convert(zip_data=output.getvalue())

    def test_reject_zip_bomb_metadata_before_decompression(self):
        with self.assertRaisesRegex(ValueError, "unsafe ZIP"):
            self.convert(data=b"x" * 2_000_001)

    def test_reject_corrupted_zip_even_with_matching_sidecar(self):
        with self.assertRaisesRegex(ValueError, "ZIP"):
            self.convert(zip_data=b"not a ZIP file")

    def test_reject_unsupported_symbols_or_nonspot_archive_names(self):
        bad_names = (
            "BTCUSDT-1mo-2025-01.zip",
            "BTCUSDT-1s-2025-01-02.zip",
            "BTCUSDT-1w-2025-01-02.zip",
            "BTCUSDT-1h-2025-13-02.zip",
            "BTCUSDT-1h-2025-01-00.zip",
            "BTCUSDT-1h-2025-01-02.csv",
        )
        for name in bad_names:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.convert(name=name)

    def test_wrong_base_quote_cannot_relabel_archive(self):
        z, c = self.fixture()
        with self.assertRaisesRegex(ValueError, "symbol"):
            convert_binance_spot_zip(z, c, base_asset="ETH", quote_asset="USDT",
                obtained_at_utc="2025-01-04T00:00:00Z")

    def test_invalid_obtained_time_and_future_archive_cutoff(self):
        z, c = self.fixture()
        for obtained in ("2025-01-02T12:00:00Z", "2025-01-04T00:00:00+00:00",
                         "not a date"):
            with self.subTest(obtained=obtained), self.assertRaises(ValueError):
                convert_binance_spot_zip(z, c, base_asset="BTC", quote_asset="USDT",
                                         obtained_at_utc=obtained)

    def test_reject_incomplete_native_period_no_silent_padding(self):
        with self.assertRaisesRegex(ValueError, "complete"):
            self.convert(data=native_csv(self.rows[:23]))

    def test_reject_extra_native_rows(self):
        with self.assertRaisesRegex(ValueError, "coverage"):
            self.convert(data=native_csv(self.rows + [self.rows[-1]]))

    def test_gap_duplicate_or_out_of_order_rows_rejected(self):
        cases = [self.rows[:4] + self.rows[5:],
                 self.rows[:3] + [self.rows[2]] + self.rows[4:],
                 self.rows[1:2] + self.rows[:1] + self.rows[2:]]
        for case in cases:
            with self.subTest(first=case[0][0]), self.assertRaises(ValueError):
                self.convert(data=native_csv(case))

    def test_inclusive_close_timestamp_wrong_microsecond_rejected(self):
        edited = list(self.rows)
        row = list(edited[1])
        row[6] = str(int(row[6]) + 1)
        edited[1] = tuple(row)
        with self.assertRaisesRegex(ValueError, "closing timestamp"):
            self.convert(data=native_csv(edited))

    def test_reject_native_header_and_invalid_fields(self):
        bad = [
            [("Open Time", "Open", "High")]+self.rows[1:],
            self.rows[:3]+[("bad",)]+self.rows[4:],
        ]
        for case in bad:
            with self.assertRaises(ValueError):
                self.convert(data=native_csv(case))

    def test_reject_scientific_prices_negative_volume_or_inconsistent_bounds(self):
        for index, value in ((1, "1e2"), (5, "-1"), (2, "99")):
            rows = list(self.rows)
            r = list(rows[0])
            r[index] = value
            rows[0] = tuple(r)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.convert(data=native_csv(rows))

    def test_reject_trade_count_and_taker_volume_invalid(self):
        for index, value in ((8, "-1"), (9, "2"), (10, "13"), (11, "1")):
            rows = list(self.rows)
            r = list(rows[0])
            r[index] = value
            rows[0] = tuple(r)
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.convert(data=native_csv(rows))

    def test_reject_trailing_row_or_empty_line(self):
        with self.assertRaises(ValueError):
            self.convert(data=native_csv(self.rows)+b"\n")

    def test_reject_monthly_1m_beyond_limit_not_truncate(self):
        z, c = self.fixture(name="BTCUSDT-1m-2025-01.zip")
        with self.assertRaisesRegex(ValueError, "budget"):
            convert_binance_spot_zip(z, c, base_asset="BTC", quote_asset="USDT",
                obtained_at_utc="2025-02-03T00:00:00Z")

    def test_write_explicit_outputs_and_existing_tb005f_reload(self):
        report = self.convert()
        csv_path = self.folder / "accepted.csv"
        manifest_path = self.folder / "accepted.json"
        write_converted_local(report, csv_path, manifest_path)
        self.assertEqual(csv_path.read_bytes(), report.normalized_csv)
        self.assertEqual(manifest_path.read_bytes(), report.manifest_json)
        self.assertEqual(load_local_spot_csv(csv_path, manifest_path), report.admitted)
        with self.assertRaisesRegex(ValueError, "overwrite"):
            write_converted_local(report, csv_path, manifest_path)

    def test_missing_output_parent_causes_no_partial_files(self):
        report = self.convert()
        first = self.folder / "first.csv"
        second = self.folder / "missing" / "manifest.json"
        with self.assertRaises(OSError):
            write_converted_local(report, first, second)
        self.assertFalse(first.exists())

    def test_explicit_paths_only_and_no_input_file_mutation(self):
        z, c = self.fixture()
        before = z.read_bytes(), c.read_bytes()
        convert_binance_spot_zip(z, c, base_asset="BTC", quote_asset="USDT",
                                 obtained_at_utc="2025-01-04T00:00:00Z")
        self.assertEqual(before, (z.read_bytes(), c.read_bytes()))
        with self.assertRaises(ValueError):
            convert_binance_spot_zip(str(z), c, base_asset="BTC",
                quote_asset="USDT", obtained_at_utc="2025-01-04T00:00:00Z")

    def test_reversed_source_file_symlink_rejected(self):
        z, c = self.fixture()
        bad = self.folder / "backup.zip"
        bad.symlink_to(z)
        with self.assertRaises(ValueError):
            convert_binance_spot_zip(bad, c, base_asset="BTC",
                quote_asset="USDT", obtained_at_utc="2025-01-04T00:00:00Z")

    def test_snapshot_is_deterministic_and_immutable(self):
        a = self.convert()
        b = self.convert()
        self.assertEqual(a, b)
        with self.assertRaises(FrozenInstanceError):
            a.authenticity = "VERIFIED"  # type: ignore[misc]

    def test_integrates_with_existing_causal_strategy_research(self):
        result = self.convert()
        policy = AlignmentResearchPolicy(3, 4, Decimal("1"))
        comparison = evaluate_alignment_research(
            result.admitted.evidence, result.admitted.historical_window,
            policy, initial_quote_cash=Decimal("200"),
            costs=CostAssumptions(Decimal("10"), Decimal("5")),
        )
        self.assertIs(comparison.status, SimulationStatus.COMPLETE)


if __name__ == "__main__":
    unittest.main()
