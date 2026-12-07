"""TB-010-A: public data collector and readers (1h Spot, funding, metrics).

No network: a fake in-memory host serves GENERATED files in the public layout.
Not market data, not performance evidence.
"""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
from pathlib import Path
import shutil
import unittest
import uuid
from zipfile import ZIP_DEFLATED, ZipFile

from trader_binance.tb010_public_data import (
    ARCHIVE_ROOT, ArchiveNotFound, PublicFile, collect_public_files, parse_funding,
    UM_KLINE_HEADER, parse_hourly, parse_metrics, parse_um_hourly, plan_public_files,
    select_liquid_symbol_months,
)

UTC = timezone.utc
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
CLOCK = lambda: datetime(2026, 12, 6, 12, tzinfo=UTC)  # noqa: E731
H = 3_600_000


def ms(*args) -> int:
    return int((datetime(*args, tzinfo=UTC) - EPOCH).total_seconds() * 1000)


def zipped(name: str, text: str) -> bytes:
    out = io.BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(name[:-4] + ".csv", text)
    return out.getvalue()


def hourly_csv(year: int, month: int, hours: int, *, start_hour: int = 0, truncate_last=False) -> str:
    base = ms(year, month, 1) + start_hour * H
    lines = []
    for i in range(hours):
        o = base + i * H
        close = o + H - 1 if not (truncate_last and i == hours - 1) else o + H // 2
        p = 100 + i % 7
        lines.append(f"{o},{p},{p + 2},{p - 1},{p + 1},10.5,{close},1050.0,42,6.0,600.0,0")
    return "\n".join(lines) + "\n"


class FakeHost:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.calls: list[str] = []

    def add(self, item: PublicFile, text: str, *, bad_sum=False):
        raw = zipped(item.zip_name, text)
        digest = hashlib.sha256(raw if not bad_sum else b"x").hexdigest()
        self.files[item.zip_url] = raw
        self.files[item.checksum_url] = f"{digest}  {item.zip_name}\n".encode()

    def __call__(self, url: str, limit: int) -> bytes:
        self.calls.append(url)
        if url not in self.files:
            raise ArchiveNotFound(f"HTTP 404 for {url}")
        return self.files[url]


class Base(unittest.TestCase):
    def setUp(self):
        self.root = Path.cwd() / f".tb010-test-{uuid.uuid4().hex}"
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)


class PlanningTest(unittest.TestCase):
    def test_urls_follow_public_layout(self):
        h = plan_public_files("spot_1h", "BTCUSDT", "2024-11", "2024-12")
        self.assertEqual(len(h), 2)
        self.assertEqual(h[0].zip_url, ARCHIVE_ROOT
                         + "spot/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2024-11.zip")
        f = plan_public_files("um_funding", "ETHUSDT", "2024-01", "2024-01")[0]
        self.assertEqual(f.zip_url, ARCHIVE_ROOT
                         + "futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2024-01.zip")
        m = plan_public_files("um_metrics", "BTCUSDT", "2024-02", "2024-02")
        self.assertEqual(len(m), 29)
        self.assertTrue(m[0].zip_url.endswith("futures/um/daily/metrics/BTCUSDT/"
                                              "BTCUSDT-metrics-2024-02-01.zip"))

    def test_sealed_judge_period_is_refused(self):
        for kind in ("spot_1h", "um_funding", "um_metrics"):
            with self.assertRaisesRegex(ValueError, "SEALED"):
                plan_public_files(kind, "BTCUSDT", "2024-12", "2025-01")

    def test_bad_input_refused(self):
        with self.assertRaises(ValueError):
            plan_public_files("um_klines", "BTCUSDT", "2024-01", "2024-01")
        with self.assertRaises(ValueError):
            plan_public_files("spot_1h", "btcusdt", "2024-01", "2024-01")


class CollectorTest(Base):
    def test_downloads_verifies_resumes_and_records_missing(self):
        host = FakeHost()
        hourly = plan_public_files("spot_1h", "NEWUSDT", "2024-02", "2024-02")[0]
        host.add(hourly, hourly_csv(2024, 2, 30, start_hour=100))  # listed mid-month
        funding = plan_public_files("um_funding", "NEWUSDT", "2024-02", "2024-02")[0]
        host.add(funding, "calc_time,funding_interval_hours,last_funding_rate\n"
                          f"{ms(2024, 2, 5)},8,-0.00012000\n{ms(2024, 2, 5, 8)},8,0.0001\n")
        missing = plan_public_files("um_funding", "NEWUSDT", "2024-01", "2024-01")[0]
        got = collect_public_files((missing, hourly, funding), self.root, host, clock=CLOCK)
        self.assertEqual([r.status for r in got],
                         ["MISSING_UPSTREAM", "DOWNLOADED_VERIFIED", "DOWNLOADED_VERIFIED"])
        self.assertEqual((got[1].records, got[2].records), (30, 2))
        calls = len(host.calls)
        again = collect_public_files((hourly, funding), self.root, host, clock=CLOCK)
        self.assertEqual({r.status for r in again}, {"ALREADY_PRESENT_REVERIFIED"})
        self.assertEqual(len(host.calls), calls)
        receipt = (self.root / "um_funding" / "NEWUSDT" / (funding.zip_name + ".receipt.json"))
        self.assertIn("INFORMATION_ONLY_NO_FUTURES_TRADING", receipt.read_text())

    def test_checksum_mismatch_stops_and_leaves_nothing(self):
        host = FakeHost()
        item = plan_public_files("spot_1h", "BTCUSDT", "2024-03", "2024-03")[0]
        host.add(item, hourly_csv(2024, 3, 5), bad_sum=True)
        with self.assertRaisesRegex(ValueError, "mismatch"):
            collect_public_files((item,), self.root, host, clock=CLOCK)
        self.assertFalse((self.root / "spot_1h" / "BTCUSDT" / item.zip_name).exists())

    def test_tampered_local_file_is_refused_on_resume(self):
        host = FakeHost()
        item = plan_public_files("spot_1h", "BTCUSDT", "2024-03", "2024-03")[0]
        host.add(item, hourly_csv(2024, 3, 5))
        collect_public_files((item,), self.root, host, clock=CLOCK)
        path = self.root / "spot_1h" / "BTCUSDT" / item.zip_name
        path.write_bytes(zipped(item.zip_name, hourly_csv(2024, 3, 6)))
        with self.assertRaisesRegex(ValueError, "receipt"):
            collect_public_files((item,), self.root, host, clock=CLOCK)


class ReaderTest(Base):
    def write(self, item: PublicFile, text: str) -> tuple[Path, Path]:
        self.root.mkdir(exist_ok=True)
        raw = zipped(item.zip_name, text)
        z = self.root / item.zip_name
        z.write_bytes(raw)
        s = self.root / (item.zip_name + ".CHECKSUM")
        s.write_text(f"{hashlib.sha256(raw).hexdigest()}  {item.zip_name}\n")
        return z, s

    def test_hourly_keeps_taker_flow_and_point_in_time_availability(self):
        item = PublicFile("spot_1h", "BTCUSDT", "2024-03")
        bars, dropped = parse_hourly(item, *self.write(item, hourly_csv(2024, 3, 3)))
        self.assertEqual(dropped, {})
        self.assertEqual(bars[0].available_ms, bars[0].open_ms + H)
        self.assertEqual(bars[0].taker_buy_quote, Decimal("600.0"))
        self.assertEqual(bars[0].trades, 42)

    def test_hourly_truncated_last_candle_dropped(self):
        item = PublicFile("spot_1h", "OLDUSDT", "2024-03")
        bars, dropped = parse_hourly(item, *self.write(
            item, hourly_csv(2024, 3, 4, truncate_last=True)))
        self.assertEqual((len(bars), dropped), (3, {"TRUNCATED_CANDLE": 1}))

    def test_hourly_maintenance_row_dropped(self):
        # Format of AAVEUSDT-1h-2020-12 line 495 (2020-12-21 maintenance).
        item = PublicFile("spot_1h", "AAVEUSDT", "2020-12")
        rows = hourly_csv(2020, 12, 3).splitlines()
        o = ms(2020, 12, 1) + 3 * H
        ghost = f"{o},79.81,79.81,79.81,79.81,0.00000000,{o - 754773},0.00000000,0,0.0,0.0,0"
        bars, dropped = parse_hourly(item, *self.write(item, "\n".join(rows + [ghost]) + "\n"))
        self.assertEqual((len(bars), dropped), (3, {"ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN": 1}))
        traded = ghost.replace(",0,0.0,0.0,0", ",5,0.0,0.0,0")
        with self.assertRaisesRegex(ValueError, "grid"):
            parse_hourly(item, *self.write(item, "\n".join(rows + [traded]) + "\n"))

    def test_hourly_close_one_ms_past_hour_accepted(self):
        # Format of BTCUSDT-1h-2017-09 line 136.
        item = PublicFile("spot_1h", "BTCUSDT", "2017-09")
        o = ms(2017, 9, 1, 2)
        rows = hourly_csv(2017, 9, 2).splitlines()
        late = f"{o},4503.0,4619.47,4488.33,4619.43,43.8,{o + H},199660.7,441,29.5,134755.0,0"
        bars, dropped = parse_hourly(item, *self.write(item, "\n".join(rows + [late]) + "\n"))
        self.assertEqual((len(bars), dropped), (3, {}))
        self.assertEqual(bars[-1].available_ms, o + H + 1)  # close stamp + 1 ms

    def test_hourly_close_overrun_up_to_5s_accepted_beyond_refused(self):
        # Format of SANDUSDT-1h-2021-12 line 557 (+110 ms) and ZEC (+2,397 ms).
        item = PublicFile("spot_1h", "SANDUSDT", "2021-12")
        rows = hourly_csv(2021, 12, 2).splitlines()
        o = ms(2021, 12, 1, 2)
        for extra, ok in ((110, True), (2397, True), (5000, True), (5001, False)):
            late = f"{o},6.2486,6.3048,6.1732,6.2124,1604680.0,{o + H + extra},10020328.21,18632,769690.0,4804339.4,0"
            with self.subTest(extra=extra):
                files = self.write(item, "\n".join(rows + [late]) + "\n")
                if ok:
                    bars, dropped = parse_hourly(item, *files)
                    self.assertEqual((len(bars), dropped), (3, {}))
                    self.assertEqual(bars[-1].available_ms, o + H + extra + 1)
                else:
                    with self.assertRaisesRegex(ValueError, "grid"):
                        parse_hourly(item, *files)

    def test_hourly_off_grid_block_dropped_then_grid_resumes(self):
        # Format of BTCUSDT-1h-2018-02 lines 170-212 (after the exchange halt).
        item = PublicFile("spot_1h", "BTCUSDT", "2018-02")
        rows = hourly_csv(2018, 2, 2).splitlines()
        shift = 494789
        off = [f"{ms(2018, 2, 1, 3) + shift + i * H},7789.9,8390.0,7789.9,8180.5,1451.8,"
               f"{ms(2018, 2, 1, 3) + shift + (i + 1) * H - 1},12007146.5,10103,634.9,5240333.2,0"
               for i in range(2)]
        t = ms(2018, 2, 1, 5) + shift
        off.append(f"{t},8030.81,8101.21,7956.0,7976.74,1737.4,{t + 1906210},13914936.5,16506,844.9,6768566.4,0")
        back = ms(2018, 2, 1, 6)
        tail = f"{back},100,102,99,101,10.5,{back + H - 1},1050.0,42,6.0,600.0,0"
        bars, dropped = parse_hourly(item, *self.write(
            item, "\n".join(rows + off + [tail]) + "\n"))
        self.assertEqual((len(bars), dropped), (3, {"OFF_GRID_CANDLE": 3}))
        self.assertEqual(bars[-1].open_ms, back)

    def test_hourly_integrity_failures_refused(self):
        item = PublicFile("spot_1h", "BTCUSDT", "2024-03")
        rows = hourly_csv(2024, 3, 3).splitlines()
        for text in ("\n".join([rows[1], rows[0]]) + "\n",          # out of order
                     hourly_csv(2024, 4, 2),                         # outside month
                     rows[0].replace(",0", ",0,9") + "\n"):          # 13 columns
            with self.subTest(text=text[:30]):
                with self.assertRaises(ValueError):
                    parse_hourly(item, *self.write(item, text))

    def test_funding_signed_rate_with_or_without_header(self):
        item = PublicFile("um_funding", "BTCUSDT", "2024-03")
        body = f"{ms(2024, 3, 1)},8,-0.0003\n{ms(2024, 3, 1, 8)},8,0.0001\n"
        for text in (body, "calc_time,funding_interval_hours,last_funding_rate\n" + body):
            got = parse_funding(item, *self.write(item, text))
            self.assertEqual(got[0].rate, Decimal("-0.0003"))
            self.assertEqual(got[1].available_ms, ms(2024, 3, 1, 8))
        with self.assertRaisesRegex(ValueError, "header"):
            parse_funding(item, *self.write(item, "time,rate,x\n" + body))

    def test_metrics_header_checked_and_blank_fields_allowed(self):
        item = PublicFile("um_metrics", "BTCUSDT", "2024-03-02")
        header = ("create_time,symbol,sum_open_interest,sum_open_interest_value,"
                  "count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,"
                  "count_long_short_ratio,sum_taker_long_short_vol_ratio\n")
        rows = ("2024-03-02 00:05:00,BTCUSDT,80000.1,5000000000.5,1.6,1.4,1.7,0.95\n"
                "2024-03-02 00:10:00,BTCUSDT,80001.0,5000100000.0,,,1.7,\n")
        got = parse_metrics(item, *self.write(item, header + rows))
        self.assertEqual(got[0].available_ms, ms(2024, 3, 2, 0, 5))
        self.assertIsNone(got[1].top_trader_account_ratio)
        with self.assertRaisesRegex(ValueError, "header"):
            parse_metrics(item, *self.write(item, rows))
        with self.assertRaisesRegex(ValueError, "another symbol"):
            parse_metrics(item, *self.write(item, header + rows.replace("BTCUSDT", "ETHUSDT")))


class SelectionTest(unittest.TestCase):
    def test_union_of_previous_and_current_month_top_n(self):
        vol = {
            "AAAUSDT": {"2024-01": Decimal(100), "2024-02": Decimal(1)},
            "BBBUSDT": {"2024-01": Decimal(50), "2024-02": Decimal(60)},
            "CCCUSDT": {"2024-02": Decimal(90)},
        }
        got = select_liquid_symbol_months(vol, 1)
        self.assertEqual(got, {"AAAUSDT": ("2024-01", "2024-02"), "CCCUSDT": ("2024-02",)})

    def test_sealed_months_refused(self):
        with self.assertRaisesRegex(ValueError, "SEALED"):
            select_liquid_symbol_months({"AUSDT": {"2025-01": Decimal(1)}}, 5)


if __name__ == "__main__":
    unittest.main()


class PerpetualKlinesTest(Base):
    """TB-RES-003 C1-1: USD-M perpetual and mark price 1h (historical data only)."""

    def _write(self, item: PublicFile, text: str) -> tuple[Path, Path]:
        self.root.mkdir(parents=True, exist_ok=True)
        raw = zipped(item.zip_name, text)
        z = self.root / item.zip_name
        z.write_bytes(raw)
        c = self.root / (item.zip_name + ".CHECKSUM")
        c.write_text(f"{hashlib.sha256(raw).hexdigest()}  {item.zip_name}\n")
        return z, c

    def test_urls_and_sealed_period(self):
        k = plan_public_files("um_1h", "BTCUSDT", "2024-12", "2024-12")[0]
        m = plan_public_files("um_mark_1h", "BTCUSDT", "2024-12", "2024-12")[0]
        self.assertEqual(k.zip_url, ARCHIVE_ROOT + "futures/um/monthly/klines/BTCUSDT/1h/"
                         "BTCUSDT-1h-2024-12.zip")
        self.assertEqual(m.zip_url, ARCHIVE_ROOT + "futures/um/monthly/markPriceKlines/BTCUSDT/"
                         "1h/BTCUSDT-1h-2024-12.zip")
        for kind in ("um_1h", "um_mark_1h"):
            with self.assertRaises(ValueError):
                plan_public_files(kind, "BTCUSDT", "2024-12", "2025-01")

    def test_mark_price_with_header_and_zero_volume_is_kept(self):
        item = PublicFile("um_mark_1h", "BTCUSDT", "2024-03")
        base = ms(2024, 3, 1)
        rows = [",".join(UM_KLINE_HEADER)] + [
            f"{base + i * H},100,101,99,100.5,0,{base + i * H + H - 1},0,0,0,0,0" for i in range(3)]
        bars, dropped = parse_um_hourly(item, *self._write(item, "\n".join(rows) + "\n"))
        self.assertEqual(len(bars), 3)
        self.assertEqual(dropped, {})
        self.assertEqual(bars[0].available_ms, base + H)
        self.assertEqual(bars[2].high, Decimal("101"))

    def test_headerless_and_anomalies_counted(self):
        item = PublicFile("um_1h", "ETHUSDT", "2020-01")
        base = ms(2020, 1, 1)
        rows = [
            f"{base},10,11,9,10,5,{base + H - 1},50,3,1,10,0",
            f"{base},10,11,9,10,5,{base + H - 1},50,3,1,10,0",            # duplicate
            f"{base + H + 5},10,11,9,10,5,{base + 2 * H},50,3,1,10,0",    # off grid
            f"{base + 2 * H},10,9,11,10,5,{base + 3 * H - 1},50,3,1,10,0",  # high < low
            f"{base + 3 * H},10,11,9,10,5,{base + 3 * H + 100},50,3,1,10,0",  # truncated
        ]
        bars, dropped = parse_um_hourly(item, *self._write(item, "\n".join(rows) + "\n"))
        self.assertEqual(len(bars), 1)
        self.assertEqual(dropped, {"DUPLICATE_OR_OUT_OF_ORDER": 1, "OFF_GRID_CANDLE": 1,
                                   "INCONSISTENT_OHLC": 1, "TRUNCATED_CANDLE": 1})

    def test_unknown_header_and_outside_month_refused(self):
        item = PublicFile("um_1h", "ETHUSDT", "2020-01")
        with self.assertRaises(ValueError):
            parse_um_hourly(item, *self._write(item, "time,o,h,l,c\n"))
        item2 = PublicFile("um_1h", "ETHUSDT", "2020-02")
        out = ms(2020, 3, 1)
        with self.assertRaises(ValueError):
            parse_um_hourly(item2, *self._write(
                item2, f"{out},10,11,9,10,5,{out + H - 1},50,3,1,10,0\n"))

    def test_collect_records_receipt_usage(self):
        host = FakeHost()
        item = PublicFile("um_1h", "BTCUSDT", "2024-01")
        base = ms(2024, 1, 1)
        host.add(item, f"{base},10,11,9,10,5,{base + H - 1},50,3,1,10,0\n")
        got = collect_public_files((item,), self.root, host, clock=CLOCK)
        self.assertEqual(got[0].status, "DOWNLOADED_VERIFIED")
        receipt = (self.root / "um_1h" / "BTCUSDT" / (item.zip_name + ".receipt.json")).read_text()
        self.assertIn("HISTORICAL_DATA_ONLY_OFFLINE_CARRY_STUDY", receipt)


class JudgeModeTest(Base):
    """D-046: 2025-01..2026-11 only with judge=True, only for the carry kinds."""

    def test_default_still_refuses_2025(self):
        for kind in ("spot_1h", "um_funding", "um_1h", "um_mark_1h"):
            with self.assertRaises(ValueError):
                plan_public_files(kind, "BTCUSDT", "2025-01", "2025-01")

    def test_judge_allows_up_to_2026_11_and_refuses_after(self):
        for kind in ("spot_1h", "um_funding", "um_1h", "um_mark_1h"):
            got = plan_public_files(kind, "BTCUSDT", "2025-01", "2026-11", judge=True)
            self.assertEqual(len(got), 23)
            with self.assertRaises(ValueError):
                plan_public_files(kind, "BTCUSDT", "2026-11", "2026-12", judge=True)

    def test_judge_not_for_metrics(self):
        with self.assertRaises(ValueError):
            plan_public_files("um_metrics", "BTCUSDT", "2025-01", "2025-01", judge=True)

    def test_judge_file_read_only_in_judge_mode_and_receipt_marked(self):
        host = FakeHost()
        item = PublicFile("um_funding", "BTCUSDT", "2025-03")
        host.add(item, f"{ms(2025, 3, 1)},8,0.0001\n")
        with self.assertRaises(ValueError):
            collect_public_files((item,), self.root, host, clock=CLOCK)
        got = collect_public_files((item,), self.root, host, clock=CLOCK, judge=True)
        self.assertEqual(got[0].status, "DOWNLOADED_VERIFIED")
        folder = self.root / "um_funding" / "BTCUSDT"
        self.assertIn("JUDGE_OPENED_BY_OWNER",
                      (folder / (item.zip_name + ".receipt.json")).read_text())
        z = folder / item.zip_name
        with self.assertRaises(ValueError):
            parse_funding(item, z, z.with_name(z.name + ".CHECKSUM"))
        self.assertEqual(len(parse_funding(item, z, z.with_name(z.name + ".CHECKSUM"),
                                           judge=True)), 1)


class JudgeSpotMicrosecondsTest(Base):
    """From 2025-01 the public Spot archives use microseconds (judge mode only)."""

    def _write(self, item, text):
        self.root.mkdir(parents=True, exist_ok=True)
        raw = zipped(item.zip_name, text)
        z = self.root / item.zip_name
        z.write_bytes(raw)
        c = self.root / (item.zip_name + ".CHECKSUM")
        c.write_text(f"{hashlib.sha256(raw).hexdigest()}  {item.zip_name}\n")
        return z, c

    def test_microseconds_converted_like_milliseconds(self):
        item = PublicFile("spot_1h", "BTCUSDT", "2025-01")
        base = ms(2025, 1, 1)
        rows = [f"{(base + i * H) * 1000},100,102,99,101,10.5,{(base + i * H + H) * 1000 - 1},"
                f"1050.0,42,6.0,600.0,0" for i in range(3)]
        bars, dropped = parse_hourly(item, *self._write(item, "\n".join(rows) + "\n"), judge=True)
        self.assertEqual([b.open_ms for b in bars], [base, base + H, base + 2 * H])
        self.assertEqual(bars[0].available_ms, base + H)
        self.assertEqual(dropped, {})

    def test_milliseconds_in_2025_refused(self):
        item = PublicFile("spot_1h", "BTCUSDT", "2025-02")
        z, c = self._write(item, hourly_csv(2025, 2, 2))
        with self.assertRaises(ValueError):
            parse_hourly(item, z, c, judge=True)
