"""TB-005-E: multi-fold, sealed, no-lookahead research regression tests.

Adapt CODEX Trader I08B mutation/temporal locks and crypto-strategy-backtest
rolling folds to existing Spot Decimal replay, without copying trading engines.
"""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import unittest

from trader_binance.holdout_research import (
    DeclaredStress, HoldoutPlan, evaluate_sealed_holdout,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_research import AlignmentResearchPolicy
from trader_binance.walk_forward import (
    RollingWalkForwardPlan, evaluate_rolling_walk_forward,
)

D = Decimal
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
UTC = timezone.utc
START = datetime(2026, 11, 8, 23, 54, tzinfo=UTC)
STEP = timedelta(minutes=1)
TRAIN = ("100", "100", "100", "102", "106", "110", "108", "101", "95", "96", "102", "110")
OOS1 = ("110", "108", "105", "99", "95", "100", "108", "112", "105", "98", "95", "101")
OOS2 = ("101", "110", "115", "120", "115", "108", "100", "93", "95", "105", "110", "112")
OOS3 = ("112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112")
PRICES = TRAIN + OOS1 + OOS2 + OOS3
CANDIDATES = (
    AlignmentResearchPolicy(3, 4, D("1")),
    AlignmentResearchPolicy(2, 5, D("1")),
    AlignmentResearchPolicy(3, 6, D("1")),
)
COSTS = CostAssumptions(D("10"), D("5"))
STRESS = (
    DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),
    DeclaredStress("severe", CostAssumptions(D("40"), D("35"))),
)
HOLDOUT = HoldoutPlan(12, 12, CANDIDATES, D("200"), COSTS, STRESS)
PLAN = RollingWalkForwardPlan(HOLDOUT, 3)


def dataset(prices=PRICES):
    evidence: list[CandleReceipt] = []
    for ordinal, price in enumerate(prices):
        start = START + ordinal * STEP
        value = D(price)
        candle = Candle(
            PAIR, STEP, start, start + STEP, value, value, value, value,
            D("0.00042"), None, "TB005E_SYNTHETIC", f"slot-{ordinal}", True,
        )
        evidence.append(CandleReceipt(candle, candle.close_time, candle.close_time))
    end = START + len(prices) * STEP
    return tuple(evidence), HistoricalWindow(
        PAIR, STEP, START, end, end, len(prices),
    )


def run(source=None, plan=PLAN):
    receipts, window = dataset() if source is None else source
    return evaluate_rolling_walk_forward(receipts, window, plan)


class RollingWalkForwardTests(unittest.TestCase):
    def test_three_rolling_folds_are_complete_and_reproducible(self):
        result = run()
        self.assertTrue(result.completed)
        self.assertEqual(result.reason, "ALL_FOLDS_ADMITTED_NO_OOS_OVERLAP")
        self.assertEqual(result.expected_folds, 3)
        self.assertIsNone(result.failed_fold_ordinal)
        self.assertEqual([fold.ordinal for fold in result.folds], [1, 2, 3])
        self.assertEqual(result, run())

    def test_all_oos_windows_are_contiguous_and_disjoint(self):
        report = run()
        tests = [fold.report.holdout_window for fold in report.folds]
        self.assertEqual([t.expected_slots for t in tests], [12, 12, 12])
        self.assertEqual(tests[0].start, START + 12 * STEP)
        self.assertEqual(tests[1].start, tests[0].end)
        self.assertEqual(tests[2].start, tests[1].end)
        self.assertEqual(tests[-1].end, START + 48 * STEP)

    def test_every_fold_training_is_trailing_and_locked_before_test(self):
        report = run()
        tests = [fold.report for fold in report.folds]
        for item in tests:
            self.assertEqual(item.train_window.end, item.holdout_window.start)
            self.assertEqual(item.selection_locked_at, item.holdout_window.start)
            self.assertEqual(item.train_window.expected_slots, 12)
        self.assertEqual(tests[1].train_window.start, tests[0].holdout_window.start)
        self.assertEqual(tests[2].train_window.start, tests[1].holdout_window.start)

    def test_each_fold_equals_direct_tb005d_sealed_holdout(self):
        evidence, _ = dataset()
        for fold in run().folds:
            direct_window = HistoricalWindow(
                PAIR, STEP, fold.report.train_window.start,
                fold.report.holdout_window.end, fold.report.holdout_window.end, 24,
            )
            direct = evaluate_sealed_holdout(evidence, direct_window, HOLDOUT)
            self.assertEqual(fold.report, direct)
            self.assertEqual(
                fold.selected_metrics,
                next(score.metrics for score in direct.holdout_parameter_sensitivity
                     if score.policy == direct.selected_policy),
            )

    def test_mutating_last_oos_does_not_rewrite_first_two_folds(self):
        baseline = run()
        # A synthetic up-then-down regime causes fills, unlike a one-way
        # downtrend which correctly remains flat under long-only policy.
        changed_prices = PRICES[:36] + (
            "100", "100", "100", "100", "110", "120",
            "130", "100", "90", "80", "70", "60",
        )
        altered = run(dataset(changed_prices))
        self.assertEqual(altered.folds[:2], baseline.folds[:2])
        self.assertEqual(altered.folds[2].report.training_scores,
                         baseline.folds[2].report.training_scores)
        self.assertEqual(altered.folds[2].report.selected_policy,
                         baseline.folds[2].report.selected_policy)
        self.assertNotEqual(altered.folds[2].report.holdout_parameter_sensitivity,
                            baseline.folds[2].report.holdout_parameter_sensitivity)

    def test_mutating_first_oos_does_not_change_first_fold_policy(self):
        before = run()
        changed_prices = TRAIN + tuple(str(120 - i * 3) for i in range(12)) + OOS2 + OOS3
        after = run(dataset(changed_prices))
        self.assertEqual(after.folds[0].report.training_scores,
                         before.folds[0].report.training_scores)
        self.assertEqual(after.folds[0].report.selected_policy,
                         before.folds[0].report.selected_policy)

    def test_aggregation_sums_independent_oos_deltas_not_compounds(self):
        report = run()
        totals = [f.selected_metrics.net_change_vs_initial_quote for f in report.folds]
        summary = report.aggregate
        self.assertEqual(summary.sum_independent_net_change_quote,
                         sum(totals, D(0)))
        # Compare at the explicit 34-digit research precision, not Python's
        # default process-wide 28-digit Decimal arithmetic context.
        with localcontext() as ctx:
            ctx.prec = 34
            expected_mean = +(sum(totals, D(0)) / D(3))
        self.assertEqual(summary.mean_independent_net_change_quote, expected_mean)
        self.assertEqual(summary.worst_independent_net_change_quote, min(totals))
        self.assertEqual(summary.folds, 3)

    def test_positive_negative_flat_counts_account_for_every_fold(self):
        result = run()
        summary = result.aggregate
        returns = [f.selected_metrics.net_change_vs_initial_quote for f in result.folds]
        self.assertEqual(summary.positive, sum(v > 0 for v in returns))
        self.assertEqual(summary.negative, sum(v < 0 for v in returns))
        self.assertEqual(summary.flat, sum(v == 0 for v in returns))
        self.assertEqual(summary.positive + summary.negative + summary.flat, 3)

    def test_policy_changes_are_only_between_successive_folds(self):
        result = run()
        selected = tuple(f.report.selected_policy for f in result.folds)
        self.assertEqual(result.aggregate.selected_policies, selected)
        self.assertEqual(
            result.aggregate.selected_policy_changes,
            sum(left != right for left, right in zip(selected, selected[1:])),
        )

    def test_buy_hold_and_cash_benchmarks_use_the_same_cost_plan(self):
        result = run()
        for fold in result.folds:
            self.assertEqual(fold.stay_in_cash_metrics.net_change_vs_initial_quote, D(0))
            self.assertEqual(fold.buy_and_hold_metrics.end_base_quantity, D(1))
            self.assertEqual(fold.report.selected_policy_cost_stress[0].label, "adverse")
        self.assertEqual(
            result.aggregate.sum_independent_buy_hold_net_change_quote,
            sum(f.buy_and_hold_metrics.net_change_vs_initial_quote for f in result.folds),
        )

    def test_adverse_cost_aggregates_match_individual_folds(self):
        result = run()
        self.assertEqual(tuple(x.label for x in result.cost_stress),
                         ("adverse", "severe"))
        for stress in result.cost_stress:
            individual = [
                case.strategy.net_change_vs_initial_quote
                for fold in result.folds
                for case in fold.report.selected_policy_cost_stress
                if case.label == stress.label
            ]
            self.assertEqual(stress.sum_independent_net_change_quote, sum(individual, D(0)))
            self.assertEqual(stress.negative_folds, sum(x < 0 for x in individual))
            self.assertEqual(stress.worst_independent_net_change_quote, min(individual))

    def test_reversed_evidence_order_does_not_change_results(self):
        evidence, window = dataset()
        expected = run()
        result = evaluate_rolling_walk_forward(evidence[::-1], window, PLAN)
        self.assertEqual(result, expected)

    def test_flat_input_is_not_manufactured_into_profit(self):
        result = run(dataset(tuple("100" for _ in range(48))))
        self.assertTrue(result.completed)
        self.assertEqual(result.aggregate.sum_independent_net_change_quote, D(0))
        self.assertEqual(result.aggregate.flat, 3)
        self.assertEqual(result.aggregate.selected_policy_changes, 0)
        self.assertEqual(result.aggregate.selected_policies, (CANDIDATES[0],) * 3)

    def test_gap_in_last_holdout_blocks_all_results_without_partial_success(self):
        evidence, window = dataset()
        removed = evidence[:-2] + evidence[-1:]
        result = evaluate_rolling_walk_forward(removed, window, PLAN)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.failed_fold_ordinal, 3)
        self.assertEqual(result.reason, "HOLDOUT_NOT_ADMITTED")
        self.assertEqual(result.folds, ())
        self.assertIsNone(result.aggregate)
        self.assertEqual(result.cost_stress, ())

    def test_missing_first_train_bar_blocks_first_fold(self):
        evidence, window = dataset()
        result = evaluate_rolling_walk_forward(evidence[1:], window, PLAN)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.failed_fold_ordinal, 1)
        self.assertEqual(result.reason, "TRAIN_NOT_ADMITTED")

    def test_gap_in_middle_training_window_blocks_without_skip(self):
        evidence, window = dataset()
        result = evaluate_rolling_walk_forward(evidence[:16] + evidence[17:], window, PLAN)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.folds, ())
        self.assertIsNone(result.aggregate)

    def test_late_receipt_in_last_oos_blocks_whole_report(self):
        evidence, window = dataset()
        changed = list(evidence)
        changed[-1] = replace(evidence[-1], received_at=window.end + STEP)
        result = evaluate_rolling_walk_forward(tuple(changed), window, PLAN)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.failed_fold_ordinal, 3)
        self.assertEqual(result.cost_stress, ())

    def test_conflicting_last_oos_bar_blocks_whole_report(self):
        evidence, window = dataset()
        alt = replace(evidence[-1], candle=replace(
            evidence[-1].candle,
            open=D("104"), high=D("104"), low=D("104"), close=D("104"),
            source_event_id="revision-conflict",
        ))
        result = evaluate_rolling_walk_forward(evidence + (alt,), window, PLAN)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertEqual(result.failed_fold_ordinal, 3)

    def test_reject_wrong_length_and_unconsumed_tail(self):
        evidence, window = dataset()
        with self.assertRaisesRegex(ValueError, "exact declared slots"):
            evaluate_rolling_walk_forward(evidence, replace(window, end=window.end - STEP), PLAN)
        with self.assertRaisesRegex(ValueError, "exact declared slots"):
            evaluate_rolling_walk_forward(evidence, replace(window, end=window.end + STEP), PLAN)

    def test_reject_asof_after_end(self):
        evidence, window = dataset()
        with self.assertRaisesRegex(ValueError, "as_of"):
            evaluate_rolling_walk_forward(evidence, replace(window, as_of=window.end + STEP), PLAN)

    def test_reject_invalid_fold_count_and_budget(self):
        for invalid in (True, 0, 1, 401, 2.5):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                RollingWalkForwardPlan(HOLDOUT, invalid)
        with self.assertRaisesRegex(ValueError, "budget"):
            RollingWalkForwardPlan(
                HoldoutPlan(256, 256, CANDIDATES, D("200"), COSTS, STRESS), 40
            )

    def test_reject_invalid_types_of_plan_or_evidence(self):
        evidence, window = dataset()
        with self.assertRaises(ValueError):
            evaluate_rolling_walk_forward(list(evidence), window, PLAN)
        with self.assertRaises(ValueError):
            evaluate_rolling_walk_forward(evidence, window, HOLDOUT)
        with self.assertRaises(ValueError):
            RollingWalkForwardPlan("invalid", 3)

    def test_report_and_aggregate_are_immutable(self):
        result = run()
        with self.assertRaises(FrozenInstanceError):
            result.aggregate.positive = 100  # type: ignore[misc]
        with self.assertRaises(FrozenInstanceError):
            result.folds[0].ordinal = 10  # type: ignore[misc]

    def test_train_larger_than_holdout_still_disjoint_future_tests(self):
        # 15 training + three 12-bar holdouts = 51 bar total.
        longer = HoldoutPlan(15, 12, CANDIDATES, D("200"), COSTS, STRESS)
        plan = RollingWalkForwardPlan(longer, 3)
        enlarged = (TRAIN[:3] + PRICES)
        result = run(dataset(enlarged), plan)
        self.assertTrue(result.completed)
        tests = [x.report.holdout_window for x in result.folds]
        self.assertEqual(tests[0].end, tests[1].start)
        self.assertEqual(tests[1].end, tests[2].start)


if __name__ == "__main__":
    unittest.main()
