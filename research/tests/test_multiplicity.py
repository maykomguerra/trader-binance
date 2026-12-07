"""D-046: synthetic tests of White's Reality Check and the Rademacher Anti-Serum.

Generated returns only; not market data and not evidence of profitability.
"""
import math
import unittest

import numpy as np

from research.breakeven import breakeven_from_decomposition
from research.multiplicity import (
    rademacher_complexity, ras_sharpe, stationary_bootstrap_indices, whites_reality_check,
)


def noise(T=1500, N=8, seed=1, scale=0.01):
    return np.random.default_rng(seed).normal(0.0, scale, (T, N))


class BootstrapTest(unittest.TestCase):
    def test_indices_in_range_and_blocks_follow_mean_length(self):
        rng = np.random.default_rng(3)
        idx = stationary_bootstrap_indices(5000, 10.0, rng)
        self.assertEqual(idx.shape, (5000,))
        self.assertTrue(((idx >= 0) & (idx < 5000)).all())
        breaks = np.sum(idx[1:] != (idx[:-1] + 1) % 5000) + 1
        self.assertAlmostEqual(5000 / breaks, 10.0, delta=1.5)

    def test_block_one_is_iid_resampling(self):
        idx = stationary_bootstrap_indices(2000, 1.0, np.random.default_rng(4))
        consecutive = np.mean(idx[1:] == (idx[:-1] + 1) % 2000)
        self.assertLess(consecutive, 0.01)


class RealityCheckTest(unittest.TestCase):
    def test_no_skill_is_not_significant(self):
        rc = whites_reality_check(noise(), 0.0, draws=500, seed=7)
        self.assertGreater(rc.p_value, 0.05)
        self.assertEqual(rc.variants, 8)

    def test_one_real_edge_is_found(self):
        x = noise()
        x[:, 5] += 0.002                       # Sharpe 0.2 per period, T = 1500
        rc = whites_reality_check(x, 0.0, draws=500, seed=7)
        self.assertLess(rc.p_value, 0.01)
        self.assertEqual(rc.best_index, 5)

    def test_benchmark_is_subtracted(self):
        x = noise()
        x[:, 5] += 0.002
        rc = whites_reality_check(x, 0.003, draws=500, seed=7)   # edge below benchmark
        self.assertGreater(rc.p_value, 0.5)
        series = whites_reality_check(x, np.full(1500, 0.003), draws=500, seed=7)
        self.assertEqual(rc.p_value, series.p_value)

    def test_duplicated_variant_does_not_change_the_test(self):
        x = noise(N=4)
        x[:, 0] += 0.0008
        a = whites_reality_check(x, 0.0, draws=300, seed=2)
        b = whites_reality_check(np.column_stack([x, x[:, 0]]), 0.0, draws=300, seed=2)
        self.assertEqual(a.statistic, b.statistic)
        self.assertEqual(a.p_value, b.p_value)

    def test_more_noise_variants_raise_the_p_value(self):
        x = noise(N=60, seed=5)
        x[:, 0] += 0.0006
        one = whites_reality_check(x[:, :1], 0.0, draws=500, seed=1)
        many = whites_reality_check(x, 0.0, draws=500, seed=1)
        self.assertGreaterEqual(many.p_value, one.p_value)

    def test_rejects_non_finite(self):
        x = noise()
        x[3, 2] = np.nan
        with self.assertRaises(ValueError):
            whites_reality_check(x, 0.0, draws=10)


class RademacherTest(unittest.TestCase):
    def test_identical_columns_add_no_complexity(self):
        x = noise(N=1)
        one = rademacher_complexity(x, draws=2000, seed=1)
        same = rademacher_complexity(np.repeat(x, 6, axis=1), draws=2000, seed=1)
        self.assertAlmostEqual(one, same, places=12)

    def test_more_distinct_columns_more_complexity_below_massart(self):
        T = 1000
        r2 = rademacher_complexity(noise(T, 2), draws=3000, seed=1)
        r50 = rademacher_complexity(noise(T, 50), draws=3000, seed=1)
        self.assertGreater(r50, r2)
        self.assertLess(r50, math.sqrt(2 * math.log(50) / T) * 1.05)

    def test_constant_column_contributes_zero(self):
        x = np.zeros((500, 1))
        self.assertEqual(rademacher_complexity(x, draws=100, seed=1), 0.0)

    def test_ras_bound_is_sharpe_minus_the_three_penalties(self):
        x = noise(T=1827, N=12)
        x[:, 0] += 0.003
        ras = ras_sharpe(x, delta=0.05, draws=2000, seed=3)
        T, N = 1827, 12
        est = 3 * math.sqrt(2 * math.log(2 / 0.05) / T)
        union = math.sqrt(2 * math.log(2 * N / 0.05) / T)
        self.assertAlmostEqual(ras.estimation_penalty, est, places=12)
        self.assertAlmostEqual(ras.union_penalty, union, places=12)
        sr0 = x[:, 0].mean() / x[:, 0].std(ddof=1)
        self.assertAlmostEqual(ras.sharpe[0], sr0, places=12)
        self.assertAlmostEqual(ras.lower_bound[0],
                               sr0 - 2 * ras.complexity - est - union, places=12)
        ann = ras.annualized(365)
        self.assertAlmostEqual(ann["fixed_penalties"], (est + union) * math.sqrt(365), places=9)
        # with five years of days the fixed penalties alone exceed 5 Sharpe/yr (D-046)
        self.assertGreater(ann["fixed_penalties"], 5.0)


DEC = {"spot_fees": 30.0, "perp_fees": 10.0, "slippage": 10.0, "liquidation_loss": 0.0,
       "basis_and_price_residual": -5.0, "funding_net": 1005.0, "total_pnl": 950.0}


class BreakevenTest(unittest.TestCase):
    def test_identity_and_multipliers(self):
        b = breakeven_from_decomposition(DEC, 10_000.0, 365, 0.0)
        self.assertAlmostEqual(b["identity_error_usdt"], 0.0)
        self.assertAlmostEqual(b["price_plus_funding"]["k_zero"], 1000.0 / 50.0)
        self.assertAlmostEqual(b["price_only"]["k_zero"], -0.1)

    def test_target_four_percent_over_one_year(self):
        b = breakeven_from_decomposition(DEC, 10_000.0, 365, 0.04)
        self.assertAlmostEqual(b["price_plus_funding"]["k_target"], (1000.0 - 400.0) / 50.0)

    def test_liquidation_counts_on_the_price_side(self):
        dec = dict(DEC, liquidation_loss=100.0, basis_and_price_residual=95.0)
        b = breakeven_from_decomposition(dec, 10_000.0, 365, 0.0)
        self.assertAlmostEqual(b["gross_price_only_usdt"], -5.0)

    def test_no_costs_is_undefined(self):
        dec = dict(DEC, spot_fees=0.0, perp_fees=0.0, slippage=0.0, total_pnl=1000.0)
        self.assertIsNone(breakeven_from_decomposition(dec, 1.0, 1)["price_only"]["k_zero"])


if __name__ == "__main__":
    unittest.main()
