"""TB-005-C causal research tests adapted from CODEX alignment/holdout cases.

All data is fabricated and fixed. No test claims profitable performance.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, IntentSide, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_research import (
    AlignmentResearchPolicy, ObservationState, evaluate_alignment_research,
)

D = Decimal
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
START = datetime(2026, 11, 8, 23, 55, tzinfo=timezone.utc)
STEP = timedelta(minutes=1)
# Synthetic trend reversal; intentionally does not guarantee profitable signals.
CLOSES = ("100", "100", "100", "100", "110", "120", "130", "100", "90", "80", "70")
COSTS = CostAssumptions(D("10"), D("5"))
POLICY = AlignmentResearchPolicy(3, 4, D("1"))


def inputs(prices: tuple[str, ...] = CLOSES):
    receipts: list[CandleReceipt] = []
    for i, price in enumerate(prices):
        time = START + STEP * i
        c = Candle(
            PAIR, STEP, time, time + STEP,
            D(price), D(price), D(price), D(price),
            D("0.0000042"), None, "SYNTHETIC_CROSSOVER", f"bar-{i}", True,
        )
        receipts.append(CandleReceipt(c, c.close_time, c.close_time))
    query = HistoricalWindow(PAIR, STEP, START, START + STEP * len(prices),
                             START + STEP * len(prices), len(prices))
    return tuple(receipts), query


def evaluate(prices=CLOSES, *, config=POLICY, costs=COSTS, cash=D(200)):
    source, query = inputs(prices)
    return evaluate_alignment_research(source, query, config, initial_quote_cash=cash, costs=costs)


class StrategyResearchTests(unittest.TestCase):
    def test_generates_only_causal_buy_then_sell_from_ema_sma_alignment(self):
        result = evaluate()
        self.assertIs(result.status, SimulationStatus.COMPLETE)
        self.assertEqual(
            [(x.source_event_id, x.side) for x in result.generated_intents],
            [("bar-4", IntentSide.BUY), ("bar-7", IntentSide.SELL)],
        )
        self.assertEqual([x.fill_bar_event_id for x in result.strategy.fills], ["bar-5", "bar-8"])
        self.assertEqual(result.observations[3].status, ObservationState.EQUAL)
        self.assertEqual(result.observations[4].status, ObservationState.EMA_ABOVE_SMA)
        self.assertEqual(result.observations[7].status, ObservationState.EMA_BELOW_SMA)

    def test_no_same_bar_signal_fill_and_no_last_bar_signal(self):
        result = evaluate()
        self.assertEqual(len(result.observations), len(CLOSES) - 1)
        for proposed, fill in zip(result.generated_intents, result.strategy.fills):
            # Contiguous bars share a boundary timestamp; zero-latency next-open
            # modeling permits equality, but NEVER the source candle's fill.
            self.assertGreaterEqual(fill.fill_at, proposed.decision_at)
            self.assertNotEqual(proposed.source_event_id, fill.fill_bar_event_id)

    def test_reuses_existing_tb003_decimal_calculators(self):
        result = evaluate()
        obs = result.observations[4]
        self.assertIsInstance(obs.ema, Decimal)
        self.assertIsInstance(obs.sma, Decimal)
        self.assertGreater(obs.ema, obs.sma)
        self.assertNotIsInstance(obs.ema, float)

    def test_all_three_benchmarks_same_cash_and_costs(self):
        result = evaluate()
        self.assertEqual(result.stay_in_cash.final_quote_cash, D("200"))
        self.assertEqual(result.stay_in_cash.fees_quote_total, D(0))
        self.assertEqual(result.buy_and_hold.fills[0].fill_bar_event_id, "bar-1")
        self.assertEqual(result.buy_and_hold.fills[0].base_quantity, POLICY.base_quantity)
        self.assertEqual(result.strategy.fills[0].base_quantity, POLICY.base_quantity)
        self.assertEqual(result.stay_in_cash_metrics.simple_return_pct, D(0))
        self.assertEqual(result.strategy_metrics.gross_final_equity_quote,
                         result.strategy.final_gross_equity_quote)

    def test_synthetic_example_exposes_loss_not_claimed_success(self):
        result = evaluate()
        self.assertLess(result.strategy_metrics.net_change_vs_initial_quote, D(0))
        self.assertGreater(result.strategy_metrics.max_drawdown_pct, D(0))
        self.assertEqual(result.strategy_metrics.hypothetical_fills, 2)
        self.assertEqual(result.strategy_metrics.rejected_intents, 0)

    def test_cost_stress_reduces_equity(self):
        zero = evaluate(costs=CostAssumptions(D(0), D(0)))
        expensive = evaluate(costs=CostAssumptions(D("20"), D("30")))
        self.assertGreater(zero.strategy.final_gross_equity_quote,
                           expensive.strategy.final_gross_equity_quote)
        self.assertGreater(expensive.strategy_metrics.total_hypothetical_fees_quote, D(0))
        self.assertEqual(zero.strategy_metrics.total_hypothetical_fees_quote, D(0))

    def test_all_equal_bars_generate_no_intent(self):
        result = evaluate(tuple("100" for _ in range(8)))
        self.assertEqual(result.generated_intents, ())
        self.assertEqual(result.strategy.fills, ())
        self.assertEqual(result.strategy_metrics.simple_return_pct, D(0))
        self.assertEqual(result.observations[-1].status, ObservationState.EQUAL)

    def test_downtrend_without_prior_uptrend_does_not_short(self):
        result = evaluate(tuple(str(120 - 4 * i) for i in range(10)))
        self.assertFalse(any(x.side is IntentSide.SELL for x in result.generated_intents))
        self.assertEqual(result.strategy.final_base_quantity, D(0))

    def test_small_cash_rejects_unaffordable_entries_no_short(self):
        result = evaluate(cash=D("20"))
        self.assertEqual(result.strategy.fills, ())
        self.assertGreaterEqual(result.strategy_metrics.rejected_intents, 1)
        self.assertEqual(result.strategy.final_base_quantity, D(0))
        self.assertEqual(result.strategy.final_quote_cash, D("20"))

    def test_missing_history_blocks_all_metrics_and_intents(self):
        source, window = inputs()
        result = evaluate_alignment_research(
            source[:3] + source[4:], window, POLICY,
            initial_quote_cash=D(200), costs=COSTS,
        )
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.observations, ())
        self.assertEqual(result.generated_intents, ())
        self.assertIsNone(result.strategy_metrics)
        self.assertIsNone(result.buy_and_hold_metrics)
        self.assertEqual(result.strategy.fills, ())

    def test_future_asof_blocks_all_benchmarks(self):
        source, window = inputs()
        early = replace(window, as_of=START + 5 * STEP)
        result = evaluate_alignment_research(
            source, early, POLICY, initial_quote_cash=D(200), costs=COSTS
        )
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.strategy.fills, ())
        self.assertIsNone(result.stay_in_cash_metrics)

    def test_delayed_source_cannot_generate_retroactive_bar_four_signal(self):
        source, window = inputs()
        future_received = source[4].candle.close_time + timedelta(seconds=30)
        delayed = list(source)
        delayed[4] = replace(source[4], received_at=future_received,
                             confirmed_at=future_received)
        result = evaluate_alignment_research(
            tuple(delayed), window, POLICY, initial_quote_cash=D(200), costs=COSTS
        )
        self.assertIs(result.observations[4].status, ObservationState.NOT_ADMITTED)
        self.assertIsNone(result.observations[4].ema)
        self.assertNotIn("bar-4", [x.source_event_id for x in result.generated_intents])
        self.assertFalse(any(x.fill_at == source[5].candle.open_time for x in result.strategy.fills))

    def test_order_of_receipts_does_not_change_outputs(self):
        source, window = inputs()
        first = evaluate_alignment_research(
            source, window, POLICY, initial_quote_cash=D(200), costs=COSTS
        )
        reversed_result = evaluate_alignment_research(
            source[::-1], window, POLICY, initial_quote_cash=D(200), costs=COSTS
        )
        self.assertEqual(first, reversed_result)

    def test_policy_rejects_bad_periods_size_and_float(self):
        for periods in ((0, 4), (True, 4), (4, 4), (4, -2), (4, 513)):
            with self.subTest(periods=periods), self.assertRaises(ValueError):
                AlignmentResearchPolicy(*periods, D(1))
        for qty in (D(0), D("-1"), D("NaN"), 0.1):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                AlignmentResearchPolicy(3, 4, qty)

    def test_first_ready_index_after_warmup_only(self):
        result = evaluate()
        self.assertTrue(all(x.status is ObservationState.WARMUP for x in result.observations[:3]))
        self.assertTrue(all(x.proposed_side is None for x in result.observations[:3]))

    def test_short_history_with_no_full_warmup_remains_flat(self):
        result = evaluate(("100", "101", "102"))
        self.assertEqual(result.generated_intents, ())
        self.assertEqual(result.strategy.fills, ())
        self.assertTrue(all(x.status is ObservationState.WARMUP for x in result.observations))

    def test_max_window_budget_rejected_before_quadratic_evaluation(self):
        source, window = inputs()
        large = replace(window, end=START + 513 * STEP, required_bars=513)
        with self.assertRaisesRegex(ValueError, "budget"):
            evaluate_alignment_research(source, large, POLICY,
                                        initial_quote_cash=D(200), costs=COSTS)

    def test_reject_nondecimal_and_nonpositive_initial_capital(self):
        source, window = inputs()
        for amount in (200.0, D(0), D("-1"), D("Infinity")):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                evaluate_alignment_research(source, window, POLICY,
                                            initial_quote_cash=amount, costs=COSTS)

    def test_replay_receipt_without_confirmation_is_invalid(self):
        source, window = inputs()
        with self.assertRaises(ValueError):
            replace(source[4], confirmed_at=None)


if __name__ == "__main__":
    unittest.main()
