"""TB-RES-003 C1-2: synthetic tests of the funding-carry evaluator.

Generated prices and funding only; not market data, not evidence of
profitability. Each test isolates one rule of the pre-registration.
"""
from dataclasses import replace
import unittest

import numpy as np

from research.tb_res003.carry import (
    DAY_MS, HOUR_MS, JUDGE_END_MS, SEALED_MS, CarryConfig, Market, build_signals, eligibility,
    funding_signal, gate_states, hold_mask, metrics, simulate, top_members,
)

T0 = 1_577_836_800_000 - 40 * DAY_MS        # 2019-11-22 00:00 UTC (warm-up)
START = 1_577_836_800_000                   # 2020-01-01
NOCOST = dict(spot_fee=0.0, spot_slip=0.0, perp_fee=0.0, perp_slip=0.0)


def market(days=60, symbols=("BTCUSDT",), spot=None, perp=None, mark_high=None,
           funding=None, qvol=None, t0=T0):
    """Flat 100 prices unless overridden; funding: list per symbol of (ms, rate)."""
    T, S = days * 24, len(symbols)
    grid = t0 + np.arange(T, dtype=np.int64) * HOUR_MS
    sp = np.full((T, S), 100.0) if spot is None else spot
    pp = sp.copy() if perp is None else perp
    mh = pp.copy() if mark_high is None else mark_high
    fund = funding or [every_8h(t0, days, 0.0) for _ in symbols]
    fm = tuple(np.array([m for m, _ in f], dtype=np.int64) for f in fund)
    fr = tuple(np.array([r for _, r in f], dtype=float) for f in fund)
    qv = np.ones((T, S)) if qvol is None else qvol
    return Market(tuple(symbols), grid, sp, sp, qv, pp, pp, pp, mh, pp,
                  np.ones((T, S), dtype=bool), fm, fr, "synthetic")


def every_8h(t0, days, rate):
    return [(t0 + k * 8 * HOUR_MS, rate) for k in range(days * 3)]


def run(m, cfg, start=START):
    sig = build_signals(m, cfg, start_ms=start, end_ms=int(m.grid_ms[-1]) + HOUR_MS)
    return sig, simulate(m, cfg, sig.hours, hold_mask(m, sig, cfg),
                         end_ms=int(m.grid_ms[-1]) + HOUR_MS)


BTC = CarryConfig(universe=("BTCUSDT",), **NOCOST)


class FundingTest(unittest.TestCase):
    def test_positive_funding_is_received_negative_is_paid(self):
        for rate, sign in ((0.0001, 1), (-0.0001, -1)):
            m = market(funding=[every_8h(T0, 60, rate)])
            _, res = run(m, BTC)
            q = 5_000 / 100
            # entered 2020-01-01 00:00; the entry-hour funding is not received;
            # data ends after 20 days -> 20*3 - 1 events
            expected = q * 100 * rate * (20 * 3 - 1)
            self.assertAlmostEqual(res.decomposition["funding_net"], expected, places=6)
            self.assertEqual(np.sign(res.decomposition["total_pnl"]), sign)
            self.assertAlmostEqual(res.decomposition["basis_and_price_residual"], 0, places=6)

    def test_variable_interval_each_record_counted_at_its_time(self):
        recs = every_8h(T0, 50, 0.0001)
        switch = START + 10 * DAY_MS
        recs = [r for r in recs if r[0] < switch] + [
            (switch + k * 4 * HOUR_MS, 0.0001) for k in range(6 * 10)]
        m = market(funding=[recs])
        _, res = run(m, BTC)
        self.assertEqual(res.counts["funding_events"], (10 * 3 - 1) + 60)

    def test_entry_and_exit_hour_funding_not_counted(self):
        m = market(funding=[every_8h(T0, 60, 0.001)])
        sig = build_signals(m, BTC, start_ms=START, end_ms=int(m.grid_ms[-1]) + HOUR_MS)
        hold = hold_mask(m, sig, BTC)
        hold[1:] = False                   # held exactly one day
        res = simulate(m, BTC, sig.hours, hold, end_ms=int(m.grid_ms[-1]) + HOUR_MS)
        self.assertEqual(res.counts["funding_events"], 2)   # 08:00 and 16:00 only


class BasisAndCostTest(unittest.TestCase):
    def test_basis_widening_is_a_loss_of_q_times_change(self):
        days = 60
        sp = np.full((days * 24, 1), 100.0)
        pp = sp.copy()
        pp[(START - T0) // HOUR_MS + 24 * 5:] = 101.0   # perp 1% over spot after 5 days
        m = market(spot=sp, perp=pp)
        _, res = run(m, BTC)
        self.assertAlmostEqual(res.decomposition["total_pnl"], -50 * 1.0, places=6)
        self.assertAlmostEqual(res.decomposition["basis_and_price_residual"], -50.0, places=6)

    def test_four_operations_of_cost_for_a_full_round_trip(self):
        m = market()
        cfg = replace(BTC, spot_fee=0.001, spot_slip=0.0, perp_fee=0.0005, perp_slip=0.0)
        sig = build_signals(m, cfg, start_ms=START, end_ms=int(m.grid_ms[-1]) + HOUR_MS)
        hold = hold_mask(m, sig, cfg)
        hold[2:] = False
        res = simulate(m, cfg, sig.hours, hold, end_ms=int(m.grid_ms[-1]) + HOUR_MS)
        notional = 5000 / 1.001
        self.assertAlmostEqual(res.decomposition["total_pnl"],
                               -(2 * notional * 0.001 + 2 * notional * 0.0005), places=4)


class MarginTest(unittest.TestCase):
    def _rally(self, top, days=60):
        T = days * 24
        s0 = (START - T0) // HOUR_MS
        p = np.full(T, 100.0)
        p[s0:s0 + 24 * 20] = np.linspace(100, top, 24 * 20)
        p[s0 + 24 * 20:] = top
        return p[:, None]

    def test_rebalance_restores_split_and_keeps_hedge(self):
        p = self._rally(160)
        m = market(spot=p)
        cfg = replace(BTC, leverage=2.0)
        _, res = run(m, cfg)
        self.assertGreater(res.counts["rebalances"], 0)
        self.assertEqual(res.counts["liquidations"], 0)
        self.assertAlmostEqual(res.decomposition["total_pnl"], 0, places=6)   # hedged, no cost

    def test_hourly_spike_of_mark_liquidates_and_loses_collateral(self):
        T = 60 * 24
        p = np.full((T, 1), 100.0)
        mh = p.copy()
        spike = (START - T0) // HOUR_MS + 24 * 3 + 5
        mh[spike] = 160.0                  # one hour only, mark high
        m = market(spot=p, mark_high=mh)
        cfg = replace(BTC, leverage=2.0)
        _, res = run(m, cfg)
        self.assertEqual(res.counts["liquidations"], 1)
        # collateral 3,333.33 lost: margin balance at P_liq + 1% fee
        self.assertLess(res.decomposition["total_pnl"], -3000)
        self.assertGreater(res.counts["entries"], 1)   # eligible again the next day

    def test_no_liquidation_with_leverage_one_on_same_spike(self):
        T = 60 * 24
        p = np.full((T, 1), 100.0)
        mh = p.copy()
        mh[(START - T0) // HOUR_MS + 24 * 3 + 5] = 160.0
        _, res = run(market(spot=p, mark_high=mh), BTC)
        self.assertEqual(res.counts["liquidations"], 0)


class PointInTimeTest(unittest.TestCase):
    def test_future_data_does_not_change_earlier_decisions_or_equity(self):
        rng = np.random.default_rng(1)
        T = 70 * 24
        sp = 100 * np.exp(np.cumsum(rng.normal(0, 0.002, (T, 3)), axis=0))
        fund = [[(T0 + k * 8 * HOUR_MS, float(rng.normal(0.0001, 0.0003)))
                 for k in range(70 * 3)] for _ in range(3)]
        syms = ("AAAUSDT", "BTCUSDT", "ETHUSDT")
        qv = rng.random((T, 3))
        a = market(days=70, symbols=syms, spot=sp, funding=fund, qvol=qv)
        cut = (START - T0) // HOUR_MS + 15 * 24
        sp2, qv2 = sp.copy(), qv.copy()
        sp2[cut:] *= 3.0
        qv2[cut:] = 0.0
        fund2 = [[(ms, -r if ms >= T0 + cut * HOUR_MS else r) for ms, r in f] for f in fund]
        b = market(days=70, symbols=syms, spot=sp2, funding=fund2, qvol=qv2)
        cfg = CarryConfig(universe=None, top_n=2, entry="GATED", gate_enter=0.0)
        sa, ra = run(a, cfg)
        sb, rb = run(b, cfg)
        d_cut = 15                         # decision at the cut hour sees nothing after it
        for f in ("eligible", "gated", "top", "signal"):
            np.testing.assert_array_equal(getattr(sa, f)[:d_cut + 1], getattr(sb, f)[:d_cut + 1])
        np.testing.assert_allclose(ra.equity[:d_cut], rb.equity[:d_cut])

    def test_sealed_2025_refused(self):
        m = market(days=5, t0=SEALED_MS - 2 * DAY_MS)
        with self.assertRaises(ValueError):
            build_signals(m, BTC)

    def test_judge_limit_allows_2025_2026_and_refuses_after(self):
        m = market(days=60, t0=SEALED_MS + 10 * DAY_MS)
        sig = build_signals(m, BTC, start_ms=SEALED_MS + 45 * DAY_MS,
                            end_ms=int(m.grid_ms[-1]) + HOUR_MS, limit_ms=JUDGE_END_MS)
        self.assertGreater(sig.hours.size, 0)
        late = market(days=5, t0=JUDGE_END_MS - 2 * DAY_MS)
        with self.assertRaises(ValueError):
            build_signals(late, BTC, limit_ms=JUDGE_END_MS)
        with self.assertRaises(ValueError):
            build_signals(m, BTC, limit_ms=JUDGE_END_MS + 1)


class UniverseAndGateTest(unittest.TestCase):
    def test_gate_hysteresis(self):
        sig = np.array([[0.05], [0.12], [0.05], [-0.01], [0.05], [np.nan]])
        self.assertEqual(gate_states(sig, 0.10, 0.0)[:, 0].tolist(),
                         [False, True, True, False, False, False])

    def test_seven_day_signal_annualized(self):
        m = market(funding=[every_8h(T0, 60, 0.0001)])
        h = np.array([(START - T0) // HOUR_MS])
        self.assertAlmostEqual(funding_signal(m, h)[0, 0], 21 * 0.0001 * 365 / 7)

    def test_gap_over_six_hours_makes_ineligible(self):
        sp = np.full((60 * 24, 1), 100.0)
        h = (START - T0) // HOUR_MS
        sp[h - 10:h - 3] = np.nan          # 7 missing hours inside the last 24
        m = market(spot=sp, funding=[every_8h(T0, 60, 0.0001)])
        self.assertFalse(eligibility(m, np.array([h]))[0, 0])
        sp[h - 10] = 100.0                 # 6 missing hours: allowed
        self.assertTrue(eligibility(market(spot=sp, funding=[every_8h(T0, 60, 0.0001)]),
                                    np.array([h]))[0, 0])

    def test_less_than_30_days_of_history_is_ineligible(self):
        m = market(days=60, funding=[every_8h(T0 + 15 * DAY_MS, 45, 0.0001)])
        h = np.array([(START - T0) // HOUR_MS])
        self.assertFalse(eligibility(m, h)[0, 0])

    def test_weekly_top_ranking_by_trailing_spot_volume(self):
        syms = ("AUSDT", "BUSDT", "CUSDT")
        qv = np.tile(np.array([1.0, 3.0, 2.0]), (60 * 24, 1))
        f = [every_8h(T0, 60, 0.0001)] * 3
        m = market(symbols=syms, qvol=qv, funding=f)
        sig = build_signals(m, CarryConfig(universe=None, top_n=2), start_ms=START)
        self.assertEqual(sig.top[0].tolist(), [False, True, True])

    def test_minimum_order_refused_never_rounded_up(self):
        m = market(funding=[every_8h(T0, 60, 0.0001)])
        # L = 1: perp notional = capital / 2; 100 USDT minimum on BTCUSDT
        cfg = replace(BTC, capital=199.0, min_spot=5.0, min_perp=(("BTCUSDT", 100.0),))
        _, ok = run(m, replace(cfg, capital=200.0))
        self.assertEqual(ok.counts["refused_min_order"], 0)
        _, refused = run(m, cfg)
        self.assertGreater(refused.counts["refused_min_order"], 0)
        self.assertEqual(refused.counts["entries"], 0)
        self.assertAlmostEqual(refused.equity[-1], 199.0)

    def test_metrics_shape(self):
        _, res = run(market(funding=[every_8h(T0, 60, 0.0001)]), BTC)
        out = metrics(res)
        self.assertGreater(out["annualized_return"], 0)
        self.assertEqual(out["max_drawdown"], 0.0)

    def test_top_members_only_on_monday(self):
        syms = ("AUSDT", "BUSDT")
        qv = np.tile(np.array([1.0, 2.0]), (60 * 24, 1))
        f = [every_8h(T0, 60, 0.0001)] * 2
        m = market(symbols=syms, qvol=qv, funding=f)
        h = np.array([(START - T0) // HOUR_MS])   # 2020-01-01 is a Wednesday
        elig = np.ones((1, 2), dtype=bool)
        self.assertFalse(top_members(m, h, elig, 1).any())


if __name__ == "__main__":
    unittest.main()
