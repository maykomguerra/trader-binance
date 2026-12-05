"""TB-006-A: new Decimal indicators and the hash-chained research ledger."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from trader_binance.indicators import (
    atr_wilder, close_return, close_stdev, highest_high, lowest_low, return_stdev, rsi_wilder,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.research_ledger import (
    TrialOutcome, TrialRecord, append_trial, count_variants, read_trials,
)

D = Decimal
UTC = timezone.utc
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
START = datetime(2024, 1, 1, tzinfo=UTC)
STEP = timedelta(days=1)


def bars(rows):
    out = []
    for i, (o, h, l, c) in enumerate(rows):
        t = START + STEP * i
        out.append(Candle(PAIR, STEP, t, t + STEP, D(o), D(h), D(l), D(c),
                          D(1), None, "TOOLKIT", f"k-{i}", True))
    return tuple(out)


ROWS = (("10", "11", "9", "10"), ("10", "12", "10", "12"), ("12", "13", "11", "11"),
        ("11", "11", "8", "9"), ("9", "10", "9", "10"))
B = bars(ROWS)
AS_OF = B[-1].close_time


class IndicatorTests(unittest.TestCase):
    def test_donchian_bands_use_latest_period_only(self):
        self.assertEqual(highest_high(B, 3, as_of=AS_OF).value, D(13))
        self.assertEqual(lowest_low(B, 3, as_of=AS_OF).value, D(8))
        self.assertEqual(highest_high(B, 2, as_of=AS_OF).value, D(11))

    def test_close_return(self):
        self.assertEqual(close_return(B, 4, as_of=AS_OF).value, D(0))
        self.assertAlmostEqual(close_return(B, 1, as_of=AS_OF).value, D(10) / D(9) - 1, places=25)

    def test_return_stdev_matches_hand_calculation(self):
        rets = [D(12) / D(10) - 1, D(11) / D(12) - 1, D(9) / D(11) - 1, D(10) / D(9) - 1]
        mean = sum(rets) / 4
        expected = (sum((r - mean) ** 2 for r in rets) / 3).sqrt()
        self.assertAlmostEqual(return_stdev(B, 4, as_of=AS_OF).value, expected, places=25)
        with self.assertRaises(ValueError):
            return_stdev(B, 1, as_of=AS_OF)

    def test_atr_wilder_seed_and_smoothing(self):
        # TRs: 2, 2, 3, 1 -> seed(3)=7/3 ; then (7/3*2+1)/3
        seed = D(7) / D(3)
        self.assertAlmostEqual(atr_wilder(B[:4], 3, as_of=B[3].close_time).value, seed, places=25)
        self.assertAlmostEqual(atr_wilder(B, 3, as_of=AS_OF).value,
                               (seed * 2 + 1) / 3, places=25)

    def test_rsi_bounds_and_degenerate_cases(self):
        value = rsi_wilder(B, 3, as_of=AS_OF).value
        self.assertTrue(D(0) <= value <= D(100))
        up = bars(tuple((str(10 + i),) * 4 for i in range(6)))
        self.assertEqual(rsi_wilder(up, 3, as_of=up[-1].close_time).value, D(100))
        flat = bars((("10",) * 4,) * 6)
        self.assertEqual(rsi_wilder(flat, 3, as_of=flat[-1].close_time).value, D(50))

    def test_close_stdev_is_population_stdev(self):
        # last 3 closes 11, 9, 10 -> mean 10, var 2/3
        self.assertAlmostEqual(close_stdev(B, 3, as_of=AS_OF).value,
                               (D(2) / D(3)).sqrt(), places=25)

    def test_look_ahead_and_short_input_refused(self):
        with self.assertRaises(ValueError):
            highest_high(B, 3, as_of=B[2].close_time)
        with self.assertRaises(ValueError):
            atr_wilder(B[:3], 3, as_of=B[2].close_time)


def record(variant="ema3_sma4", outcome=TrialOutcome.ARCHIVED):
    return TrialRecord(
        datetime(2026, 12, 5, 18, 0, tzinfo=UTC), "ema_sma_crossover", variant,
        (("ema_period", "3"),), "f" * 64, "TB-005-L BTCUSDT 1h 2024", outcome,
    )


class LedgerTests(unittest.TestCase):
    def test_append_read_and_count_distinct_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trials.jsonl"
            self.assertEqual(read_trials(path), ())
            append_trial(path, record("ema3_sma4"))
            append_trial(path, record("ema2_sma5"))
            self.assertEqual(append_trial(path, record("ema3_sma4", TrialOutcome.REJECTED)), 3)
            records = read_trials(path)
            self.assertEqual(len(records), 3)
            self.assertEqual(count_variants(records), 2)
            self.assertEqual(count_variants(records, "other"), 0)

    def test_tampering_or_truncation_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trials.jsonl"
            for v in ("a1", "a2", "a3"):
                append_trial(path, record(v))
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            path.write_text(lines[0] + lines[2], encoding="utf-8")
            with self.assertRaises(ValueError):
                read_trials(path)
            path.write_text(lines[0].replace("a1", "zz"), encoding="utf-8")
            path.write_text("".join(lines).replace('"a2"', '"a9"'), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_trials(path)
            path.write_text("".join(lines).rstrip("\n"), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_trials(path)

    def test_record_validation(self):
        with self.assertRaises(ValueError):
            TrialRecord(datetime(2026, 1, 1), "f", "v", (), "f" * 64, "s",
                        TrialOutcome.REJECTED)
        with self.assertRaises(ValueError):
            TrialRecord(datetime(2026, 1, 1, tzinfo=UTC), "f", "v", (), "XYZ", "s",
                        TrialOutcome.REJECTED)


if __name__ == "__main__":
    unittest.main()
