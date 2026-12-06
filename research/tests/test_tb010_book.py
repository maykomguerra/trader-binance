"""TB-010-F (correção): cash-aware book with the independent risk engine.
Synthetic panels only; no strategy is wired, not evidence of profitability.
"""
from decimal import Decimal
import unittest

import numpy as np

from research.tb010.book import BookConfig, mean_true_range, simulate_book, validate_targets
from research.tb010.panel import Panel
from research.tests.test_tb010_research import synthetic_panel
from trader_binance.risk_engine import RiskAction, RiskPolicy, RiskReason, RiskVerdict

DAY = 24


def _panel(days=80, seed=3) -> Panel:
    return synthetic_panel(hours=DAY * days, symbols=4, seed=seed)


def _times(panel, start_day=30, step=DAY):
    return np.arange(start_day * DAY - 1, panel.grid_ms.size - 2, step)


def _one(times, S, col, w=0.25):
    t = np.zeros((times.size, S))
    t[:, col] = w
    return t


class BookTest(unittest.TestCase):
    def test_zero_targets_mean_cash_and_no_risk_decisions(self):
        p = _panel()
        times = _times(p)
        res = simulate_book(p, times, np.zeros((times.size, 4)))
        self.assertTrue(np.all(res.equity == 10_000.0))
        self.assertTrue(np.all(res.exposure == 0.0))
        self.assertEqual(res.decisions, ())

    def test_targets_are_validated_and_rest_is_cash(self):
        with self.assertRaises(ValueError):
            validate_targets(np.full((2, 3), 0.5), (2, 3))      # 150% of equity
        with self.assertRaises(ValueError):
            validate_targets(-np.ones((2, 3)) * 0.1, (2, 3))   # short
        p = _panel()
        times = _times(p)
        res = simulate_book(p, times, _one(times, 4, 1, 0.3))
        self.assertTrue((res.cash_fraction[1:] > 0.6).all())  # 70%+ explicitly in cash

    def test_engine_only_reduces_and_caps_risk_per_trade(self):
        p = _panel()
        times = _times(p)
        res = simulate_book(p, times, _one(times, 4, 2, 1.0))
        entries = [x for x in res.decisions if x.action is RiskAction.ENTRY]
        self.assertTrue(entries)
        for x in entries:
            self.assertLessEqual(x.approved_quantity, x.requested_quantity)
            if x.verdict is not RiskVerdict.REJECTED:
                self.assertLessEqual(x.risk_quote, Decimal("0.02") * x.equity_quote + Decimal("1e-9"))
        self.assertEqual(len(res.audit), len(res.decisions))

    def test_stop_exits_at_next_open_after_close_below_stop(self):
        p = _panel()
        times = _times(p)
        d0 = int(times[0])
        crash = d0 + 10
        for f in ("open", "high", "low", "close"):
            p.data[f][crash:, 0] *= 0.5
        res = simulate_book(p, times, _one(times, 4, 0, 0.5))
        stops = [x for x in res.decisions if x.action is RiskAction.STOP_EXIT]
        self.assertTrue(stops)
        self.assertEqual(stops[0].reasons, (RiskReason.STOP_HIT_ON_CLOSE,))
        first_ms = int(p.grid_ms[crash + 1])
        self.assertEqual(int(stops[0].decided_at.timestamp() * 1000), first_ms)

    def test_monthly_lock_blocks_new_entries(self):
        p = _panel(days=60)
        times = _times(p, start_day=31)
        policy = RiskPolicy(risk_per_trade_fraction=Decimal("0.005"),
                            monthly_loss_limit_fraction=Decimal("0.005"))
        targets = np.full((times.size, 4), 0.25)
        res = simulate_book(p, times, targets, BookConfig(policy=policy))
        reasons = {r for x in res.decisions for r in x.reasons}
        self.assertIn(RiskReason.MONTHLY_LIMIT_REACHED, reasons)

    def test_below_exchange_minimum_is_refused_not_rounded_up(self):
        p = _panel()
        times = _times(p)
        cfg = BookConfig(capital=Decimal("200"), min_notional=Decimal("100"))
        res = simulate_book(p, times, _one(times, 4, 1, 0.2), cfg)   # ~40 USDT wanted
        self.assertTrue(all(x.verdict is RiskVerdict.REJECTED for x in res.decisions))
        self.assertIn(RiskReason.BELOW_EXCHANGE_MINIMUM, {r for x in res.decisions for r in x.reasons})
        self.assertTrue(np.all(res.exposure == 0.0))

    def test_missing_next_open_leaves_cash(self):
        p = _panel()
        times = _times(p)
        for f in ("open", "high", "low", "close"):
            p.data[f][int(times[0]) + 1, 3] = np.nan
        res = simulate_book(p, times, _one(times, 4, 3, 0.3))
        self.assertGreaterEqual(res.unfilled, 1)
        self.assertEqual(res.exposure[0], 0.0)

    def test_decisions_up_to_t_ignore_the_future(self):
        p = _panel()
        times = _times(p)
        k = 10
        targets = np.full((times.size, 4), 0.2)
        a = simulate_book(p, times, targets)
        future = {f: x.copy() for f, x in p.data.items()}
        for f in future:
            future[f][int(times[k]) + 1:] *= 1.9
        b = simulate_book(Panel(p.symbols, p.grid_ms, future, p.funding_ms, p.funding_rate, "x"),
                          times, targets)
        cut = int(p.grid_ms[times[k]]) + 3_600_000
        before = [(x.symbol, x.approved_quantity) for x in a.decisions
                  if x.action is RiskAction.ENTRY and x.decided_at.timestamp() * 1000 <= cut]
        after = [(x.symbol, x.approved_quantity) for x in b.decisions
                 if x.action is RiskAction.ENTRY and x.decided_at.timestamp() * 1000 <= cut]
        self.assertEqual(before, after)
        np.testing.assert_array_equal(a.equity[:k + 1], b.equity[:k + 1])

    def test_mean_true_range_uses_only_closed_rows(self):
        p = _panel()
        t = 40 * DAY - 1
        atr = mean_true_range(p, t, 0, 20, DAY)
        p.data["high"][t + 1:, 0] *= 5
        self.assertEqual(atr, mean_true_range(p, t, 0, 20, DAY))
        p.data["high"][t - 3, 0] = np.nan
        self.assertIsNone(mean_true_range(p, t, 0, 20, DAY))


if __name__ == "__main__":
    unittest.main()
