"""TB-006-A: generic strategy plugin contract, evaluator equivalence, warm start.

The central acceptance test: the EMA/SMA family evaluated through the generic
plugin evaluator reproduces the TB-005-C engine bit-for-bit (intents, fills,
metrics) on many synthetic paths, including delayed receipts. All data is
fabricated; nothing here claims profitability.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
import unittest

from trader_binance.holdout_research import DeclaredStress, HoldoutPlan, evaluate_sealed_holdout
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, IntentSide, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_library import (
    REGISTRY, FamilyStatus, candidate_variants, family,
)
from trader_binance.strategy_plugin import (
    DecisionState, StrategySpec, check_spec, evaluate_strategy,
)
from trader_binance.strategy_research import (
    AlignmentResearchPolicy, evaluate_alignment_research,
)
from trader_binance.walk_forward import RollingWalkForwardPlan, evaluate_rolling_walk_forward

D = Decimal
UTC = timezone.utc
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
START = datetime(2024, 1, 1, tzinfo=UTC)
STEP = timedelta(hours=1)
COSTS = CostAssumptions(D("10"), D("5"))


def walk(seed: int, n: int) -> tuple[str, ...]:
    rng = random.Random(seed)
    price = 42000
    out = []
    for _ in range(n):
        price = max(100, price + rng.choice((-300, -120, -40, 0, 40, 120, 300)))
        out.append(str(price))
    return tuple(out)


def dataset(prices, *, late: dict[int, int] | None = None, start=START):
    late = late or {}
    evidence = []
    for i, p in enumerate(prices):
        t = start + STEP * i
        v = D(p)
        hi, lo = v + D("25"), v - D("25")
        c = Candle(PAIR, STEP, t, t + STEP, v, hi, lo, v, D("1.5"), None,
                   "TB006A_SYNTHETIC", f"b-{i}", True)
        seen = c.close_time + STEP * late.get(i, 0)
        evidence.append(CandleReceipt(c, seen, seen))
    end = start + STEP * len(prices)
    return tuple(evidence), HistoricalWindow(PAIR, STEP, start, end, end, len(prices))


@dataclass(frozen=True, slots=True)
class AlwaysIn:
    """Trivial plugin: fully exposed from the first decision."""

    base_quantity: Decimal = D("0.001")
    family: str = "always_in"
    variant_id: str = "v1"
    params: tuple = ()
    warmup_bars: int = 1

    def target_exposure(self, admitted, previous):
        return D(1)


@dataclass(frozen=True, slots=True)
class Peeker:
    """Records the latest bar it was shown, to prove no look-ahead."""

    seen: list
    base_quantity: Decimal = D("1")
    family: str = "peeker"
    variant_id: str = "v1"
    params: tuple = ()
    warmup_bars: int = 1

    def __hash__(self):
        return id(self)

    def target_exposure(self, admitted, previous):
        self.seen.append((len(admitted), admitted[-1].source_event_id))
        return None


@dataclass(frozen=True, slots=True)
class BadExposure:
    base_quantity: Decimal = D("1")
    family: str = "bad"
    variant_id: str = "v1"
    params: tuple = ()
    warmup_bars: int = 1

    def target_exposure(self, admitted, previous):
        return D("1.5")


class EquivalenceTests(unittest.TestCase):
    def test_plugin_reproduces_tb005c_engine_on_many_paths(self):
        policies = (
            AlignmentResearchPolicy(3, 4, D("0.001")),
            AlignmentResearchPolicy(2, 5, D("0.001")),
            AlignmentResearchPolicy(3, 6, D("0.001")),
            AlignmentResearchPolicy(5, 12, D("0.002")),
        )
        for seed in range(12):
            late = {seed + 3: 4} if seed % 3 == 0 else None
            evidence, window = dataset(walk(seed, 72), late=late)
            for policy in policies:
                legacy = evaluate_alignment_research(
                    evidence, window, policy, initial_quote_cash=D(200), costs=COSTS)
                plugin = evaluate_strategy(
                    evidence, window, policy, initial_quote_cash=D(200), costs=COSTS)
                with self.subTest(seed=seed, policy=policy.variant_id):
                    self.assertIs(plugin.status, SimulationStatus.COMPLETE)
                    self.assertEqual(plugin.generated_intents, legacy.generated_intents)
                    self.assertEqual(plugin.strategy, legacy.strategy)
                    self.assertEqual(plugin.strategy_metrics, legacy.strategy_metrics)
                    self.assertEqual(plugin.buy_and_hold_metrics, legacy.buy_and_hold_metrics)
                    self.assertEqual(plugin.stay_in_cash_metrics, legacy.stay_in_cash_metrics)

    def test_delayed_receipt_resets_state_like_legacy(self):
        evidence, window = dataset(walk(7, 48), late={20: 5})
        policy = AlignmentResearchPolicy(2, 5, D("1"))
        plugin = evaluate_strategy(evidence, window, policy,
                                   initial_quote_cash=D(10**6), costs=COSTS)
        states = [o.state for o in plugin.observations]
        self.assertIn(DecisionState.NOT_ADMITTED, states)
        legacy = evaluate_alignment_research(evidence, window, policy,
                                             initial_quote_cash=D(10**6), costs=COSTS)
        self.assertEqual(plugin.generated_intents, legacy.generated_intents)

    def test_walk_forward_matches_legacy_fold_metrics(self):
        prices = walk(99, 24 * 6)
        evidence, window = dataset(prices)
        plan = RollingWalkForwardPlan(HoldoutPlan(
            24, 24, tuple(family("ema_sma_crossover").registered_variants), D(200), COSTS,
            (DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),),
        ), 5)
        result = evaluate_rolling_walk_forward(evidence, window, plan)
        self.assertTrue(result.completed)
        for fold in result.folds:
            legacy = evaluate_alignment_research(
                tuple(x for x in evidence
                      if fold.report.holdout_window.start <= x.candle.open_time
                      < fold.report.holdout_window.end),
                fold.report.holdout_window, fold.report.selected_policy,
                initial_quote_cash=D(200), costs=COSTS)
            self.assertEqual(fold.selected_metrics, legacy.strategy_metrics)


class ContractTests(unittest.TestCase):
    def test_alignment_policy_is_a_strategy_spec(self):
        policy = AlignmentResearchPolicy(3, 6, D("0.001"))
        self.assertIsInstance(policy, StrategySpec)
        self.assertEqual(policy.family, "ema_sma_crossover")
        self.assertEqual(policy.variant_id, "ema3_sma6")
        self.assertEqual(policy.warmup_bars, 6)
        check_spec(policy)

    def test_non_plugins_and_bad_fields_are_refused(self):
        with self.assertRaises(ValueError):
            check_spec(object())
        with self.assertRaises(ValueError):
            check_spec(AlwaysIn(variant_id=" v1"))
        with self.assertRaises(ValueError):
            check_spec(AlwaysIn(warmup_bars=0))
        with self.assertRaises(ValueError):
            check_spec(AlwaysIn(base_quantity=D(0)))

    def test_exposure_outside_spot_bounds_is_refused(self):
        evidence, window = dataset(walk(1, 10))
        with self.assertRaises(ValueError):
            evaluate_strategy(evidence, window, BadExposure(),
                              initial_quote_cash=D(200), costs=COSTS)

    def test_strategy_never_sees_future_or_its_own_fill_bar(self):
        seen: list = []
        evidence, window = dataset(walk(3, 12))
        evaluate_strategy(evidence, window, Peeker(seen),
                          initial_quote_cash=D(200), costs=COSTS)
        self.assertEqual([n for n, _ in seen], list(range(1, 12)))
        self.assertEqual([e for _, e in seen], [f"b-{i}" for i in range(11)])

    def test_gap_blocks_without_metrics(self):
        evidence, window = dataset(walk(2, 20))
        evidence = evidence[:5] + evidence[6:]
        result = evaluate_strategy(evidence, window, AlwaysIn(),
                                   initial_quote_cash=D(200), costs=COSTS)
        self.assertIs(result.status, SimulationStatus.BLOCKED)
        self.assertIsNone(result.strategy_metrics)


class WarmStartAndBenchmarkTests(unittest.TestCase):
    def test_context_lets_long_warmup_trade_inside_short_window(self):
        prices = walk(5, 60)
        evidence, full = dataset(prices)
        test_start = START + STEP * 40
        window = HistoricalWindow(PAIR, STEP, test_start, full.end, full.end, 20)
        policy = AlignmentResearchPolicy(10, 30, D("0.001"))
        cold = evaluate_strategy(evidence, window, policy,
                                 initial_quote_cash=D(200), costs=COSTS)
        warm = evaluate_strategy(evidence, window, policy, initial_quote_cash=D(200),
                                 costs=COSTS, context_slots=40)
        self.assertTrue(all(o.state is DecisionState.WARMUP for o in cold.observations))
        self.assertTrue(all(o.state is DecisionState.DECIDED for o in warm.observations))
        # Trades only inside the window: every intent's source is a window bar.
        window_ids = {f"b-{i}" for i in range(40, 60)}
        self.assertTrue({i.source_event_id for i in warm.generated_intents} <= window_ids)

    def test_context_gap_blocks(self):
        evidence, full = dataset(walk(5, 60))
        evidence = evidence[:10] + evidence[11:]
        window = HistoricalWindow(PAIR, STEP, START + STEP * 40, full.end, full.end, 20)
        result = evaluate_strategy(evidence, window, AlwaysIn(), initial_quote_cash=D(200),
                                   costs=COSTS, context_slots=40)
        self.assertIs(result.status, SimulationStatus.BLOCKED)

    def test_full_buy_and_hold_invests_nearly_all_cash(self):
        evidence, window = dataset(walk(8, 30))
        result = evaluate_strategy(evidence, window, AlwaysIn(),
                                   initial_quote_cash=D(200), costs=COSTS)
        fill = result.buy_and_hold_full.fills[0]
        self.assertEqual(result.buy_and_hold_full.rejected, ())
        self.assertLess(result.buy_and_hold_full.final_quote_cash, fill.price_quote_per_base * D("0.00001") * 2)
        self.assertEqual(fill.base_quantity, fill.base_quantity.quantize(D("0.00001")))
        self.assertEqual(result.buy_and_hold.fills[0].base_quantity, D("0.001"))

    def test_always_in_equals_fixed_buy_and_hold(self):
        evidence, window = dataset(walk(4, 30))
        result = evaluate_strategy(evidence, window, AlwaysIn(),
                                   initial_quote_cash=D(200), costs=COSTS)
        self.assertEqual(result.strategy_metrics, result.buy_and_hold_metrics)
        self.assertEqual([i.side for i in result.generated_intents], [IntentSide.BUY])

    def test_holdout_warm_start_allows_holdout_shorter_than_warmup(self):
        evidence, full = dataset(walk(6, 48))
        policy = AlignmentResearchPolicy(5, 20, D("0.001"))
        stress = (DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),)
        with self.assertRaises(ValueError):
            HoldoutPlan(36, 12, (policy,), D(200), COSTS, stress)
        plan = HoldoutPlan(36, 12, (policy,), D(200), COSTS, stress, warm_start=True)
        report = evaluate_sealed_holdout(evidence, full, plan)
        self.assertTrue(report.completed)


class LibraryTests(unittest.TestCase):
    def test_ema_sma_family_is_archived_and_refused_as_new_candidate(self):
        entry = family("ema_sma_crossover")
        self.assertIs(entry.status, FamilyStatus.ARCHIVED)
        self.assertEqual([v.variant_id for v in entry.registered_variants],
                         ["ema3_sma4", "ema2_sma5", "ema3_sma6"])
        with self.assertRaises(ValueError):
            candidate_variants("ema_sma_crossover")
        self.assertEqual(len({e.family for e in REGISTRY}), len(REGISTRY))


if __name__ == "__main__":
    unittest.main()
