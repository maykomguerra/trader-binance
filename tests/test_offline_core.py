"""TB-003: deterministic offline crypto data/quality/feature tests.

No network, Binance SDK, broker credentials or order execution.
"""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, getcontext
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.quality import QualityReason, QualityStatus, assess_candle
from trader_binance.indicators import ema_close, sma_close

D = Decimal
UTC = timezone.utc
START = datetime(2026, 11, 8, 12, 0, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")


def bar(i: int, price: str, *, pair: SpotSymbol = PAIR, source: str = "LOCAL-FIXTURE") -> Candle:
    value = D(price)
    return Candle(
        pair=pair, timeframe=MINUTE,
        open_time=START + i * MINUTE,
        close_time=START + (i + 1) * MINUTE,
        open=value, high=value, low=value, close=value,
        base_volume=D("0.00000037"), quote_volume=D("0.0313370"),
        source=source, source_event_id=f"synthetic-{i}", closed=True,
    )


def series(*prices: str) -> tuple[Candle, ...]:
    return tuple(bar(index, price) for index, price in enumerate(prices))


class SpotDomainTests(unittest.TestCase):
    def test_explicit_pair_and_assets(self) -> None:
        self.assertEqual(PAIR.symbol, "BTCUSDT")
        self.assertEqual(PAIR.base_asset, "BTC")
        self.assertEqual(PAIR.quote_asset, "USDT")
        self.assertEqual(PAIR.venue, "BINANCE")

    def test_pair_must_be_normalized(self) -> None:
        for values in (
            ("binance", "BTCUSDT", "BTC", "USDT"),
            ("BINANCE", "btcusdt", "BTC", "USDT"),
            ("BINANCE", "BTCUSDT", "BTC", "USD"),
            ("BINANCE", "BTCBTC", "BTC", "BTC"),
            ("BINANCE", "BTCUSDT", " BTC", "USDT"),
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                SpotSymbol(*values)

    def test_decimal_fractional_base_and_quote_volume_exact(self) -> None:
        candle = bar(0, "0.00000003")
        self.assertEqual(candle.close, D("0.00000003"))
        self.assertEqual(candle.base_volume, D("0.00000037"))
        self.assertEqual(candle.quote_volume, D("0.0313370"))
        self.assertIsInstance(candle.base_volume, Decimal)

    def test_float_and_string_rejected_in_domain(self) -> None:
        for name, value in (
            ("close", 1.2),
            ("open", "1.2"),
            ("high", 9),
            ("base_volume", 0.01),
            ("quote_volume", "8"),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                replace(bar(0, "1.2"), **{name: value})

    def test_nan_infinity_negative_invalid(self) -> None:
        for name, value in (
            ("open", D("NaN")),
            ("close", D("Infinity")),
            ("high", D("-1")),
            ("base_volume", D("-0.001")),
            ("quote_volume", D("Infinity")),
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                replace(bar(0, "10"), **{name: value})

    def test_ohlc_bounds_and_duration(self) -> None:
        original = bar(0, "10")
        with self.assertRaises(ValueError):
            replace(original, high=D("9"))
        with self.assertRaises(ValueError):
            replace(original, low=D("11"))
        with self.assertRaises(ValueError):
            replace(original, timeframe=timedelta(minutes=5))
        with self.assertRaises(ValueError):
            replace(original, timeframe=timedelta())

    def test_reject_naive_time(self) -> None:
        with self.assertRaises(ValueError):
            replace(bar(0, "10"), open_time=datetime(2026, 11, 8, 12))

    def test_convert_aware_offset_to_utc(self) -> None:
        offset = timezone(timedelta(hours=-4))
        start = START.astimezone(offset)
        c = replace(bar(0, "10"), open_time=start, close_time=(START + MINUTE).astimezone(offset))
        self.assertEqual(c.open_time, START)
        self.assertEqual(c.close_time, START + MINUTE)
        self.assertEqual(c.open_time.utcoffset(), timedelta())

    def test_frozen_model(self) -> None:
        with self.assertRaises(FrozenInstanceError):
            bar(0, "10").close = D("9")  # type: ignore[misc]

    def test_reject_false_closed_flag_type(self) -> None:
        with self.assertRaises(ValueError):
            replace(bar(0, "10"), closed="yes")


class QualityTests(unittest.TestCase):
    def test_good_quality_at_close(self) -> None:
        c = bar(0, "10")
        result = assess_candle(c, as_of=c.close_time, max_age=timedelta())
        self.assertEqual(result.status, QualityStatus.GOOD)
        self.assertEqual(result.reason, QualityReason.USABLE)

    def test_open_candle_blocked(self) -> None:
        c = replace(bar(0, "10"), closed=False)
        self.assertEqual(
            assess_candle(c, as_of=c.close_time, max_age=MINUTE).reason,
            QualityReason.OPEN_CANDLE,
        )

    def test_future_candle_blocked(self) -> None:
        c = bar(0, "10")
        self.assertEqual(
            assess_candle(c, as_of=c.open_time, max_age=MINUTE).reason,
            QualityReason.FUTURE_CANDLE,
        )

    def test_stale_candle_blocked(self) -> None:
        c = bar(0, "10")
        self.assertEqual(
            assess_candle(c, as_of=c.close_time + 2 * MINUTE, max_age=MINUTE).reason,
            QualityReason.STALE_CANDLE,
        )

    def test_max_age_boundary_is_inclusive(self) -> None:
        c = bar(0, "10")
        self.assertEqual(
            assess_candle(c, as_of=c.close_time + MINUTE, max_age=MINUTE).status,
            QualityStatus.GOOD,
        )

    def test_reference_and_age_policy_validated(self) -> None:
        c = bar(0, "10")
        with self.assertRaises(ValueError):
            assess_candle(c, as_of=START.replace(tzinfo=None), max_age=MINUTE)
        with self.assertRaises(ValueError):
            assess_candle(c, as_of=c.close_time, max_age=-MINUTE)


class IndicatorsTests(unittest.TestCase):
    def test_sma_simple(self) -> None:
        seq = series("1.50", "2.50", "3.50", "4.50")
        val = sma_close(seq, 3, as_of=seq[-1].close_time)
        self.assertEqual(val.indicator, "SMA_CLOSE")
        self.assertEqual(val.value, D("3.50"))
        self.assertEqual(val.input_event_ids, ("synthetic-1", "synthetic-2", "synthetic-3"))
        self.assertEqual(val.as_of, seq[-1].close_time)

    def test_ema_seed_and_increment(self) -> None:
        seq = series("1", "2", "3", "4", "5")
        val = ema_close(seq, 3, as_of=seq[-1].close_time)
        self.assertEqual(val.value, D("4"))
        self.assertEqual(val.input_event_ids, tuple(x.source_event_id for x in seq))

    def test_ema_one_period_tracks_last_close(self) -> None:
        seq = series("2", "10", "5")
        self.assertEqual(ema_close(seq, 1, as_of=seq[-1].close_time).value, D("5"))

    def test_exact_precision_independent_of_global_context(self) -> None:
        seq = series("1.000000000000000001", "2.000000000000000001", "3.000000000000000001")
        baseline = ema_close(seq, 2, as_of=seq[-1].close_time).value
        old = getcontext().prec
        try:
            getcontext().prec = 6
            updated = ema_close(seq, 2, as_of=seq[-1].close_time).value
        finally:
            getcontext().prec = old
        self.assertEqual(updated, baseline)

    def test_reject_invalid_period_and_warmup(self) -> None:
        seq = series("1", "2")
        for period in (0, -1, True, 3):
            with self.subTest(period=period), self.assertRaises(ValueError):
                sma_close(seq, period, as_of=seq[-1].close_time)

    def test_reject_non_tuple(self) -> None:
        seq = series("1", "2")
        with self.assertRaises(ValueError):
            sma_close(list(seq), 2, as_of=seq[-1].close_time)  # type: ignore[arg-type]

    def test_reject_forming_candle(self) -> None:
        seq = (bar(0, "1"), replace(bar(1, "2"), closed=False))
        with self.assertRaisesRegex(ValueError, "forming"):
            ema_close(seq, 2, as_of=seq[-1].close_time)

    def test_reject_lookahead(self) -> None:
        seq = series("1", "2", "3")
        with self.assertRaisesRegex(ValueError, "future"):
            sma_close(seq, 2, as_of=seq[1].close_time)

    def test_reject_gap(self) -> None:
        seq = (bar(0, "1"), bar(2, "2"))
        with self.assertRaisesRegex(ValueError, "non-contiguous"):
            ema_close(seq, 2, as_of=seq[-1].close_time)

    def test_reject_duplicate_event_id(self) -> None:
        seq = (bar(0, "1"), replace(bar(1, "2"), source_event_id="synthetic-0"))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            ema_close(seq, 2, as_of=seq[-1].close_time)

    def test_reject_mixed_pair_timeframe_source(self) -> None:
        a = bar(0, "1")
        other = SpotSymbol("BINANCE", "ETHUSDT", "ETH", "USDT")
        for second in (
            bar(1, "2", pair=other),
            replace(bar(1, "2"), timeframe=timedelta(seconds=30), close_time=START + MINUTE + timedelta(seconds=30)),
            bar(1, "2", source="OTHER"),
        ):
            with self.subTest(second=second), self.assertRaisesRegex(ValueError, "mixed"):
                sma_close((a, second), 2, as_of=START + 3 * MINUTE)

    def test_reject_naive_as_of(self) -> None:
        seq = series("1", "2")
        with self.assertRaises(ValueError):
            ema_close(seq, 2, as_of=START.replace(tzinfo=None))

    def test_non_mutation_repeated_results(self) -> None:
        seq = series("1", "3", "5", "7")
        a = sma_close(seq, 2, as_of=seq[-1].close_time)
        b = sma_close(seq, 2, as_of=seq[-1].close_time)
        self.assertEqual(a, b)
        self.assertEqual(seq[0].close, D("1"))


if __name__ == "__main__":
    unittest.main()
