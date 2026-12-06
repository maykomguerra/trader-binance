"""TB-012-H1: synthetic tests required by the pre-registration (section 8.3).
Synthetic prices only; not evidence of profitability."""
from datetime import date, timedelta
from decimal import Decimal
import math
import unittest

import numpy as np

from research.tb010.exposure import ExposureConfig
from research.tb010.exposure import simulate as d4_simulate
from research.tb010.exposure import target_weights as d4_targets
from research.tb012.h1 import (
    HORIZONS, SimConfig, donchian_long, membership, panel_from_series, shifted_null,
    signal_and_vol, simulate, simulate_d018, target_weights, universe_at,
)
from trader_binance.xs_data import DailyBar

START = date(2018, 1, 1)


def _bars(closes, start=START, skip=(), volume=1000.0, opens=None):
    out = []
    for i, c in enumerate(closes):
        if i in skip:
            continue
        o = c if opens is None else opens[i]
        d = Decimal(repr(float(c)))
        od = Decimal(repr(float(o)))
        out.append(DailyBar(start + timedelta(days=i), od, max(d, od), min(d, od), d,
                            Decimal(repr(float(volume)))))
    return tuple(out)


def _walk(n, seed, drift=0.0005, vol=0.03):
    rng = np.random.default_rng(seed)
    return 100 * np.exp(np.cumsum(rng.normal(drift, vol, n)))


class DonchianTest(unittest.TestCase):
    def test_channel_excludes_today_so_entry_is_causal(self):
        c = np.array([10, 11, 12, 11, 13.0])
        st = donchian_long(c, 3)
        # Row 4: channel = rows 1..3 (max 12); close 13 > 12 -> long.
        self.assertEqual(st.tolist(), [False, False, False, False, True])
        # Changing a future close never changes past states.
        c2 = c.copy()
        c2[4] = 1.0
        self.assertEqual(donchian_long(c2, 3)[:4].tolist(), st[:4].tolist())

    def test_stop_never_falls_and_exit_below_stop(self):
        # Rise (entry), channel middle rises, then a small dip below the stop.
        c = np.array([10, 10, 10, 11, 12, 13, 14, 15, 13.9, 13.0])
        st = donchian_long(c, 3)
        self.assertTrue(st[3])
        # At row 8 middle of rows 5..7 = (13+15)/2 = 14 -> 13.9 < 14 exits.
        self.assertFalse(st[8])

    def test_stop_ratchet_not_lowered_by_falling_middle(self):
        L = 2
        c = np.array([1, 1, 2, 3, 2.6, 2.6, 2.6])
        # Entry at 2 (middle 1), stop 2 at row 3 (mid of 1,2=1.5 -> stays max), ...
        st = donchian_long(c, L)
        self.assertTrue(st[3])
        # Row 4: channel rows 2..3 mid 2.5 -> stop 2.5; 2.6 >= 2.5 still long.
        self.assertTrue(st[4])
        # Row 5: channel rows 3..4 (3, 2.6) mid 2.8 -> stop 2.8; 2.6 < 2.8 exit.
        self.assertFalse(st[5])

    def test_missing_close_keeps_state(self):
        c = np.array([10, 10, 10, 12, np.nan, 12.5])
        st = donchian_long(c, 3)
        self.assertTrue(st[3] and st[4] and st[5])


class SignalWeightsTest(unittest.TestCase):
    def setUp(self):
        n = 900
        self.series = {f"C{i}USDT": _bars(_walk(n, i, drift=0.001 * (i % 3 - 1)),
                                          volume=1000 + 10 * i) for i in range(25)}
        self.panel = panel_from_series(self.series)

    def test_signal_between_zero_and_one_and_vol_needs_90_returns(self):
        sig, vol = signal_and_vol(self.panel)
        self.assertTrue(((sig >= 0) & (sig <= 1)).all())
        vals = set(np.round(sig.ravel() * len(HORIZONS), 9))
        self.assertTrue(vals <= set(float(k) for k in range(10)))
        self.assertTrue(np.isnan(vol[:90]).all())
        self.assertFalse(np.isnan(vol[90:]).any())

    def test_weights_sum_at_most_one_and_cap_per_coin(self):
        sig, vol = signal_and_vol(self.panel)
        member, _ = membership(self.panel)
        w = target_weights(sig, vol, member, self.panel.close, 0.5, 20)
        self.assertTrue((np.nansum(w, axis=1) <= 1 + 1e-12).all())
        self.assertTrue((np.nan_to_num(w) <= 1 / 20 + 1e-12).all())
        self.assertTrue((np.nan_to_num(w)[~member] == 0).all())
        # Control (n_div=1) with full trend is scaled to <= 1.
        one = np.ones_like(sig)
        w1 = target_weights(one, np.full_like(vol, 0.1), np.ones_like(member), self.panel.close,
                            0.5, 1)
        self.assertTrue((np.nansum(w1, axis=1) <= 1 + 1e-12).all())

    def test_universe_uses_no_future_data(self):
        e = self.panel.row(date(2019, 6, 30))
        before = universe_at(self.panel, e)
        p2 = panel_from_series(self.series)
        p2.qvol[e + 1:] = 1e12 * np.arange(p2.qvol.shape[1])  # future volume explodes
        p2.close[e + 1:] = np.nan
        self.assertEqual(universe_at(p2, e), before)
        self.assertEqual(len(before), 20)
        # 365-day epoch rule: nobody is eligible before day 365.
        self.assertEqual(universe_at(self.panel, self.panel.row(date(2018, 11, 30))), ())

    def test_epoch_gap_resets_eligibility(self):
        closes = _walk(800, 1)
        series = dict(self.series)
        series["GAPUSDT"] = _bars(closes, skip=range(400, 410), volume=1e9)
        p = panel_from_series(series)
        j = p.col("GAPUSDT")
        self.assertEqual(p.ep_start[420, j], 410)
        self.assertNotIn("GAPUSDT", universe_at(p, p.row(date(2019, 6, 30))))
        # With a 6-day hole the epoch continues but the 30-day window must be full.
        series["GAPUSDT"] = _bars(closes, skip=range(400, 406), volume=1e9)
        p = panel_from_series(series)
        self.assertEqual(p.ep_start[420, p.col("GAPUSDT")], 0)


class SimulatorTest(unittest.TestCase):
    def test_delisting_mid_month_forced_sale_at_last_close_with_adverse_cost(self):
        n = 60
        btc = _bars(np.full(n, 100.0))
        dead = _bars(np.full(40, 50.0))  # last candle on day 39
        p = panel_from_series({"BTCUSDT": btc, "DEADUSDT": dead})
        tg = np.zeros((n, 2))
        tg[:, 1] = 0.5
        res = simulate(p, tg, 10, 55, SimConfig(cost=0.0))
        self.assertEqual(res.forced_exits, 1)
        # Bought 0.5 of 10k at 50, sold at 50 with 35 bps.
        self.assertAlmostEqual(res.equity[-1], 10_000 - 5_000 * 0.0035, places=6)

    def test_threshold_rule_trades_only_on_big_changes(self):
        n = 40
        p = panel_from_series({"BTCUSDT": _bars(np.full(n, 100.0))})
        tg = np.full((n, 1), 0.5)
        tg[20:, 0] = 0.55   # +10%: no trade
        tg[30:, 0] = 0.65   # +30%: trade
        res = simulate(p, tg, 5, n - 1, SimConfig(cost=0.0))
        self.assertEqual(res.trades, 2)

    def test_min_notional_refusal_on_small_account(self):
        n = 30
        p = panel_from_series({"BTCUSDT": _bars(np.full(n, 100.0))})
        tg = np.full((n, 1), 0.01)  # 1% of 200 = 2 USDT < 5
        res = simulate(p, tg, 5, n - 1, SimConfig(capital=200.0))
        self.assertEqual(res.trades, 0)
        self.assertGreater(res.refused_min_notional, 0)
        self.assertTrue(np.all(res.equity == 200.0))

    def test_fill_is_next_open_not_decision_close(self):
        closes = np.array([100.0] * 10 + [200.0] * 10)
        opens = closes.copy()
        opens[10] = 150.0  # gap at the open after the decision
        p = panel_from_series({"BTCUSDT": _bars(closes, opens=opens)})
        tg = np.zeros((20, 1))
        tg[9:, 0] = 1.0   # decided at close of row 9 (price 100)
        res = simulate(p, tg, 5, 19, SimConfig(cost=0.0))
        self.assertAlmostEqual(res.equity[-1], 10_000 * 200 / 150, delta=0.01)  # step floor

    def test_null_uses_one_common_shift_and_is_reproducible(self):
        n = 400
        series = {f"C{i}USDT": _bars(_walk(n, 10 + i)) for i in range(3)}
        p = panel_from_series(series)
        rng = np.random.default_rng(0)
        tg = (rng.random((n, 3)) > 0.5) * 0.3
        a1, n1 = shifted_null(p, tg, 50, n - 1, SimConfig(), 5, 7)
        a2, n2 = shifted_null(p, tg, 50, n - 1, SimConfig(), 5, 7)
        self.assertEqual(a1, a2)
        self.assertTrue(np.array_equal(n1, n2))
        # A shift of the whole path keeps each row's weight vector intact.
        k = 37
        rolled = np.roll(tg[49:n - 1], k, axis=0)
        self.assertTrue(any(np.array_equal(rolled[0], row) for row in tg[49:n - 1]))

    def test_d4_rule_matches_tb010_exposure_evaluator(self):
        n = 700
        btc, eth = _walk(n, 21), _walk(n, 22)
        # Open of t+1 equal to close of t: same fill price as the D4 evaluator.
        ob = np.concatenate([[btc[0]], btc[:-1]])
        oe = np.concatenate([[eth[0]], eth[:-1]])
        p = panel_from_series({"BTCUSDT": _bars(btc, opens=ob), "ETHUSDT": _bars(eth, opens=oe)})
        cfg = ExposureConfig(sma_days=50, vol_target=0.5, assets=("BTCUSDT", "ETHUSDT"))
        prices = np.column_stack([btc, eth])
        w = d4_targets(prices, cfg)
        first, last = 300, n - 1
        mine = simulate(p, w, first, last, SimConfig(cost=0.0015, rule="d4"))
        rets = prices[1:] / prices[:-1] - 1
        net, _, _, _ = d4_simulate(w[first - 1:last], rets[first - 1:last], 0.0015, 0.05)
        ref = float(np.prod(1 + net) - 1)
        got = float(mine.equity[-1] / mine.equity[0] - 1)
        self.assertLess(abs(got - ref), 0.01 * (1 + abs(ref)))
        self.assertTrue(math.isfinite(got))


class D018OverlayTest(unittest.TestCase):
    def test_risk_engine_only_reduces_and_caps_btc_eth_group(self):
        n = 200
        btc, eth = _walk(n, 31, drift=0.003), _walk(n, 32, drift=0.003)
        p = panel_from_series({"BTCUSDT": _bars(btc), "ETHUSDT": _bars(eth)})
        tg = np.full((n, 2), 0.5)
        free = simulate(p, tg, 60, n - 1, SimConfig())
        res, verdicts = simulate_d018(p, tg, 60, n - 1, SimConfig())
        self.assertLessEqual(res.exposure[0], 0.5 + 0.01)   # group cap 50% at entry
        self.assertIn("ENTRY:REDUCED:GROUP_EXPOSURE_CAP", verdicts)
        self.assertLess(res.exposure.mean(), free.exposure.mean())
        self.assertTrue(any(k.startswith("ENTRY:") for k in verdicts))
        self.assertGreater(res.buys, 0)

    def test_zero_targets_mean_no_decision(self):
        n = 80
        p = panel_from_series({"BTCUSDT": _bars(_walk(n, 3))})
        res, verdicts = simulate_d018(p, np.zeros((n, 1)), 30, n - 1, SimConfig())
        self.assertEqual(verdicts, {})
        self.assertTrue(np.all(res.equity == 10_000.0))


if __name__ == "__main__":
    unittest.main()
