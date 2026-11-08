"""TB-005-D: sealed synthetic chronological holdout and adverse-cost checks.

Tests adapt CODEX Trader I08B locking, split and mutation invariants without
its market-session, schema, exchange, fee or performance assumptions.
"""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow, ReplayStatus
from trader_binance.strategy_research import AlignmentResearchPolicy, evaluate_alignment_research
from trader_binance.holdout_research import (
    DeclaredStress, HoldoutPlan, evaluate_sealed_holdout,
)

D = Decimal
STEP = timedelta(minutes=1)
START = datetime(2026, 11, 8, 23, 54, tzinfo=timezone.utc)
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
TRAIN = ("100", "100", "100", "102", "106", "110", "108", "101", "95", "96", "102", "110")
HOLDOUT = ("110", "108", "105", "99", "95", "100", "108", "112", "105", "98", "95", "101")
PRICES = TRAIN + HOLDOUT
CANDIDATES = (
    AlignmentResearchPolicy(3, 4, D("1")),
    AlignmentResearchPolicy(2, 5, D("1")),
    AlignmentResearchPolicy(3, 6, D("1")),
)
BASELINE = CostAssumptions(D("10"), D("5"))
STRESSES = (
    DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),
    DeclaredStress("severe", CostAssumptions(D("40"), D("35"))),
)
PLAN = HoldoutPlan(12, 12, CANDIDATES, D("200"), BASELINE, STRESSES)


def dataset(prices=PRICES):
    records: list[CandleReceipt] = []
    for index, price in enumerate(prices):
        start = START + index * STEP
        value = D(price)
        candle = Candle(
            PAIR, STEP, start, start + STEP, value, value, value, value,
            D("0.0000042"), None, "TB005D_SYNTHETIC", f"slot-{index}", True,
        )
        records.append(CandleReceipt(candle, candle.close_time, candle.close_time))
    window = HistoricalWindow(PAIR, STEP, START, START + len(prices) * STEP,
                              START + len(prices) * STEP, len(prices))
    return tuple(records), window


def evaluate(data=None, plan=PLAN):
    if data is None:
        data = dataset()
    records, window = data
    return evaluate_sealed_holdout(records, window, plan)


class SealedHoldoutTests(unittest.TestCase):
    def test_split_nonoverlapping_and_utc_24_7(self):
        report = evaluate()
        self.assertTrue(report.completed)
        self.assertEqual(report.train_window.expected_slots, 12)
        self.assertEqual(report.holdout_window.expected_slots, 12)
        self.assertEqual(report.train_window.end, report.holdout_window.start)
        self.assertEqual(report.selection_locked_at, START + 12 * STEP)
        self.assertEqual(report.train_window.end.date().day, 9)
        self.assertIs(report.train_coverage, ReplayStatus.SATISFIED)
        self.assertIs(report.holdout_coverage, ReplayStatus.SATISFIED)

    def test_training_rank_uses_only_train_net_delta(self):
        report = evaluate()
        train_scores = report.training_scores
        self.assertEqual([x.policy for x in train_scores], list(CANDIDATES))
        expected = max(train_scores, key=lambda score: score.metrics.net_change_vs_initial_quote)
        self.assertEqual(report.selected_policy, expected.policy)

    def test_holdout_price_mutations_do_not_reselect_policy(self):
        original = evaluate()
        # Adversarial holdout mutations may move sensitivity reports, but
        # must never influence training scores/selected policy.
        replacement = TRAIN + tuple(str(130 - i * 4) for i in range(12))
        changed = evaluate(dataset(replacement))
        self.assertEqual(changed.selected_policy, original.selected_policy)
        self.assertEqual(changed.training_scores, original.training_scores)
        self.assertEqual(changed.selection_locked_at, original.selection_locked_at)
        self.assertNotEqual(
            changed.holdout_parameter_sensitivity,
            original.holdout_parameter_sensitivity,
        )

    def test_holdout_runs_are_reset_not_training_position_carryover(self):
        records, _ = dataset()
        report = evaluate((records, dataset()[1]))
        chosen = report.selected_policy
        expected = evaluate_alignment_research(
            records, report.holdout_window, chosen,
            initial_quote_cash=PLAN.initial_quote_cash,
            costs=PLAN.baseline_costs,
        )
        choice_score = next(x for x in report.holdout_parameter_sensitivity if x.policy == chosen)
        self.assertEqual(choice_score.metrics, expected.strategy_metrics)

    def test_all_candidates_reported_for_test_but_not_used_to_reselect(self):
        report = evaluate()
        self.assertEqual(
            tuple(x.policy for x in report.holdout_parameter_sensitivity), CANDIDATES
        )
        self.assertEqual(len(report.holdout_parameter_sensitivity), len(CANDIDATES))
        self.assertIn(report.selected_policy, CANDIDATES)

    def test_stress_cases_are_predeclared_and_cannot_reduce_costs(self):
        report = evaluate()
        self.assertEqual(tuple(x.label for x in report.selected_policy_cost_stress),
                         ("adverse", "severe"))
        self.assertEqual(tuple(x.costs for x in report.selected_policy_cost_stress),
                         tuple(x.costs for x in STRESSES))
        for case in report.selected_policy_cost_stress:
            self.assertEqual(case.stay_in_cash.net_change_vs_initial_quote, D(0))
            self.assertEqual(case.stay_in_cash.total_hypothetical_fees_quote, D(0))

    def test_stress_scores_reuse_existing_research_evaluator(self):
        records, _ = dataset()
        report = evaluate()
        for case in report.selected_policy_cost_stress:
            independent = evaluate_alignment_research(
                records, report.holdout_window, report.selected_policy,
                initial_quote_cash=PLAN.initial_quote_cash, costs=case.costs,
            )
            self.assertEqual(case.strategy, independent.strategy_metrics)
            self.assertEqual(case.buy_and_hold, independent.buy_and_hold_metrics)
            self.assertEqual(case.stay_in_cash, independent.stay_in_cash_metrics)

    def test_order_of_receipts_does_not_change_reports(self):
        records, window = dataset()
        self.assertEqual(
            evaluate_sealed_holdout(records, window, PLAN),
            evaluate_sealed_holdout(records[::-1], window, PLAN),
        )

    def test_train_missing_slot_blocks_even_if_test_complete(self):
        records, window = dataset()
        report = evaluate((records[:3] + records[4:], window))
        self.assertIs(report.status, SimulationStatus.BLOCKED)
        self.assertEqual(report.reason, "TRAIN_NOT_ADMITTED")
        self.assertIsNone(report.selected_policy)
        self.assertEqual(report.training_scores, ())
        self.assertEqual(report.holdout_parameter_sensitivity, ())
        self.assertEqual(report.selected_policy_cost_stress, ())

    def test_holdout_missing_slot_blocks_before_training_score_publication(self):
        records, window = dataset()
        report = evaluate((records[:15] + records[16:], window))
        self.assertIs(report.status, SimulationStatus.BLOCKED)
        self.assertEqual(report.reason, "HOLDOUT_NOT_ADMITTED")
        self.assertIsNone(report.selected_policy)
        self.assertEqual(report.training_scores, ())

    def test_late_train_receipt_after_lock_must_block_training(self):
        records, window = dataset()
        late = list(records)
        late[10] = replace(records[10], received_at=window.start + 13 * STEP)
        report = evaluate((tuple(late), window))
        self.assertIs(report.status, SimulationStatus.BLOCKED)
        self.assertEqual(report.reason, "TRAIN_NOT_ADMITTED")
        self.assertIs(report.train_coverage, ReplayStatus.INSUFFICIENT)

    def test_late_holdout_receipt_after_test_end_must_block(self):
        records, window = dataset()
        late = list(records)
        late[-1] = replace(records[-1], received_at=window.end + STEP)
        report = evaluate((tuple(late), window))
        self.assertEqual(report.reason, "HOLDOUT_NOT_ADMITTED")
        self.assertIs(report.holdout_coverage, ReplayStatus.INSUFFICIENT)

    def test_conflicting_test_versions_block_all(self):
        records, window = dataset()
        bad = replace(records[-1], candle=replace(
            records[-1].candle, source_event_id="distinct-revision", close=D("103"),
            open=D("103"), high=D("103"), low=D("103")
        ))
        report = evaluate((records + (bad,), window))
        self.assertIs(report.status, SimulationStatus.BLOCKED)
        self.assertIs(report.holdout_coverage, ReplayStatus.CONFLICTING)
        self.assertIsNone(report.selected_policy)

    def test_candidate_ties_preserve_declared_order(self):
        flat = tuple("100" for _ in range(24))
        report = evaluate(dataset(flat))
        self.assertEqual(report.selected_policy, CANDIDATES[0])
        self.assertTrue(all(s.metrics.net_change_vs_initial_quote == 0
                            for s in report.training_scores))

    def test_cost_stress_cannot_reduce_either_fee_or_slippage(self):
        with self.assertRaises(ValueError):
            replace(PLAN, stress_cases=(DeclaredStress(
                "bad", CostAssumptions(D("9"), D("50"))),))
        with self.assertRaises(ValueError):
            replace(PLAN, stress_cases=(DeclaredStress(
                "bad", CostAssumptions(D("20"), D("4"))),))
        with self.assertRaises(ValueError):
            replace(PLAN, stress_cases=(DeclaredStress("same", BASELINE),))
        with self.assertRaises(ValueError):
            replace(PLAN, stress_cases=(DeclaredStress(
                "changed-filter", CostAssumptions(D("20"), D("15"), D("10"))),))

    def test_reject_duplicate_stress_labels_and_candidates(self):
        with self.assertRaises(ValueError):
            replace(PLAN, stress_cases=(STRESSES[0], STRESSES[0]))
        with self.assertRaises(ValueError):
            replace(PLAN, candidates=(CANDIDATES[0], CANDIDATES[0]))

    def test_plan_rejects_short_holdout_without_warmup(self):
        with self.assertRaisesRegex(ValueError, "warmup"):
            replace(PLAN, holdout_slots=6)
        with self.assertRaisesRegex(ValueError, "warmup"):
            replace(PLAN, train_slots=6)

    def test_reject_mismatched_total_and_late_asof(self):
        records, window = dataset()
        with self.assertRaisesRegex(ValueError, "match plan"):
            evaluate_sealed_holdout(records, replace(window, end=window.end + STEP), PLAN)
        with self.assertRaisesRegex(ValueError, "match plan"):
            evaluate_sealed_holdout(records, replace(window, as_of=window.end + STEP), PLAN)

    def test_reject_float_cash_invalid_slots_or_unsized_parameters(self):
        for invalid in (200.0, D("-1"), D(0), D("NaN")):
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                replace(PLAN, initial_quote_cash=invalid)
        for invalid in (True, 0, "12"):
            with self.subTest(slots=invalid), self.assertRaises(ValueError):
                replace(PLAN, train_slots=invalid)
        with self.assertRaisesRegex(ValueError, "budget"):
            replace(PLAN, train_slots=501)

    def test_reject_non_tuple_evidence_without_returning_results(self):
        records, window = dataset()
        with self.assertRaises(ValueError):
            evaluate_sealed_holdout(list(records), window, PLAN)

    def test_report_is_immutable_and_reproducible(self):
        a = evaluate()
        self.assertEqual(a, evaluate())
        with self.assertRaises(FrozenInstanceError):
            a.selected_policy = None  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
