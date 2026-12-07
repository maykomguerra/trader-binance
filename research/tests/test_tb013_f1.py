"""TB-013-F1: synthetic tests required by the pre-registration (section 8.2).
Synthetic prices only; not evidence of profitability."""
from dataclasses import replace
from datetime import date, timedelta
import math
import unittest

import numpy as np

from research.tb010.exposure import ExposureConfig
from research.tb010.exposure import simulate as d4_simulate
from research.tb010.exposure import target_weights as d4_targets
from research.tb012.h1 import SimConfig, simulate
from research.tb012.h1 import panel_from_series
from research.tb013.f1 import (
    MixConfig, band_breached, evaluate_gates, half_rr, random_dates_null, rebalancing_return,
    semester_rr, shuffled_paths_null, simulate_mix, summary,
)
from research.tests.test_tb012_h1 import _bars, _walk

START = date(2020, 1, 1)
FREE = dict(cost=0.0, steps=(1e-9, 1e-9))


def _days(n, start=START):
    return tuple(start + timedelta(days=i) for i in range(n))


def _flat_opens(closes):
    """Open of each day = previous close (no overnight gap)."""
    return np.vstack([closes[:1], closes[:-1]])


class BandTest(unittest.TestCase):
    def test_band_limits_are_025_and_041667(self):
        t = np.array([1 / 3, 1 / 3, 1 / 3])
        self.assertFalse(band_breached(np.array([0.25, 1 / 3, 1 - 0.25 - 1 / 3]), t, 0.25))
        self.assertFalse(band_breached(np.array([1 / 3 * 1.25, 0.30, 1 - 1 / 3 * 1.25 - 0.30]),
                                       t, 0.25))
        self.assertTrue(band_breached(np.array([0.2499, 0.40, 0.3501]), t, 0.25))
        self.assertTrue(band_breached(np.array([0.4168, 0.30, 0.2832]), t, 0.25))
        # The cash weight counts too.
        self.assertTrue(band_breached(np.array([0.40, 0.40, 0.20]), t, 0.25))

    def test_band_triggers_only_outside_the_band(self):
        n = 30
        c = np.full((n, 2), 100.0)
        c[10:, 0] = 130.0   # BTC weight ~0.39: inside
        c[20:, 0] = 160.0   # BTC weight ~0.44: outside
        res = simulate_mix(_days(n), _flat_opens(c), c, 1, n - 1, MixConfig(**FREE))
        self.assertEqual(res.decision_rows, [20])
        self.assertEqual(res.rebalances, 1)


class ExecutionTest(unittest.TestCase):
    def test_rebalance_brings_all_three_to_one_third_without_costs(self):
        n = 30
        c = np.full((n, 2), 100.0)
        c[20:, 0] = 200.0
        res = simulate_mix(_days(n), _flat_opens(c), c, 1, n - 1, MixConfig(**FREE))
        np.testing.assert_allclose(res.weights[21], [1 / 3] * 3, atol=1e-6)

    def test_fill_at_next_open_not_decision_close(self):
        n = 30
        c = np.full((n, 2), 100.0)
        c[20:, 0] = 200.0
        o = _flat_opens(c)
        o[21, 0] = 150.0      # gap at the open after the decision
        res = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(**FREE))
        eq20 = res.equity[20]
        # Sold the BTC excess computed at the close (price 200) at the open (150).
        btc_qty = (10_000 / 3) / 100
        excess = btc_qty - eq20 / 3 / 200
        cash_after_sell = 10_000 / 3 + excess * 150
        eth_qty = (10_000 / 3) / 100
        eth_buy = eq20 / 3 / 100 - eth_qty
        expected = (cash_after_sell - eth_buy * 100) + (btc_qty - excess) * 200 + (eth_qty
                                                                                  + eth_buy) * 100
        self.assertAlmostEqual(res.equity[22], expected, places=4)
        self.assertNotAlmostEqual(res.equity[22], eq20, places=0)

    def test_without_rebalancing_equals_parked_mix(self):
        n = 400
        c = np.column_stack([_walk(n, 1), _walk(n, 2)])
        o = _flat_opens(c)
        parked = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(rule="none"))
        wide = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(band=100.0))
        self.assertEqual(wide.rebalances, 0)
        np.testing.assert_array_equal(wide.equity, parked.equity)
        self.assertEqual(rebalancing_return(wide, parked), 0.0)

    def test_order_below_five_usdt_is_refused(self):
        n = 30
        c = np.full((n, 2), 100.0)
        c[20:, 0] = 112.0   # small drift on 200 USDT, forced decision by date
        cfg = MixConfig(capital=200.0, rule="dates", dates=frozenset({22}), cost=0.0)
        res = simulate_mix(_days(n), _flat_opens(c), c, 1, n - 1, cfg)
        s = summary(res)
        self.assertGreater(s["rebalance_refused_min_notional"], 0)
        self.assertEqual(s["rebalance_orders"], 2)
        self.assertEqual(res.rebalances, 1)   # the BTC sell (~5.3 USDT) fills, ETH buy (~2.7) not

    def test_missing_candle_skips_decision_and_drops_execution(self):
        n = 40
        c = np.full((n, 2), 100.0)
        c[20:, 0] = 200.0
        c[20, 1] = np.nan                     # no ETH candle on the breach day
        o = _flat_opens(c)
        o[21] = c[19]
        res = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(**FREE))
        self.assertEqual(res.decision_rows[0], 21)
        c2 = np.full((n, 2), 100.0)
        c2[20:, 0] = 200.0
        o2 = _flat_opens(c2)
        o2[21, 1] = np.nan                    # execution day lacks the ETH open
        res2 = simulate_mix(_days(n), o2, c2, 1, n - 1, MixConfig(**FREE))
        self.assertEqual(res2.dropped, 1)
        self.assertEqual(res2.decision_rows[:2], [20, 21])

    def test_monthly_control_decides_at_month_end(self):
        n = 100
        c = np.column_stack([_walk(n, 3), _walk(n, 4)])
        days = _days(n)
        res = simulate_mix(days, _flat_opens(c), c, 1, n - 1, MixConfig(rule="monthly", **FREE))
        self.assertTrue(all(days[t + 1].day == 1 for t in res.decision_rows))
        self.assertEqual(len(res.decision_rows), 3)   # Jan, Feb, Mar ends inside 100 days


class RebalancingReturnSignTest(unittest.TestCase):
    def test_sideways_oscillation_gives_positive_rr(self):
        n = 400
        x = np.arange(n)
        c = np.column_stack([100 * (1 + 0.5 * np.sin(x / 10)), 100 * (1 + 0.5 * np.cos(x / 7))])
        o = _flat_opens(c)
        main = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig())
        parked = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(rule="none"))
        self.assertGreater(main.rebalances, 3)
        self.assertGreater(rebalancing_return(main, parked), 0)

    def test_persistent_trend_gives_negative_rr(self):
        n = 400
        x = np.arange(n)
        c = np.column_stack([100 * np.exp(0.01 * x), 100 * np.exp(-0.005 * x)])
        o = _flat_opens(c)
        main = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig())
        parked = simulate_mix(_days(n), o, c, 1, n - 1, MixConfig(rule="none"))
        self.assertLess(rebalancing_return(main, parked), 0)


class NullTest(unittest.TestCase):
    def setUp(self):
        n = 500
        self.c = np.column_stack([_walk(n, 11, vol=0.05), _walk(n, 12, vol=0.05)])
        self.o = _flat_opens(self.c)
        self.days = _days(n)
        self.n = n

    def test_random_dates_null_uses_same_count_and_is_reproducible(self):
        cfg = MixConfig()
        main = simulate_mix(self.days, self.o, self.c, 1, self.n - 1, cfg)
        a = random_dates_null(self.days, self.o, self.c, 1, self.n - 1, cfg, main.rebalances, 5, 7)
        b = random_dates_null(self.days, self.o, self.c, 1, self.n - 1, cfg, main.rebalances, 5, 7)
        np.testing.assert_array_equal(a, b)
        rng = np.random.default_rng(7)
        pool = np.arange(1, self.n - 1)
        rows = frozenset(int(x) for x in rng.choice(pool, size=main.rebalances, replace=False))
        r = simulate_mix(self.days, self.o, self.c, 1, self.n - 1,
                         replace(cfg, rule="dates", dates=rows))
        self.assertEqual(r.decisions, main.rebalances)
        parked = simulate_mix(self.days, self.o, self.c, 1, self.n - 1, replace(cfg, rule="none"))
        self.assertAlmostEqual(a[0], rebalancing_return(r, parked), places=12)

    def test_shuffled_null_is_finite_and_reproducible(self):
        a = shuffled_paths_null(self.days, self.o, self.c, 1, self.n - 1, MixConfig(), 3, 5)
        b = shuffled_paths_null(self.days, self.o, self.c, 1, self.n - 1, MixConfig(), 3, 5)
        np.testing.assert_array_equal(a, b)
        self.assertTrue(np.isfinite(a).all())


class GatesTest(unittest.TestCase):
    def test_gates_on_oscillating_market(self):
        n = 5 * 366
        x = np.arange(n)
        c = np.column_stack([100 * (1 + 0.6 * np.sin(x / 15)) * np.exp(0.0004 * x),
                             100 * (1 + 0.6 * np.cos(x / 11)) * np.exp(0.0004 * x)])
        o = _flat_opens(c)
        days = _days(n, date(2019, 12, 31))
        last = days.index(date(2024, 12, 31))
        run = {k: simulate_mix(days, o, c, 1, last, MixConfig(cost=v))
               for k, v in (("base", 0.0015), ("severe", 0.0075))}
        parked = {k: simulate_mix(days, o, c, 1, last, MixConfig(rule="none", cost=v))
                  for k, v in (("base", 0.0015), ("severe", 0.0075))}
        btc = simulate_mix(days, o, c, 1, last, MixConfig(weights=(1.0, 0.0), rule="none"))
        v200 = summary(simulate_mix(days, o, c, 1, last, MixConfig(capital=200.0)))
        g = evaluate_gates(run, parked, summary(btc), 0.99, 0.01, v200)
        self.assertEqual(set(g), {"1_severe_return_and_sharpe_positive",
                                  "2_rr_positive_base_and_severe", "3_dd_le_60pct_btc",
                                  "4_dsr_095", "5_rr_6_of_10_semesters_and_both_halves",
                                  "6_beats_random_dates_null", "7_refusals_le_5pct_at_200_usdt"})
        self.assertTrue(g["2_rr_positive_base_and_severe"])
        self.assertEqual(len(semester_rr(run["base"], parked["base"])), 10)
        self.assertEqual(set(half_rr(run["base"], parked["base"])), {"2020-2022", "2023-2024"})
        g2 = evaluate_gates(run, parked, summary(btc), 0.90, 0.20, v200)
        self.assertFalse(g2["4_dsr_095"] or g2["6_beats_random_dates_null"])


class D4ReproductionTest(unittest.TestCase):
    def test_d4_btc_sma50_matches_tb010_exposure_evaluator(self):
        n = 700
        btc = _walk(n, 21)
        ob = np.concatenate([[btc[0]], btc[:-1]])
        p = panel_from_series({"BTCUSDT": _bars(btc, opens=ob)})
        cfg = ExposureConfig(sma_days=50, vol_target=0.0, assets=("BTCUSDT",))
        prices = btc[:, None]
        w = d4_targets(prices, cfg)
        first, last = 300, n - 1
        mine = simulate(p, w, first, last, SimConfig(cost=0.0015, rule="d4"))
        rets = prices[1:] / prices[:-1] - 1
        net, _, _, _ = d4_simulate(w[first - 1:last], rets[first - 1:last], 0.0015, 0.05)
        ref = float(np.prod(1 + net) - 1)
        got = float(mine.equity[-1] / mine.equity[0] - 1)
        self.assertLess(abs(got - ref), 0.01 * (1 + abs(ref)))
        self.assertTrue(math.isfinite(got))


if __name__ == "__main__":
    unittest.main()
