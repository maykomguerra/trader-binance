"""TB-006-F: P4 cross-sectional momentum portfolio (synthetic data only)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
import hashlib
import io
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

from trader_binance.offline_backtest import CostAssumptions
from trader_binance.public_archive_collector import collect_spot_klines, plan_spot_kline_archives
from trader_binance.risk_engine import RiskPolicy
from trader_binance.xs_data import (
    DailyBar, build_universe_manifest, classify_base, load_universe, months_from_keys,
    parse_daily_archive, parse_daily_archive_detailed, parse_s3_listing, read_universe_manifest,
)
from trader_binance.xs_momentum import (
    COSTS, VARIANTS, MarketPanel, XsVariant, plan_segments, run_xs_momentum_study,
    simulate_segment,
)

ZERO_COST = CostAssumptions(D(0), D(0))
START = date(2018, 1, 1)


def _bars(days: int, drift: float, *, start: date = START, seed: int = 1,
          volume: float = 1e6, skip: set[int] = frozenset(),
          noise: float = 0.02) -> tuple[DailyBar, ...]:
    rng = random.Random(seed)
    price = 100.0
    out = []
    for i in range(days):
        o = price
        price = max(0.01, price * (1 + drift + rng.uniform(-noise, noise)))
        c = price
        if i in skip:
            continue
        out.append(DailyBar(start + timedelta(days=i), D(f"{o:.6f}"),
                            D(f"{max(o, c) * 1.01:.6f}"), D(f"{min(o, c) * 0.99:.6f}"),
                            D(f"{c:.6f}"), D(f"{volume:.2f}")))
    return tuple(out)


def _panel(n: int = 24, days: int = 420) -> MarketPanel:
    series = {"BTCUSDT": _bars(days, 0.001, seed=99, volume=9e9)}
    for k in range(n):
        series[f"C{k:02d}USDT"] = _bars(days, (k - n / 2) / 2000, seed=k, volume=1e6 * (k + 1))
    return MarketPanel(series)


def _end(panel: MarketPanel) -> date:
    last = panel.symbols["BTCUSDT"].bars[-1].day
    return last - timedelta(days=last.weekday())


def _native_zip(rows: list[str], name: str) -> tuple[bytes, bytes]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name[:-4] + ".csv", "\n".join(rows) + "\n")
    raw = buf.getvalue()
    return raw, f"{hashlib.sha256(raw).hexdigest()}  {name}\n".encode()


def _row(day: date, close: str = "10") -> str:
    ms = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)
    return f"{ms},10,11,9,{close},5,{ms + 86_399_999},50,3,1,10,0"


class ExclusionAndListingTests(unittest.TestCase):
    def test_preregistered_exclusions(self):
        bases = frozenset({"BTC", "ETH", "JUP", "SYRUP", "BTCUP", "USDC", "BULL"})
        self.assertEqual(classify_base("BTCUP", bases), "LEVERAGED_TOKEN")
        self.assertEqual(classify_base("BULL", bases), "LEVERAGED_TOKEN")
        self.assertIsNone(classify_base("JUP", bases))
        self.assertIsNone(classify_base("SYRUP", bases))
        self.assertEqual(classify_base("USDC", bases), "STABLE_FIAT_OR_GOLD")
        self.assertEqual(classify_base("RWUSD", bases), "STABLE_FIAT_OR_GOLD")
        self.assertIsNone(classify_base("BTC", bases))

    def test_listing_page_and_months_sealed(self):
        page = parse_s3_listing(
            b"<?xml version='1.0'?><ListBucketResult><IsTruncated>false</IsTruncated>"
            b"<Contents><Key>data/spot/monthly/klines/AUSDT/1d/AUSDT-1d-2024-12.zip</Key></Contents>"
            b"<Contents><Key>data/spot/monthly/klines/AUSDT/1d/AUSDT-1d-2024-12.zip.CHECKSUM</Key></Contents>"
            b"<Contents><Key>data/spot/monthly/klines/AUSDT/1d/AUSDT-1d-2025-01.zip</Key></Contents>"
            b"<Contents><Key>data/spot/monthly/klines/AUSDT/1d/AUSDT-1d-2025-01.zip.CHECKSUM</Key></Contents>"
            b"<Contents><Key>data/spot/monthly/klines/AUSDT/1d/AUSDT-1d-2024-11.zip</Key></Contents>"
            b"</ListBucketResult>")
        self.assertFalse(page.truncated)
        self.assertEqual(months_from_keys("AUSDT", page.keys), ("2024-12",))  # 2025 sealed, 11 lacks sidecar
        with self.assertRaises(ValueError):
            parse_s3_listing(b"<!DOCTYPE x [<!ENTITY a 'b'>]><ListBucketResult/>")

    def test_manifest_round_trip_refuses_2025(self):
        manifest = build_universe_manifest(
            {"BTCUSDT": ("2024-12",), "BTCUPUSDT": ("2020-01",), "USDCUSDT": ("2020-01",),
             "BTCBNB": ("2020-01",)}, listed_at_utc="2026-12-05T00:00:00Z", source="test")
        self.assertEqual(set(manifest["symbols"]), {"BTCUSDT"})
        self.assertEqual(manifest["excluded"], {"BTCUPUSDT": "LEVERAGED_TOKEN",
                                                "USDCUSDT": "STABLE_FIAT_OR_GOLD"})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "m.json"
            import json
            manifest["symbols"]["BTCUSDT"] = ["2025-01"]
            path.write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                read_universe_manifest(path)


class PartialArchiveTests(unittest.TestCase):
    def test_partial_month_accepted_and_grid_enforced(self):
        name = "NEWUSDT-1d-2021-03.zip"
        rows = [_row(date(2021, 3, d)) for d in (20, 21, 23)]  # listed mid-month, 1 gap
        raw, sidecar = _native_zip(rows, name)
        with tempfile.TemporaryDirectory() as d:
            z, s = Path(d) / name, Path(d) / (name + ".CHECKSUM")
            z.write_bytes(raw)
            s.write_bytes(sidecar)
            bars = parse_daily_archive(z, s)
            self.assertEqual([b.day.day for b in bars], [20, 21, 23])
            self.assertEqual(bars[0].quote_volume, D(50))
            s.write_bytes(sidecar.replace(sidecar[:4], b"0000"))
            with self.assertRaises(ValueError):
                parse_daily_archive(z, s)
        bad, bad_sum = _native_zip([_row(date(2021, 4, 1))], name)  # outside its month
        with tempfile.TemporaryDirectory() as d:
            z, s = Path(d) / name, Path(d) / (name + ".CHECKSUM")
            z.write_bytes(bad)
            s.write_bytes(bad_sum)
            with self.assertRaises(ValueError):
                parse_daily_archive(z, s)

    def _parse(self, name: str, rows: list[str]):
        raw, sidecar = _native_zip(rows, name)
        with tempfile.TemporaryDirectory() as d:
            z, s = Path(d) / name, Path(d) / (name + ".CHECKSUM")
            z.write_bytes(raw)
            s.write_bytes(sidecar)
            return parse_daily_archive_detailed(z, s)

    def test_truncated_final_candle_at_delisting_is_dropped(self):
        ms = int(datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp() * 1000)
        cut = f"{ms},10,11,9,10,5,{ms + 10_799_999},50,3,1,10,0"  # AGIX: 3-hour candle
        self.assertEqual(self._parse("AGIXUSDT-1d-2024-07.zip", [cut]),
                         ((), {"TRUNCATED_CANDLE": 1}))

    def test_halt_then_zero_volume_candle_bccusdt_pattern(self):
        def ms(d: int) -> int:
            return int(datetime(2018, 11, d, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [_row(date(2018, 11, d)) for d in range(1, 15)]
        rows.append(f"{ms(15)},10,11,9,10,5,{ms(15) + 59_999_999},50,3,1,10,0")  # halt
        rows.append(f"{ms(20)},10,10,10,10,0,{ms(20) + 10_799_152},0,0,0,0,0")  # flat, 0 vol
        bars, dropped = self._parse("BCCUSDT-1d-2018-11.zip", rows)
        self.assertEqual(bars[-1].day, date(2018, 11, 14))
        self.assertEqual(dropped, {"TRUNCATED_CANDLE": 2})

    def test_ghost_rows_after_truncation_klayusdt_pattern(self):
        def ms(d: int) -> int:
            return int(datetime(2024, 10, d, tzinfo=timezone.utc).timestamp() * 1000)
        rows = [_row(date(2024, 10, d)) for d in range(1, 28)]
        rows.append(f"{ms(28)},10,11,9,10,5,{ms(28) + 10_799_999},50,3,1,10,0")  # truncated
        us = ms(29) * 1000  # microseconds, zero volume
        rows.append(f"{us},10,10,10,10,0,{us + 86_399_999_999},0,0,0,0,0")
        us2 = ms(30) * 1000  # microseconds, close before open
        rows.append(f"{us2},10,10,10,10,0,{us2 - 1},0,0,0,0,0")
        bars, dropped = self._parse("KLAYUSDT-1d-2024-10.zip", rows)
        self.assertEqual(bars[-1].day, date(2024, 10, 27))
        self.assertEqual(dropped, {"TRUNCATED_CANDLE": 1, "GHOST_ROW_AFTER_TRUNCATION": 2})
        with self.assertRaises(ValueError):  # the same ghost row WITHOUT a prior halt
            self._parse("KLAYUSDT-1d-2024-10.zip", rows[:27] + rows[28:29])

    def test_zero_volume_and_bad_ohlc_dropped_integrity_refused(self):
        rows = [_row(date(2021, 3, 1)),
                _row(date(2021, 3, 2)).replace(",50,3,", ",0,0,"),        # zero volume
                _row(date(2021, 3, 3)).replace("10,11,9,10", "10,9,9,10"),  # high < open
                _row(date(2021, 3, 4)).replace("10,11,9,10", "0,11,9,10"),  # zero open
                _row(date(2021, 3, 5))]
        bars, dropped = self._parse("MIXUSDT-1d-2021-03.zip", rows)
        self.assertEqual([b.day.day for b in bars], [1, 5])
        self.assertEqual(dropped, {"ZERO_VOLUME_CANDLE": 1, "INCONSISTENT_OHLC": 1,
                                   "NON_POSITIVE_PRICE": 1})
        with self.assertRaises(ValueError):  # duplicate day is integrity, not data
            self._parse("DUPUSDT-1d-2021-03.zip", [_row(date(2021, 3, 1))] * 2)
        with self.assertRaises(ValueError):  # off the UTC day grid
            self._parse("OFFUSDT-1d-2021-03.zip", [_row(date(2021, 3, 1)).replace("000,", "001,", 1)])

    def test_collector_partial_flag_and_loader(self):
        name = "NEWUSDT-1d-2021-03.zip"
        raw, sidecar = _native_zip([_row(date(2021, 3, d)) for d in range(25, 32)], name)
        planned = plan_spot_kline_archives("NEWUSDT", "1d", "2021-03", "2021-03",
                                           now_utc=datetime(2026, 1, 1, tzinfo=timezone.utc))

        def fetch(url: str, limit: int) -> bytes:
            return sidecar if url.endswith(".CHECKSUM") else raw

        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            root = Path(d) / "NEWUSDT"
            with self.assertRaises(ValueError):  # TB-005-G full-month gate still default
                collect_spot_klines(planned, root, fetch, base_asset="NEW", quote_asset="USDT")
            for leftover in root.glob("*"):
                if leftover.is_file():
                    leftover.unlink()
            got = collect_spot_klines(planned, root, fetch, base_asset="NEW",
                                      quote_asset="USDT", partial_daily_ok=True)
            self.assertEqual(got[0].candles, 7)
            again = collect_spot_klines(planned, root, fetch, base_asset="NEW",
                                        quote_asset="USDT", partial_daily_ok=True)
            self.assertEqual(again[0].status, "ALREADY_PRESENT_REVERIFIED")
            series, sha = load_universe(Path(d), {"NEWUSDT": ("2021-03",)})
            self.assertEqual(len(series["NEWUSDT"]), 7)
            self.assertRegex(sha, r"^[0-9a-f]{64}$")


class UniverseTests(unittest.TestCase):
    def test_top20_by_volume_needs_90_bars_and_30_complete(self):
        series = {f"S{k:02d}USDT": _bars(200, 0.0, seed=k, volume=1000 * (k + 1)) for k in range(25)}
        series["YOUNGUSDT"] = _bars(80, 0.0, start=START + timedelta(days=120), volume=1e12)
        series["HOLEUSDT"] = _bars(200, 0.0, volume=1e12, skip={175})
        panel = MarketPanel(series)
        sunday = date(2018, 7, 1)
        members, eligible = panel.universe(sunday)
        self.assertEqual(eligible, 25)  # YOUNG < 90 bars, HOLE misses a day in last 30
        self.assertEqual(len(members), 20)
        self.assertEqual(members[0].symbol, "S24USDT")
        self.assertNotIn("S00USDT", [m.symbol for m in members])

    def test_gap_of_7_days_starts_new_epoch(self):
        bars = _bars(300, 0.0, volume=1e9, skip=set(range(150, 157)))  # 7 missing days
        panel = MarketPanel({"REUSEDUSDT": bars})
        # 40 bars after the gap (< 90): not eligible although 293 bars exist.
        self.assertEqual(panel.universe(START + timedelta(days=196))[1], 0)
        short = _bars(300, 0.0, volume=1e9, skip=set(range(150, 156)))  # 6 missing days
        self.assertEqual(MarketPanel({"X": short}).universe(START + timedelta(days=196))[1], 1)


class PortfolioTests(unittest.TestCase):
    def test_selection_risk_engine_and_no_lookahead(self):
        panel = _panel()
        segs = plan_segments(panel, _end(panel))
        a, b = segs[0]
        run = simulate_segment(panel, a, b, COSTS, XsVariant(14, 3))
        first_buys = [f for f in run.fills if f.day == a and f.side == "BUY"]
        members, _ = panel.universe(a - timedelta(days=1))
        ranked = sorted(members, key=lambda m: (-m.ret(14), m.symbol))
        expected = [m.symbol for m in ranked if m.ret(14) > 0][:3]
        self.assertEqual([f.symbol for f in first_buys], expected)
        # Every buy passed the risk engine and none risked more than 2% of equity.
        entries = [d for d in run.risk_decisions if d.action.value == "ENTRY"]
        self.assertTrue(entries)
        for d in entries:
            self.assertLessEqual(d.risk_quote, D("0.02") * d.equity_quote + D("1e-20"))
        # Changing data AFTER the segment cannot change it (causality).
        mutated = {s: tuple(x if x.day < b else DailyBar(x.day, x.open * 3, x.high * 3,
                                                         x.low * 3, x.close * 3, x.quote_volume)
                            for x in d.bars) for s, d in panel.symbols.items()}
        again = simulate_segment(MarketPanel(mutated), a, b, COSTS, XsVariant(14, 3))
        self.assertEqual(run.equity, again.equity)

    def test_forced_exit_with_penalty_when_symbol_disappears(self):
        days = 400
        series = {"BTCUSDT": _bars(days, 0.0, seed=5, volume=9e9)}
        for k in range(22):
            series[f"C{k:02d}USDT"] = _bars(days, -0.003, seed=k, volume=1e6)
        series["WINUSDT"] = _bars(days, 0.01, seed=50, volume=2e6, noise=0.0)[:300]  # delisted
        panel = MarketPanel(series)
        last = series["WINUSDT"][-1].day
        start = last - timedelta(days=last.weekday()) - timedelta(days=14)
        run = simulate_segment(panel, start, start + timedelta(days=28), ZERO_COST,
                               XsVariant(7, 1), RiskPolicy(risk_per_trade_fraction=D("0.06")))
        forced = [f for f in run.fills if f.forced_no_bar]
        self.assertEqual(len(forced), 1)
        self.assertEqual(forced[0].symbol, "WINUSDT")
        self.assertEqual(forced[0].price, series["WINUSDT"][-1].close * D("0.98"))

    def test_benchmarks(self):
        panel = _panel()
        a, b = plan_segments(panel, _end(panel))[0]
        btc = simulate_segment(panel, a, b, ZERO_COST, "BTC_BUY_HOLD")
        self.assertEqual({f.symbol for f in btc.fills}, {"BTCUSDT"})
        ew = simulate_segment(panel, a, b, COSTS, "EQUAL_WEIGHT_UNIVERSE")
        held_first_week = {f.symbol for f in ew.fills if f.day == a}
        self.assertEqual(len(held_first_week), 20)


class StudyTests(unittest.TestCase):
    def test_study_report_gates_and_trial_count(self):
        panel = _panel(days=600)
        segs = plan_segments(panel, _end(panel))
        self.assertGreaterEqual(len(segs), 2)
        self.assertEqual(segs[-1][1].weekday(), 0)
        for a, b in segs:
            self.assertEqual((b - a).days, 91)
        prior = frozenset({("tsmom", f"v{i}") for i in range(22)})
        report, audits = run_xs_momentum_study(panel, prior_variant_keys=prior, segments=segs)
        self.assertEqual(report["trials_for_deflation"], 28)
        self.assertEqual(len(report["variants"]), 6)
        self.assertEqual({r["variant_id"] for r in report["variants"]},
                         {v.variant_id for v in VARIANTS})
        for row in report["variants"]:
            self.assertEqual(row["gates"]["10_sealed_2025_holdout"], "NOT_EVALUATED")
            self.assertIn(row["verdict"], ("REJECTED", "PENDING_SEALED_HOLDOUT"))
        self.assertEqual(set(audits), {v.variant_id for v in VARIANTS})
        self.assertIsNotNone(report["pbo"])


if __name__ == "__main__":
    unittest.main()
