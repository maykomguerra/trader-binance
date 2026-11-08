"""TB-005-B: test offline Spot economics and next-bar timing from fixed data.

Adapt the adverse-cost/next-bar test intent of honest-backtester, never its
float, leverage, futures funding or claims about profitable strategies.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.offline_backtest import (
    CostAssumptions, IntentSide, OfflineIntent, RejectionReason,
    SimulationStatus, simulate_spot_next_open,
)

D = Decimal
START = datetime(2026, 11, 8, 23, 58, tzinfo=timezone.utc)
STEP = timedelta(minutes=1)
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
PRICES = ("100", "110", "120", "130")
COSTS = CostAssumptions(D("10"), D("5"))  # hypothetical, not Binance fees


def bar(i: int, price: str | None = None) -> Candle:
    price = PRICES[i] if price is None else price
    return Candle(
        pair=PAIR, timeframe=STEP,
        open_time=START + i * STEP, close_time=START + (i + 1) * STEP,
        open=D(price), high=D(price), low=D(price), close=D(price),
        base_volume=D("0.000012345"), quote_volume=None,
        source="SYNTHETIC-BACKTEST",
        source_event_id=f"event-{i}", closed=True,
    )


def evidence(*, n: int = 4) -> tuple[CandleReceipt, ...]:
    return tuple(CandleReceipt(bar(i), bar(i).close_time, bar(i).close_time) for i in range(n))


def window(*, n: int = 4, as_of: datetime | None = None) -> HistoricalWindow:
    return HistoricalWindow(
        PAIR, STEP, START, START + n * STEP,
        START + n * STEP if as_of is None else as_of, n,
    )


def intent(i: int, side: IntentSide, quantity: str = "1",
           *, decision_at: datetime | None = None) -> OfflineIntent:
    return OfflineIntent(
        f"event-{i}", bar(i).close_time if decision_at is None else decision_at,
        side, D(quantity),
    )


def run(
    intents: tuple[OfflineIntent, ...] = (),
    *,
    prices: tuple[CandleReceipt, ...] | None = None,
    costs: CostAssumptions = COSTS,
    initial: Decimal = D("200"),
    query: HistoricalWindow | None = None,
):
    return simulate_spot_next_open(
        evidence() if prices is None else prices,
        window() if query is None else query,
        intents, initial_quote_cash=initial, costs=costs,
    )


class OfflineSpotTests(unittest.TestCase):
    def test_buy_sell_next_open_fee_slippage_and_cash_are_exact(self) -> None:
        report = run((intent(0, IntentSide.BUY), intent(2, IntentSide.SELL)))
        self.assertEqual(report.status, SimulationStatus.COMPLETE)
        self.assertEqual(len(report.fills), 2)
        self.assertEqual(report.fills[0].fill_bar_event_id, "event-1")
        self.assertEqual(report.fills[0].price_quote_per_base, D("110.055"))
        self.assertEqual(report.fills[0].fee_quote, D("0.110055"))
        self.assertEqual(report.fills[1].fill_bar_event_id, "event-3")
        self.assertEqual(report.fills[1].price_quote_per_base, D("129.935"))
        self.assertEqual(report.fills[1].fee_quote, D("0.129935"))
        self.assertEqual(report.final_quote_cash, D("219.640010"))
        self.assertEqual(report.final_base_quantity, D("0"))
        self.assertEqual(report.net_change_vs_initial_quote, D("19.640010"))
        self.assertEqual(report.fees_quote_total, D("0.239990"))
        self.assertEqual(report.rejected, ())

    def test_ideal_zero_cost_vs_explicit_cost_is_different(self) -> None:
        signals = (intent(0, IntentSide.BUY), intent(2, IntentSide.SELL))
        ideal = run(signals, costs=CostAssumptions(D(0), D(0)))
        costly = run(signals)
        self.assertEqual(ideal.final_quote_cash, D("220"))
        self.assertEqual(ideal.fees_quote_total, D("0"))
        self.assertGreater(ideal.final_quote_cash, costly.final_quote_cash)

    def test_mark_to_market_does_not_charge_unrealized_liquidation(self) -> None:
        result = run((intent(0, IntentSide.BUY),))
        self.assertEqual(result.final_quote_cash, D("89.834945"))
        self.assertEqual(result.final_base_quantity, D("1"))
        self.assertEqual(result.final_gross_equity_quote, D("219.834945"))
        self.assertEqual(result.equity_curve[0].gross_equity_quote, D("200"))
        self.assertEqual(result.equity_curve[1].base_quantity, D("1"))

    def test_early_sell_cannot_short(self) -> None:
        r = run((intent(0, IntentSide.SELL),))
        self.assertEqual(r.fills, ())
        self.assertEqual(r.rejected[0].reason, RejectionReason.INSUFFICIENT_BASE)
        self.assertEqual(r.final_base_quantity, D(0))

    def test_buy_cannot_overspend_quote_balance(self) -> None:
        r = run((intent(0, IntentSide.BUY, "2"),))
        self.assertEqual(r.fills, ())
        self.assertEqual(r.rejected[0].reason, RejectionReason.INSUFFICIENT_QUOTE)
        self.assertEqual(r.final_quote_cash, D("200"))

    def test_fee_itself_can_make_buy_unaffordable(self) -> None:
        zero_costs = CostAssumptions(D("0"), D("0"))
        fees = CostAssumptions(D("10"), D("0"))
        self.assertEqual(run((intent(0, IntentSide.BUY),), initial=D(110),
                             costs=zero_costs).status, SimulationStatus.COMPLETE)
        r = run((intent(0, IntentSide.BUY),), initial=D(110), costs=fees)
        self.assertEqual(r.rejected[0].reason, RejectionReason.INSUFFICIENT_QUOTE)

    def test_min_notional_is_parameter_only_no_hardcoded_binance_filter(self) -> None:
        settings = CostAssumptions(D(0), D(0), D("150"))
        r = run((intent(0, IntentSide.BUY),), costs=settings)
        self.assertEqual(r.rejected[0].reason, RejectionReason.BELOW_MIN_NOTIONAL)

    def test_oversell_after_prior_buy_is_rejected_not_partial_fill(self) -> None:
        r = run((intent(0, IntentSide.BUY), intent(2, IntentSide.SELL, "2")))
        self.assertEqual(len(r.fills), 1)
        self.assertEqual(r.rejected[0].reason, RejectionReason.INSUFFICIENT_BASE)
        self.assertEqual(r.final_base_quantity, D(1))

    def test_missing_history_blocks_all_fills(self) -> None:
        data = (evidence()[0], evidence()[2], evidence()[3])
        r = run((intent(0, IntentSide.BUY),), prices=data)
        self.assertEqual(r.status, SimulationStatus.BLOCKED)
        self.assertEqual(r.fills, ())
        self.assertEqual(r.equity_curve, ())
        self.assertEqual(r.final_quote_cash, D(200))

    def test_conflicting_versions_block_all_fills(self) -> None:
        conflicting = replace(
            evidence()[0], candle=replace(bar(0, "101"), source_event_id="conflict")
        )
        r = run((intent(0, IntentSide.BUY),), prices=evidence() + (conflicting,))
        self.assertEqual(r.status, SimulationStatus.BLOCKED)
        self.assertEqual(r.fills, ())

    def test_future_history_in_asof_is_blocked(self) -> None:
        r = run((intent(0, IntentSide.BUY),), query=window(as_of=START + 2 * STEP))
        self.assertEqual(r.status, SimulationStatus.BLOCKED)

    def test_receipt_delay_prevents_hindsight_fill(self) -> None:
        data = list(evidence())
        first = data[0]
        data[0] = replace(first, received_at=first.candle.close_time + timedelta(seconds=30))
        r = run((intent(0, IntentSide.BUY),),
                prices=tuple(data), query=window(as_of=START + 10 * STEP))
        self.assertEqual(r.status, SimulationStatus.COMPLETE)
        self.assertEqual(r.fills, ())
        self.assertEqual(r.rejected[0].reason, RejectionReason.SOURCE_NOT_KNOWN)

    def test_confirmation_delay_prevents_hindsight_fill(self) -> None:
        data = list(evidence())
        first = data[0]
        data[0] = replace(first, confirmed_at=first.candle.close_time + timedelta(seconds=30))
        r = run((intent(0, IntentSide.BUY),), prices=tuple(data),
                query=window(as_of=START + 10 * STEP))
        self.assertEqual(r.rejected[0].reason, RejectionReason.SOURCE_NOT_KNOWN)

    def test_decision_after_next_open_cannot_fill_retroactively(self) -> None:
        r = run((intent(0, IntentSide.BUY,
                        decision_at=bar(0).close_time + timedelta(seconds=1)),))
        self.assertEqual(r.rejected[0].reason, RejectionReason.MISSED_NEXT_OPEN)

    def test_decision_before_source_close_is_rejected(self) -> None:
        r = run((intent(0, IntentSide.BUY, decision_at=bar(0).open_time),))
        self.assertEqual(r.rejected[0].reason, RejectionReason.DECISION_BEFORE_CLOSE)

    def test_last_candle_signal_has_no_next_bar(self) -> None:
        r = run((intent(3, IntentSide.BUY),))
        self.assertEqual(r.rejected[0].reason, RejectionReason.NO_NEXT_BAR)
        self.assertEqual(r.fills, ())

    def test_unknown_source_never_executes(self) -> None:
        unknown = OfflineIntent("unknown-event", bar(0).close_time, IntentSide.BUY, D(1))
        r = run((unknown,))
        self.assertEqual(r.rejected[0].reason, RejectionReason.UNKNOWN_SOURCE)

    def test_intent_order_does_not_change_causal_result(self) -> None:
        a = intent(0, IntentSide.BUY)
        b = intent(2, IntentSide.SELL)
        self.assertEqual(run((a, b)), run((b, a)))

    def test_duplicate_signal_identity_is_rejected(self) -> None:
        a = intent(0, IntentSide.BUY)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            run((a, a))

    def test_reject_float_nan_and_negative_costs_or_quantities(self) -> None:
        for value in (0.2, D("NaN"), D("-1")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                CostAssumptions(value, D("0"))
            with self.subTest(quantity=value), self.assertRaises(ValueError):
                OfflineIntent("source", START, IntentSide.BUY, value)

    def test_reject_fee_slippage_over_limit(self) -> None:
        for fees, slip in ((D(10000), D(0)), (D(0), D(10000))):
            with self.assertRaises(ValueError):
                CostAssumptions(fees, slip)

    def test_reject_invalid_side_naive_time_and_non_tuple(self) -> None:
        with self.assertRaises(ValueError):
            OfflineIntent("a", START, "BUY", D(1))  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            OfflineIntent("a", START.replace(tzinfo=None), IntentSide.BUY, D(1))
        with self.assertRaises(ValueError):
            run([intent(0, IntentSide.BUY)])  # type: ignore[arg-type]

    def test_no_intents_means_constant_cash(self) -> None:
        r = run()
        self.assertEqual(r.final_quote_cash, D(200))
        self.assertEqual(r.net_change_vs_initial_quote, D(0))
        self.assertEqual(len(r.equity_curve), 4)
        self.assertEqual(r.fills, ())


if __name__ == "__main__":
    unittest.main()
