"""TB-006-B: P1 families, equity-fraction sizing, overfitting statistics, study.

All series are synthetic with KNOWN structure (trend, noise, regime switch).
Passing these tests proves mechanics, never profitability.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random
import unittest

from trader_binance.holdout_research import DeclaredStress
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, IntentSide, SimulationStatus
from trader_binance.overfitting import (
    deflated_sharpe, expected_max_sharpe, probabilistic_sharpe,
    probability_of_backtest_overfitting, sharpe_stats,
)
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_families import (
    BollingerReversion, DonchianBreakout, LongTrendFilter, RsiReversion,
    TimeSeriesMomentum, VolatilityTarget,
)
from trader_binance.strategy_library import REGISTRY, FamilyStatus, candidate_variants
from trader_binance.strategy_plugin import (
    EquityFractionSizing, check_spec, evaluate_strategy,
)
from trader_binance.variant_study import GateStatus, SegmentPlan, run_variant_study

D = Decimal
UTC = timezone.utc
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
START = datetime(2019, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
COSTS = CostAssumptions(D("10"), D("5"))
STRESS = (DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),)
UNIT = D("0.001")


def candles(closes, *, opens=None, spread=D("0.01")):
    evidence = []
    for i, close in enumerate(closes):
        c = D(str(close)).quantize(D("0.01"))
        o = D(str(opens[i])).quantize(D("0.01")) if opens else c
        t = START + DAY * i
        candle = Candle(PAIR, DAY, t, t + DAY, o, max(o, c) * (1 + spread),
                        min(o, c) * (1 - spread), c, D(1), None, "TB006B", f"d-{i}", True)
        evidence.append(CandleReceipt(candle, candle.close_time, candle.close_time))
    end = START + DAY * len(closes)
    return tuple(evidence), HistoricalWindow(PAIR, DAY, START, end, end, len(closes))


def bars(closes):
    return tuple(r.candle for r in candles(closes, spread=D(0))[0])


def noisy_trend(n, drift, vol, seed):
    rng = random.Random(seed)
    price, out = 10_000.0, []
    for _ in range(n):
        price *= 1 + rng.gauss(drift, vol)
        out.append(round(price, 2))
    return out


@dataclass(frozen=True, slots=True)
class Fixed:
    level: Decimal
    base_quantity: Decimal = UNIT
    family: str = "fixed"
    variant_id: str = "v"
    params: tuple = ()
    warmup_bars: int = 1

    def target_exposure(self, admitted, previous):
        return self.level


class SizingTests(unittest.TestCase):
    def test_full_exposure_invests_almost_all_cash(self):
        evidence, window = candles(noisy_trend(40, 0.0, 0.01, 1))
        result = evaluate_strategy(evidence, window, Fixed(D(1)), initial_quote_cash=D(200),
                                   costs=COSTS, sizing=EquityFractionSizing())
        first = result.strategy.fills[0]
        self.assertEqual(first.side, IntentSide.BUY)
        # 2% price buffer: at most ~2.2% of cash stays idle after the first buy.
        self.assertLess(first.cash_after_quote, D("4.5"))
        self.assertEqual(result.strategy.rejected, ())

    def test_half_exposure_holds_about_half_of_equity(self):
        evidence, window = candles([10_000] * 30)
        result = evaluate_strategy(evidence, window, Fixed(D("0.5")), initial_quote_cash=D(200),
                                   costs=COSTS, sizing=EquityFractionSizing())
        last = result.strategy.equity_curve[-1]
        share = last.base_quantity * last.closing_mark_quote / last.gross_equity_quote
        self.assertTrue(D("0.45") < share < D("0.51"), share)
        self.assertEqual(len(result.strategy.fills), 1)  # rebalance band stops churn

    def test_gap_beyond_buffer_is_rejected_not_resized_and_tracker_agrees(self):
        closes = [10_000] * 10
        opens = [10_000] * 10
        opens[1] = 10_500  # +5% gap right after the first decision, buffer is 2%
        evidence, window = candles(closes, opens=opens)
        result = evaluate_strategy(evidence, window, Fixed(D(1)), initial_quote_cash=D(200),
                                   costs=COSTS, sizing=EquityFractionSizing())
        self.assertEqual(len(result.strategy.rejected), 1)
        self.assertEqual(result.strategy.fills[0].side, IntentSide.BUY)

    def test_exit_to_flat_sells_everything(self):
        @dataclass(frozen=True, slots=True)
        class InThenOut(Fixed):
            def target_exposure(self, admitted, previous):
                return D(1) if len(admitted) < 5 else D(0)

        evidence, window = candles(noisy_trend(12, 0.0, 0.01, 2))
        result = evaluate_strategy(evidence, window, InThenOut(D(1)), initial_quote_cash=D(200),
                                   costs=COSTS, sizing=EquityFractionSizing())
        self.assertEqual(result.strategy.final_base_quantity, D(0))


class FamilyRuleTests(unittest.TestCase):
    def test_tsmom_follows_sign_of_trailing_return(self):
        up = bars([100, 101, 102, 103, 104])
        down = bars([104, 103, 102, 101, 100])
        rule = TimeSeriesMomentum(4, UNIT)
        self.assertEqual(rule.warmup_bars, 5)
        self.assertEqual(rule.target_exposure(up, None), 1)
        self.assertEqual(rule.target_exposure(down, None), 0)

    def test_donchian_enters_on_prior_high_and_exits_on_prior_low(self):
        rule = DonchianBreakout(3, 2, UNIT)
        flat_then_break = bars([100, 100, 100, 101])
        self.assertEqual(rule.target_exposure(flat_then_break, None), 1)
        no_break = bars([100, 105, 100, 100])
        self.assertEqual(rule.target_exposure(no_break, D(0)), 0)
        hold = bars([100, 101, 102, 101.5])
        self.assertEqual(rule.target_exposure(hold, D(1)), 1)
        exit_ = bars([100, 101, 102, 95])
        self.assertEqual(rule.target_exposure(exit_, D(1)), 0)
        with self.assertRaises(ValueError):
            DonchianBreakout(10, 10, UNIT)

    def test_trend_filter_compares_close_with_long_sma(self):
        rule = LongTrendFilter(3, UNIT)
        self.assertEqual(rule.target_exposure(bars([100, 100, 103]), None), 1)
        self.assertEqual(rule.target_exposure(bars([100, 100, 97]), None), 0)
        self.assertNotEqual(rule.family, "ema_sma_crossover")

    def test_vol_target_scales_down_only_in_high_volatility(self):
        inner = TimeSeriesMomentum(2, UNIT)
        calm = bars([100, 100.1, 100.2, 100.3, 100.4, 100.5])
        wild = bars([100, 110, 99, 112, 100, 115])
        rule = VolatilityTarget(inner, D("0.4"), 4)
        self.assertEqual(rule.target_exposure(calm, None), 1)
        scaled = rule.target_exposure(wild, None)
        self.assertTrue(D(0) < scaled < D("0.2"), scaled)
        self.assertEqual(rule.target_exposure(bars([100, 99, 98, 97, 96, 95]), None), 0)
        with self.assertRaises(ValueError):
            VolatilityTarget(inner, D("40"), 4)

    def test_registry_all_families_archived(self):
        self.assertEqual([e for e in REGISTRY if e.status is FamilyStatus.ACTIVE], [])
        active = [e for e in REGISTRY if e.family in
                  ("rsi_reversion", "bollinger_reversion", "book_reversion", "ratio_rotation")]
        for name in ("tsmom", "donchian", "trend_filter", "vol_target", "rsi_reversion",
                     "bollinger_reversion", "book_reversion", "ratio_rotation"):
            with self.assertRaises(ValueError):
                candidate_variants(name)
        ids = [(v.family, v.variant_id) for e in REGISTRY for v in e.registered_variants]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 22)
        self.assertEqual(
            [v.variant_id for e in active[:2] for v in e.registered_variants],
            ["rsi2_10_sma200", "rsi2_5_sma200", "boll20_2_sma200", "boll20_2"],
        )
        for entry in active:
            for spec in entry.registered_variants:
                check_spec(spec)
                hash(spec)


class MeanReversionRuleTests(unittest.TestCase):
    def test_rsi_reversion_enters_on_pullback_above_trend_and_exits_on_bounce(self):
        rule = RsiReversion(30, 70, 2, 8, UNIT)
        self.assertEqual(rule.warmup_bars, 8)
        rising_then_dip = bars([100, 102, 104, 106, 108, 110, 112, 109, 107.5])
        self.assertEqual(rule.target_exposure(rising_then_dip, None), 1)
        below_trend = bars([130, 125, 120, 115, 110, 108, 107, 104, 101])
        self.assertEqual(rule.target_exposure(below_trend, None), 0)
        bounce = bars([100, 102, 104, 106, 108, 110, 112, 109, 107.5, 111, 113])
        self.assertEqual(rule.target_exposure(bounce, D(1)), 0)
        still_low = bars([100, 102, 104, 106, 108, 110, 112, 109, 107.5, 106])
        self.assertEqual(rule.target_exposure(still_low, D(1)), 1)
        with self.assertRaises(ValueError):
            RsiReversion(70, 10, 2, 200, UNIT)

    def test_bollinger_enters_below_lower_band_and_exits_at_mean(self):
        # The band includes the decision bar (Bollinger's convention), so a
        # 10-bar band is used: a lone 5-bar outlier can never exceed z = 2.
        calm = [100, 101] * 6
        rule = BollingerReversion(10, D(2), None, UNIT)
        calm_then_drop = bars(calm + [90])
        self.assertEqual(rule.target_exposure(calm_then_drop, None), 1)
        self.assertEqual(rule.target_exposure(bars(calm + [99.5]), None), 0)
        self.assertEqual(rule.target_exposure(bars(calm + [90, 101]), D(1)), 0)
        self.assertEqual(rule.target_exposure(bars(calm + [90, 95]), D(1)), 1)
        filtered = BollingerReversion(10, D(2), 12, UNIT)
        self.assertEqual(filtered.target_exposure(calm_then_drop, None), 0)
        self.assertEqual(filtered.variant_id, "boll10_2_sma12")


class OverfittingStatisticsTests(unittest.TestCase):
    def test_psr_is_half_for_zero_mean_and_high_for_strong_signal(self):
        rng = random.Random(3)
        noise = [rng.gauss(0, 0.01) for _ in range(2000)]
        centered = [x - sum(noise) / len(noise) for x in noise]
        self.assertAlmostEqual(probabilistic_sharpe(sharpe_stats(centered)), 0.5, places=6)
        strong = [x + 0.002 for x in centered]
        self.assertGreater(probabilistic_sharpe(sharpe_stats(strong)), 0.99)

    def test_more_trials_raise_the_bar(self):
        rng = random.Random(4)
        series = [rng.gauss(0.0006, 0.01) for _ in range(1000)]
        stats = sharpe_stats(series)
        peers = [rng.gauss(0, 0.03) for _ in range(10)]
        self.assertEqual(expected_max_sharpe(peers, 1), 0.0)
        self.assertGreater(expected_max_sharpe(peers, 100), expected_max_sharpe(peers, 10))
        self.assertLess(deflated_sharpe(stats, peers, 100), deflated_sharpe(stats, peers, 2))

    def test_pbo_high_for_noise_low_for_persistent_skill(self):
        rng = random.Random(5)
        noise = tuple(tuple(rng.gauss(0, 0.01) for _ in range(8)) for _ in range(320))
        self.assertGreater(probability_of_backtest_overfitting(noise, 8).pbo, 0.25)
        skill = tuple(tuple(rng.gauss(0.004 if j == 0 else 0, 0.01) for j in range(8))
                      for _ in range(320))
        self.assertLess(probability_of_backtest_overfitting(skill, 8).pbo, 0.05)
        with self.assertRaises(ValueError):
            probability_of_backtest_overfitting(noise, 7)


class StudyTests(unittest.TestCase):
    PLAN = SegmentPlan(30, 30, 6, D(200), COSTS, STRESS, EquityFractionSizing(), pbo_blocks=6)
    VARIANTS = (TimeSeriesMomentum(10, UNIT), LongTrendFilter(20, UNIT),
                DonchianBreakout(20, 10, UNIT))

    def run_on(self, closes, prior=frozenset()):
        evidence, window = candles(closes)
        return run_variant_study(evidence, window, self.VARIANTS, self.PLAN,
                                 prior_variants=prior)

    def test_known_uptrend_trend_rules_make_money_and_report_gates(self):
        report = self.run_on(noisy_trend(210, 0.006, 0.01, 6))
        self.assertIs(report.status, SimulationStatus.COMPLETE)
        self.assertGreater(report.buy_hold_full_sum_net_change_quote, 0)
        for variant in report.variants:
            self.assertGreater(variant.sum_net_change_quote, 0, variant.spec.variant_id)
            self.assertEqual(len(variant.segments), 6)
            self.assertEqual(len(variant.returns), 180)
            gates = dict(variant.gates)
            self.assertIs(gates["3_costs_and_adverse_stress"], GateStatus.PASS)
            self.assertIs(gates["1_2_7_9_10_study_level"], GateStatus.NOT_EVALUATED)
        self.assertIsNotNone(report.pbo)

    def test_pure_noise_does_not_pass_deflated_sharpe(self):
        report = self.run_on(noisy_trend(210, 0.0, 0.03, 7))
        for variant in report.variants:
            self.assertIs(dict(variant.gates)["5_deflated_sharpe_ge_0.95"], GateStatus.FAIL)

    def test_ledger_trials_enter_deflation(self):
        closes = noisy_trend(210, 0.006, 0.01, 6)
        alone = self.run_on(closes)
        prior = frozenset(("ema_sma_crossover", f"v{i}") for i in range(30))
        penalized = self.run_on(closes, prior)
        self.assertEqual(alone.trials_for_deflation, 3)
        self.assertEqual(penalized.trials_for_deflation, 33)
        for a, b in zip(alone.variants, penalized.variants):
            self.assertLessEqual(b.deflated_sharpe, a.deflated_sharpe)

    def test_gap_blocks_whole_study(self):
        evidence, window = candles(noisy_trend(210, 0.006, 0.01, 6))
        evidence = evidence[:100] + evidence[101:]
        report = run_variant_study(evidence, window, self.VARIANTS, self.PLAN,
                                   prior_variants=frozenset())
        self.assertIs(report.status, SimulationStatus.BLOCKED)
        self.assertEqual(report.variants, ())

    def test_warmup_longer_than_context_plus_segment_is_refused(self):
        evidence, window = candles(noisy_trend(210, 0.0, 0.01, 8))
        with self.assertRaises(ValueError):
            run_variant_study(evidence, window, (LongTrendFilter(80, UNIT),), self.PLAN,
                              prior_variants=frozenset())


if __name__ == "__main__":
    unittest.main()
