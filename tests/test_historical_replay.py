"""TB-005: Adapt CODEX historical coverage/no-lookahead tests to crypto 24/7."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.indicators import ema_close
from trader_binance.replay import (
    CandleReceipt, HistoricalWindow, ReplayStatus, SlotStatus, query_historical,
)

D = Decimal
UTC = timezone.utc
START = datetime(2026, 11, 8, 23, 58, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")


def candle(i: int, price: str = "100.01", *, pair: SpotSymbol = PAIR,
           closed: bool = True, source: str = "SYNTHETIC_REPLAY") -> Candle:
    price_decimal = D(price)
    return Candle(
        pair=pair, timeframe=MINUTE, open_time=START + i * MINUTE,
        close_time=START + (i + 1) * MINUTE, open=price_decimal,
        high=price_decimal, low=price_decimal, close=price_decimal,
        base_volume=D("0.00000042"), quote_volume=None, source=source,
        source_event_id=f"event-{i}", closed=closed,
    )


def receipt(i: int, price: str = "100.01", *, confirmed_delay: int = 0,
            received_delay: int = 0, closed: bool = True,
            pair: SpotSymbol = PAIR) -> CandleReceipt:
    c = candle(i, price, closed=closed, pair=pair)
    return CandleReceipt(
        c,
        received_at=c.close_time + timedelta(seconds=received_delay) if closed else c.open_time,
        confirmed_at=(c.close_time + timedelta(seconds=confirmed_delay)) if closed else None,
    )


def window(n: int = 4, *, as_of: datetime | None = None,
           required: int | None = None) -> HistoricalWindow:
    return HistoricalWindow(PAIR, MINUTE, START, START + n * MINUTE,
                            as_of or START + n * MINUTE, required or n)


class ReplayTests(unittest.TestCase):
    def test_complete_closed_history_across_midnight_24_7(self) -> None:
        values = tuple(receipt(i, str(100 + i)) for i in range(4))
        output = query_historical(values, window())
        self.assertTrue(output.complete)
        self.assertEqual(output.status, ReplayStatus.SATISFIED)
        self.assertEqual(len(output.bars), 4)
        self.assertEqual(output.slots[2].start.date().day, 9)
        self.assertTrue(all(s.status is SlotStatus.AVAILABLE for s in output.slots))

    def test_reversed_ingest_order_does_not_change_result(self) -> None:
        values = tuple(receipt(i) for i in range(4))
        self.assertEqual(query_historical(values, window()), query_historical(values[::-1], window()))

    def test_no_future_candle_even_if_closed_claimed(self) -> None:
        output = query_historical(tuple(receipt(i) for i in range(4)),
                                  window(as_of=START + 2 * MINUTE))
        self.assertEqual(output.status, ReplayStatus.INSUFFICIENT)
        self.assertEqual([s.status for s in output.slots],
                         [SlotStatus.AVAILABLE, SlotStatus.AVAILABLE,
                          SlotStatus.NOT_YET_AVAILABLE, SlotStatus.NOT_YET_AVAILABLE])
        self.assertEqual(output.bars, ())

    def test_delayed_receive_is_unavailable_until_observed(self) -> None:
        items = (receipt(0, received_delay=90), receipt(1))
        output = query_historical(items, window(2, as_of=START + 2 * MINUTE))
        self.assertEqual(output.slots[0].status, SlotStatus.NOT_YET_AVAILABLE)
        self.assertEqual(output.bars, ())
        good = query_historical(items, window(2, as_of=START + 3 * MINUTE))
        self.assertEqual(good.status, ReplayStatus.SATISFIED)

    def test_delayed_closure_confirmation_is_unavailable(self) -> None:
        items = (receipt(0, confirmed_delay=120), receipt(1))
        self.assertEqual(query_historical(items, window(2)).slots[0].status,
                         SlotStatus.NOT_YET_AVAILABLE)
        self.assertTrue(query_historical(items, window(2, as_of=START + 4 * MINUTE)).complete)

    def test_forming_bar_does_not_enter_replay(self) -> None:
        items = (receipt(0, closed=False), receipt(1))
        output = query_historical(items, window(2))
        self.assertEqual(output.slots[0].status, SlotStatus.FORMING)
        self.assertEqual(output.bars, ())

    def test_closed_advances_forming_on_separate_id(self) -> None:
        forming = receipt(0, closed=False)
        closed = replace(receipt(0), candle=replace(candle(0), source_event_id="new-close"))
        output = query_historical((forming, closed), window(1))
        self.assertTrue(output.complete)

    def test_missing_slot_blocks_even_if_other_slots_exist(self) -> None:
        output = query_historical((receipt(0), receipt(2), receipt(3)), window())
        self.assertEqual(output.slots[1].status, SlotStatus.MISSING)
        self.assertEqual(output.status, ReplayStatus.INSUFFICIENT)
        self.assertEqual(output.bars, ())

    def test_conflicting_closed_versions_fail_closed(self) -> None:
        first = receipt(0, "100.00")
        conflicting = replace(receipt(0, "101.00"),
                              candle=replace(candle(0, "101.00"), source_event_id="different-id"))
        result = query_historical((first, conflicting), window(1))
        self.assertEqual(result.status, ReplayStatus.CONFLICTING)
        self.assertEqual(result.slots[0].status, SlotStatus.CONFLICT)
        self.assertEqual(result.bars, ())
        self.assertIsNone(result.slots[0].candle)

    def test_idempotent_duplicate_ignored(self) -> None:
        a = receipt(0)
        self.assertTrue(query_historical((a, a), window(1)).complete)

    def test_same_event_identity_with_different_payload_rejected(self) -> None:
        a = receipt(0)
        b = receipt(0, "110")
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            query_historical((a, b), window(1))

    def test_mixed_pairs_do_not_contaminate_selection(self) -> None:
        other = SpotSymbol("BINANCE", "ETHUSDT", "ETH", "USDT")
        result = query_historical((receipt(0), receipt(0, pair=other)), window(1))
        self.assertTrue(result.complete)
        self.assertEqual(result.bars[0].pair, PAIR)

    def test_missing_history_is_insufficient_not_invented(self) -> None:
        r = query_historical((), window(2))
        self.assertEqual(r.status, ReplayStatus.INSUFFICIENT)
        self.assertEqual([s.status for s in r.slots], [SlotStatus.MISSING, SlotStatus.MISSING])

    def test_warmup_requirement_enforced(self) -> None:
        r = query_historical((receipt(0), receipt(1)), window(2, required=3))
        self.assertEqual(r.status, ReplayStatus.INSUFFICIENT)
        self.assertEqual(r.bars, ())

    def test_window_rejects_invalid_cadence_alignment(self) -> None:
        with self.assertRaisesRegex(ValueError, "align"):
            HistoricalWindow(PAIR, MINUTE, START + timedelta(seconds=1),
                             START + MINUTE + timedelta(seconds=1), START + 2 * MINUTE, 1)
        with self.assertRaises(ValueError):
            HistoricalWindow(PAIR, MINUTE, START, START, START, 1)
        with self.assertRaises(ValueError):
            HistoricalWindow(PAIR, MINUTE, START, START + MINUTE, START + MINUTE, True)

    def test_receipt_requires_proven_closure_and_utc(self) -> None:
        c = candle(0)
        with self.assertRaises(ValueError):
            CandleReceipt(c, c.close_time, None)
        with self.assertRaises(ValueError):
            CandleReceipt(c, c.close_time, c.open_time)
        with self.assertRaises(ValueError):
            CandleReceipt(c, c.close_time.replace(tzinfo=None), c.close_time)

    def test_full_replay_can_feed_existing_tb003_indicator_without_recalculation(self) -> None:
        evidence = tuple(receipt(i, str(i + 1)) for i in range(4))
        result = query_historical(evidence, window())
        self.assertTrue(result.complete)
        indicator = ema_close(result.bars, 3, as_of=result.query.as_of)
        self.assertEqual(indicator.value, D("3"))
        self.assertEqual(indicator.input_event_ids, tuple(f"event-{i}" for i in range(4)))

    def test_reject_non_evidence_values(self) -> None:
        with self.assertRaises(ValueError):
            query_historical([receipt(0)], window(1))  # type: ignore[arg-type]

    def test_no_unbounded_window_allocations(self) -> None:
        with self.assertRaisesRegex(ValueError, "budget"):
            window(300_001)


if __name__ == "__main__":
    unittest.main()
