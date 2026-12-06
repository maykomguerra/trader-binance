"""TB-009-E: gap-tolerant archives, collector flag, pooled event study, P5 gates.

All archives and prices are fabricated in memory. No network, no orders.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import io
from pathlib import Path
import random
import tempfile
import unittest
import zipfile

from trader_binance.confluence import SetupSignal
from trader_binance.event_study import study_setup_events_runs
from trader_binance.kline_archive import (
    as_receipts, contiguous_runs, dataset_sha256, load_months, parse_kline_archive,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.public_archive_collector import collect_spot_klines, plan_spot_kline_archives
from trader_binance.tb009_research import (
    TEST_START, event_check, fibonacci_beats_placebo, hold_bars, p5_setups, regime_check,
)

D = Decimal
UTC = timezone.utc
H_MS = 3_600_000
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")


def native(rows, name):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name[:-4] + ".csv", "\n".join(rows) + "\n")
    raw = buf.getvalue()
    return raw, f"{hashlib.sha256(raw).hexdigest()}  {name}\n".encode()


def row(ms, close="10", step=H_MS, close_ms=None, qv="50"):
    end = ms + step - 1 if close_ms is None else close_ms
    return f"{ms},10,11,9,{close},5,{end},{qv},3,1,10,0"


def month_rows(year, month, skip=(), step=H_MS):
    start = int(datetime(year, month, 1, tzinfo=UTC).timestamp() * 1000)
    nxt = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=UTC)
    count = int((nxt - datetime(year, month, 1, tzinfo=UTC)).total_seconds() * 1000 // step)
    return [row(start + i * step, step=step) for i in range(count) if i not in skip], start


def write(d, name, rows):
    raw, side = native(rows, name)
    (Path(d) / name).write_bytes(raw)
    (Path(d) / (name + ".CHECKSUM")).write_bytes(side)
    return Path(d) / name, Path(d) / (name + ".CHECKSUM")


class KlineArchiveTests(unittest.TestCase):
    def test_gaps_counted_anomalies_dropped_runs_split(self):
        rows, start = month_rows(2019, 2, skip={10, 11, 12})
        rows[20] = row(start + 23 * H_MS, qv="0")  # zero volume dropped
        with tempfile.TemporaryDirectory() as d:
            z, s = write(d, "BTCUSDT-1h-2019-02.zip", rows)
            m = parse_kline_archive(z, s, base_asset="BTC", quote_asset="USDT")
        self.assertEqual(m.missing_slots, 4)
        self.assertEqual(m.dropped, {"ZERO_VOLUME_CANDLE": 1})
        runs = contiguous_runs(m.candles)
        self.assertEqual([len(r) for r in runs], [10, 10, 28 * 24 - 24])
        self.assertTrue(all(a.close_time == b.open_time for r in runs for a, b in zip(r, r[1:])))
        self.assertEqual(len(as_receipts(m.candles)), len(m.candles))

    def test_zero_trade_row_with_close_before_open_is_dropped(self):
        # BTCUSDT-15m-2020-12 pattern: 2020-12-21 14:00, O=H=L=C, volume 0,
        # trades 0, close_time 1608558440521 < open_time 1608559200000.
        step = 900_000
        rows, start = month_rows(2020, 12, step=step)
        i = (1608559200000 - start) // step
        rows[i] = "1608559200000,22646.53,22646.53,22646.53,22646.53,0,1608558440521,0,0,0,0,0"
        with tempfile.TemporaryDirectory() as d:
            z, s = write(d, "BTCUSDT-15m-2020-12.zip", rows)
            m = parse_kline_archive(z, s, base_asset="BTC", quote_asset="USDT")
            self.assertEqual(m.dropped, {"ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN": 1})
            self.assertEqual(m.missing_slots, 1)
            # same timestamps WITH trades remain an integrity failure
            rows[i] = "1608559200000,10,11,9,10,5,1608558440521,50,3,1,10,0"
            z, s = write(d, "BTCUSDT-15m-2020-12.zip", rows)
            with self.assertRaises(ValueError):
                parse_kline_archive(z, s, base_asset="BTC", quote_asset="USDT")

    def test_integrity_and_seal_refused(self):
        rows, start = month_rows(2019, 2)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "SEALED"):
                write(d, "BTCUSDT-1h-2025-01.zip", rows)
                parse_kline_archive(Path(d) / "BTCUSDT-1h-2025-01.zip",
                                    Path(d) / "BTCUSDT-1h-2025-01.zip.CHECKSUM",
                                    base_asset="BTC", quote_asset="USDT")
            bad = list(rows)
            bad[5] = row(start + 5 * H_MS + 1000)  # off grid, before any truncation
            z, s = write(d, "BTCUSDT-1h-2019-03.zip", bad)
            with self.assertRaises(ValueError):
                parse_kline_archive(z, s, base_asset="BTC", quote_asset="USDT")
            z, s = write(d, "BTCUSDT-1h-2019-02.zip", rows)
            s.write_bytes(b"0" * 64 + b"  BTCUSDT-1h-2019-02.zip\n")
            with self.assertRaises(ValueError):
                parse_kline_archive(z, s, base_asset="BTC", quote_asset="USDT")

    def test_collector_gap_tolerant_flag(self):
        rows, _ = month_rows(2019, 5, skip={100})
        name = "BTCUSDT-1h-2019-05.zip"
        raw, side = native(rows, name)
        planned = plan_spot_kline_archives("BTCUSDT", "1h", "2019-05", "2019-05",
                                           now_utc=datetime(2026, 1, 1, tzinfo=UTC))

        def fetch(url, limit):
            return side if url.endswith(".CHECKSUM") else raw

        with tempfile.TemporaryDirectory(dir=Path.cwd()) as d:
            root = Path(d) / "spot"
            with self.assertRaises(ValueError):  # TB-005-G full month stays the default
                collect_spot_klines(planned, root, fetch, base_asset="BTC", quote_asset="USDT")
            for leftover in root.glob("*"):
                if leftover.is_file():
                    leftover.unlink()
            got = collect_spot_klines(planned, root, fetch, base_asset="BTC",
                                      quote_asset="USDT", gap_tolerant=True)
            self.assertEqual(got[0].candles, 31 * 24 - 1)
            again = collect_spot_klines(planned, root, fetch, base_asset="BTC",
                                        quote_asset="USDT", gap_tolerant=True)
            self.assertEqual(again[0].status, "ALREADY_PRESENT_REVERIFIED")
            loaded = load_months(root, "BTCUSDT", "1h", ("2019-05",),
                                 base_asset="BTC", quote_asset="USDT")
            self.assertEqual(loaded[0].missing_slots, 1)
            self.assertRegex(dataset_sha256(loaded), r"^[0-9a-f]{64}$")


def series(n, start, step, seed=3, drift=0.0008, vol=0.015):
    rng = random.Random(seed)
    price, prev, out = 100.0, D("100"), []
    for i in range(n):
        price *= 1 + drift + rng.gauss(0, vol)
        c = D(f"{price:.4f}")
        t = start + step * i
        out.append(Candle(PAIR, step, t, t + step, prev, max(prev, c) * D("1.004"),
                          min(prev, c) * D("0.996"), c, D("1"), None, "S", f"s{seed}-{i}", True))
        prev = c
    return tuple(out)


class PooledEventStudyTests(unittest.TestCase):
    def test_signals_before_min_signal_at_and_across_gaps_are_ignored(self):
        step = timedelta(hours=1)
        a = series(200, datetime(2019, 12, 25, tzinfo=UTC), step)
        b = series(200, a[-1].close_time + 5 * step, step, seed=4)

        class Every5:
            setup_id = "e5"
            warmup_bars = 2

            def signal(self, w):
                c = w[-1].close
                if int(w[-1].source_event_id.split("-")[1]) % 5:
                    return None
                return SetupSignal("e5", w[-1].close_time, c, c * D("0.98"), c * D("1.04"), "")

        res = study_setup_events_runs((a, b), Every5(), costs=CostAssumptions(D("10"), D("5")),
                                      max_hold_bars=10, lookback_bars=20, draws=30,
                                      min_events=1, min_signal_at=TEST_START)
        self.assertTrue(res.events)
        self.assertTrue(all(e.signal_at >= TEST_START for e in res.events))
        for e in res.events:  # no trade crosses the gap: exits stay inside their run
            self.assertLess(e.exit_index, 200)

    def test_p5_checks_and_seal(self):
        self.assertEqual([s.setup_id for s in p5_setups()],
                         ["fib_pullback", "breakout", "fib_placebo"])
        self.assertEqual(hold_bars(timedelta(minutes=15)), 960)
        self.assertEqual(hold_bars(timedelta(days=1)), 10)
        step = timedelta(hours=4)
        h1 = series(900, datetime(2019, 10, 1, tzinfo=UTC), step, seed=7)
        h2 = series(900, datetime(2019, 10, 1, tzinfo=UTC), step, seed=8)
        setups = p5_setups()
        fib = event_check((h1, h2), setups[0], "4h", draws=20)
        plc = event_check((h1, h2), setups[2], "4h", draws=20)
        self.assertIn(fibonacci_beats_placebo(fib, plc), (True, False))
        self.assertTrue(all(e.signal_at >= TEST_START for e in fib.result.events))
        sealed = series(10, datetime(2024, 12, 31, 20, tzinfo=UTC), step)
        with self.assertRaises(ValueError):
            event_check((sealed,), setups[1], "4h", draws=20)

    def test_regime_gate_runs_on_daily_history(self):
        daily = series(2557, datetime(2018, 1, 1, tzinfo=UTC), timedelta(days=1), seed=9,
                       vol=0.035)
        rc = regime_check(daily)
        self.assertLess(rc.thresholds.calibrated_until.year, 2020)
        self.assertEqual([r[0] for r in rc.by_period], ["2020-2021", "2022", "2023-2024"])
        self.assertIsNotNone(rc.median_duration)
        with self.assertRaises(ValueError):
            regime_check(series(3000, datetime(2018, 1, 1, tzinfo=UTC), timedelta(days=1)))


if __name__ == "__main__":
    unittest.main()
