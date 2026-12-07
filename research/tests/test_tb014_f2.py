"""TB-014-F2: synthetic tests required by the pre-registration (section 9.2).
Synthetic prices and funding only; not evidence of profitability."""
from datetime import date, datetime, timedelta, timezone
import unittest

import numpy as np

from research.multiplicity import whites_reality_check
from research.tb012.h1 import SimConfig, panel_from_series, simulate
from research.tb014.f2 import (
    GateInputs, braked, brake_states, decision_ms, episode_table, episodes, evaluate_gates,
    f7_signal, main_targets, rolling_threshold, shifted_null, window_states,
)
from research.tests.test_tb012_h1 import _bars, _walk

START = date(2019, 9, 1)
DAY = 86_400_000
H8 = 8 * 3_600_000


def _days(n, start=START):
    return tuple(start + timedelta(days=i) for i in range(n))


def _ms(d: date, hours: int = 0) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000) \
        + hours * 3_600_000


def _panel(closes, opens=None):
    return panel_from_series({"BTCUSDT": _bars(closes, START, opens=opens)}, "syn")


class SignalTest(unittest.TestCase):
    def test_f7_excludes_records_at_and_after_the_decision_instant(self):
        days = _days(10)
        # Records every 8 h from day 0; decision of day 7 is 00:00 of day 8.
        fm = np.array([_ms(START) + k * H8 for k in range(30)], dtype=np.int64)
        fr = np.full(fm.size, 0.0001)
        f7 = f7_signal(days, fm, fr)
        # Day 7: window [00:00 day 1, 00:00 day 8) holds 21 records (day 1..7).
        self.assertAlmostEqual(f7[7], 21 * 0.0001 * 365 / 7)
        # A huge record exactly at T(7) or later does not change f7[7].
        fr2 = fr.copy()
        fr2[fm >= decision_ms(days)[7]] = 1.0
        self.assertAlmostEqual(f7_signal(days, fm, fr2)[7], f7[7])
        # ... but a record one ms before T(7) does.
        fm3 = np.append(fm[fm < decision_ms(days)[7]], decision_ms(days)[7] - 1)
        fr3 = np.append(fr[fm < decision_ms(days)[7]], 1.0)
        self.assertGreater(f7_signal(days, fm3, fr3)[7], f7[7] + 1)

    def test_f7_undefined_without_records_and_interval_not_assumed(self):
        days = _days(20)
        fm = np.array([_ms(START, 4), _ms(START + timedelta(days=1), 13)], dtype=np.int64)
        f7 = f7_signal(days, fm, np.array([0.001, 0.002]))
        self.assertAlmostEqual(f7[0], 0.001 * 365 / 7)       # one record, irregular time
        self.assertAlmostEqual(f7[1], 0.003 * 365 / 7)
        self.assertAlmostEqual(f7[6], 0.003 * 365 / 7)       # window [day 0, day 7)
        self.assertAlmostEqual(f7[7], 0.002 * 365 / 7)
        self.assertTrue(np.isnan(f7[9]))

    def test_reader_refuses_2025_funding(self):
        days = _days(5, date(2024, 12, 27))
        fm = np.array([_ms(date(2024, 12, 31), 16), _ms(date(2025, 1, 1))], dtype=np.int64)
        with self.assertRaises(ValueError):
            f7_signal(days, fm, np.array([0.0, 0.0]))


class ThresholdTest(unittest.TestCase):
    def test_p90_uses_only_prior_days_and_needs_90_values(self):
        f7 = np.arange(200, dtype=float)
        p = rolling_threshold(f7)
        self.assertTrue(np.isnan(p[:90]).all())
        self.assertAlmostEqual(p[90], np.percentile(np.arange(90.0), 90))
        # Today's value never enters its own threshold.
        f7b = f7.copy()
        f7b[150] = 1e9
        self.assertEqual(rolling_threshold(f7b)[150], p[150])

    def test_p90_skips_undefined_and_caps_at_365(self):
        f7 = np.arange(500, dtype=float)
        f7[::2] = np.nan
        p = rolling_threshold(f7)
        defined_before = lambda t: f7[:t][~np.isnan(f7[:t])]
        self.assertTrue(np.isnan(p[179]))                     # 89 defined values
        self.assertFalse(np.isnan(p[181]))                    # 90 defined values
        self.assertAlmostEqual(p[181], np.percentile(defined_before(181), 90))
        f7 = np.arange(1000, dtype=float)
        p = rolling_threshold(f7)
        self.assertAlmostEqual(p[800], np.percentile(np.arange(435.0, 800.0), 90))


class BrakeTest(unittest.TestCase):
    def test_brake_rules(self):
        f7 = np.array([5, 5, 9, np.nan, np.nan, 1, 10, np.nan, 2.0])
        p90 = np.array([np.nan, 4, 8, 8, np.nan, 8, 10, 10, 10])
        # day0 no threshold -> off; 5>=4 on; 9>=8 on; nan keeps on; no threshold -> off;
        # 1<8 off; 10>=10 on; nan keeps on; 2<10 off.
        self.assertEqual(brake_states(f7, p90).tolist(),
                         [False, True, True, True, False, False, True, True, False])

    def test_episodes(self):
        s = np.array([1, 1, 0, 0, 1, 0, 1, 1, 1], dtype=bool)
        self.assertEqual(episodes(s), [(0, 1), (4, 4), (6, 8)])
        self.assertEqual(episodes(np.zeros(4, dtype=bool)), [])


class ExecutionTest(unittest.TestCase):
    def setUp(self):
        self.n = 200
        self.c = _walk(self.n, 3)
        self.o = np.concatenate([[self.c[0]], self.c[:-1] * 1.01])  # distinct opens
        self.panel = _panel(self.c, self.o)
        self.brake = np.zeros(self.n, dtype=bool)
        self.brake[100:110] = True

    def test_trades_at_next_open_and_only_when_target_changes(self):
        cfg = SimConfig(cost=0.0, rule="h1", min_notional=0.0)
        res = simulate(self.panel, main_targets(self.panel, self.brake), 50, 150, cfg,
                       np.full(1, 1e-9))
        # Buy at open of 50 (target of 49), sell at open of 101, buy at open of 111.
        self.assertEqual(res.trades, 3)
        self.assertEqual((res.buys, res.sells), (2, 1))
        i = 101 - 50
        self.assertAlmostEqual(res.exposure[i - 1], 1.0, places=6)
        self.assertEqual(res.exposure[i], 0.0)
        # Day 101 return = open(101)/close(100) - 1 (sold at the open).
        self.assertAlmostEqual(res.returns[i], self.o[101] / self.c[100] - 1, places=9)
        self.assertEqual(res.exposure[110 - 50], 0.0)
        self.assertAlmostEqual(res.exposure[111 - 50], 1.0, places=6)

    def test_control_is_d4_times_brake(self):
        d4 = np.zeros((self.n, 1))
        d4[::3] = 1.0
        out = braked(d4, self.brake)
        self.assertTrue((out[100:110] == 0).all())
        np.testing.assert_array_equal(out[~self.brake], d4[~self.brake])

    def test_no_order_below_five_usdt_at_200(self):
        cfg = SimConfig(capital=200.0, cost=(10 + 5) / 10_000, rule="h1")
        res = simulate(self.panel, main_targets(self.panel, self.brake), 50, 150, cfg,
                       np.full(1, 1e-5))
        self.assertEqual(res.refused_min_notional, 0)
        self.assertEqual(res.trades, 3)

    def test_episode_table_reports_flat_trading_days(self):
        tab = episode_table(self.panel, self.brake, 50, 150)
        self.assertEqual(len(tab), 1)
        self.assertEqual(tab[0]["days"], 10)
        self.assertEqual(tab[0]["first_day_out"], self.panel.days[101].isoformat())
        self.assertAlmostEqual(tab[0]["btc_return"], self.c[110] / self.c[100] - 1)


class NullTest(unittest.TestCase):
    def test_shift_preserves_number_and_duration_of_episodes(self):
        n = 400
        brake = np.zeros(n, dtype=bool)
        for a, b in ((60, 70), (150, 155), (250, 280)):
            brake[a:b] = True
        seg = window_states(brake, 50, 350)
        rng = np.random.default_rng(1)
        for _ in range(50):
            k = int(rng.integers(30, seg.size - 30))
            rolled = np.roll(seg, k)
            durs = sorted(e - s for s, e in episodes(rolled))
            if rolled[0] and rolled[-1]:      # an episode split by the wrap point
                continue
            self.assertEqual(durs, sorted(e - s for s, e in episodes(seg)))

    def test_shifted_null_runs_and_is_deterministic(self):
        c = _walk(300, 5)
        panel = _panel(c)
        brake = np.zeros(300, dtype=bool)
        brake[120:130] = True
        brake[200:205] = True
        cfg = SimConfig(cost=0.0015, rule="h1")
        a1, n1 = shifted_null(panel, brake, 50, 290, cfg, 20, 20261209, np.full(1, 1e-9))
        a2, n2 = shifted_null(panel, brake, 50, 290, cfg, 20, 20261209, np.full(1, 1e-9))
        self.assertEqual(a1, a2)
        np.testing.assert_array_equal(n1, n2)
        self.assertEqual(n1.size, 20)


class GatesTest(unittest.TestCase):
    def _inputs(self, **kw):
        base = dict(main_base={"sharpe": 1.5, "max_drawdown": 0.4, "total_return": 3.0},
                    main_severe={"sharpe": 1.2, "total_return": 2.0},
                    btc_base={"sharpe": 1.0, "max_drawdown": 0.77},
                    dsr=0.97, rc_p=0.01, rc_best=0, null_p=0.02, n_episodes=9,
                    halves_main={"a": 1.0, "b": 1.0}, halves_btc={"a": 0.5, "b": 0.5},
                    refused_200=0)
        base.update(kw)
        return GateInputs(**base)

    def test_all_pass(self):
        self.assertTrue(all(evaluate_gates(self._inputs()).values()))

    def test_each_gate_fails(self):
        cases = {
            "1_severe_return_and_sharpe_positive": dict(main_severe={"sharpe": -0.1,
                                                                     "total_return": 0.5}),
            "2_sharpe_gt_btc_and_dd_le_80pct_btc": dict(
                main_base={"sharpe": 1.5, "max_drawdown": 0.62, "total_return": 3.0}),
            "3_dsr_095": dict(dsr=0.94),
            "4_reality_check_p_lt_005_and_main_best": dict(rc_best=1),
            "5_shifted_episodes_null_p_le_005": dict(null_p=0.051),
            "6_ge_8_episodes_and_beats_btc_both_halves": dict(n_episodes=7),
            "7_zero_min_refusals_at_200_usdt": dict(refused_200=1),
        }
        for gate, kw in cases.items():
            g = evaluate_gates(self._inputs(**kw))
            self.assertFalse(g[gate], gate)
            self.assertEqual(sum(not v for v in g.values()), 1, gate)

    def test_reality_check_rejects_when_control_is_best(self):
        rng = np.random.default_rng(0)
        bench = rng.normal(0.0, 0.02, 1500)
        main = bench + 0.0001
        control = bench + rng.normal(0.003, 0.002, 1500)
        rc = whites_reality_check(np.column_stack([main, control]), bench, draws=200,
                                  mean_block=20, seed=20261210)
        self.assertEqual(rc.best_index, 1)
        g = evaluate_gates(self._inputs(rc_p=rc.p_value, rc_best=rc.best_index))
        self.assertFalse(g["4_reality_check_p_lt_005_and_main_best"])


if __name__ == "__main__":
    unittest.main()
