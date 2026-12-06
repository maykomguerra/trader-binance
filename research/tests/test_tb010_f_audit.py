"""TB-010-F: synthetic probes for the methodological audit (diagnosis only).

Tests marked ``expectedFailure`` describe the CORRECT behaviour and fail on the
current code: they document confirmed defects without changing the D1/D1b
engine (this task is diagnosis only). When a later slice fixes a defect, the
test starts passing and unittest reports an "unexpected success": remove the
marker in that same PR. Synthetic data only; not evidence of profitability.
"""
import unittest

import numpy as np

from research import audit_tb010_f as A
from research.tb010 import features as F
from research.tb010.evaluate import Config, evaluate
from research.tb010.features import build_dataset
from research.tb010.panel import FIELDS, Panel
from research.tests.test_tb010_research import synthetic_panel


def _with_hole(panel: Panel, rows: slice, col: int) -> Panel:
    data = {f: a.copy() for f, a in panel.data.items()}
    for f in FIELDS:
        data[f][rows, col] = np.nan
    return Panel(panel.symbols, panel.grid_ms, data, panel.funding_ms, panel.funding_rate,
                 panel.dataset_sha256)


class CandleGapTest(unittest.TestCase):
    def setUp(self):
        self.panel = synthetic_panel(hours=24 * 60)
        self.ds = build_dataset(self.panel, 24, top_n=12)
        self.d = 10
        self.t = int(self.ds.times[self.d])

    @unittest.expectedFailure
    def test_return_after_hole_is_not_counted_as_one_hour(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        logc = np.log(F._ffill(p.data["close"]))
        r1 = np.diff(logc, axis=0, prepend=np.nan)
        # Correct: no 1 h return exists across a 6 h hole (it is a 7 h return).
        self.assertTrue(np.isnan(r1[self.t, 4]))

    @unittest.expectedFailure
    def test_hole_does_not_create_zero_returns_in_volatility(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        logc = np.log(F._ffill(p.data["close"]))
        r1 = np.diff(logc, axis=0, prepend=np.nan)
        # Correct: only 17 genuine 1 h returns exist in the last 24 rows.
        self.assertEqual(F._rolling_count(r1, 24)[self.t, 4], 17)

    def test_gap_aware_audit_copy_drops_cross_hole_returns(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        ds, aux = A.build_dataset_audit(p, 24, gap_aware=True, top_n=12)
        self.assertTrue(np.isnan(aux["r1"][self.t, 4]))
        self.assertEqual(int(np.isnan(aux["r1"][self.t - 23:self.t + 1, 4]).sum()), 7)


class EligibilityCausalityTest(unittest.TestCase):
    def setUp(self):
        self.panel = synthetic_panel(hours=24 * 60)
        self.ds = build_dataset(self.panel, 24, top_n=12)
        self.d = 10
        self.t = int(self.ds.times[self.d])

    @unittest.expectedFailure
    def test_decision_set_ignores_whether_hour_t_plus_1_exists(self):
        p = _with_hole(self.panel, slice(self.t + 1, self.t + 2), 4)
        ds = build_dataset(p, 24, top_n=12)
        np.testing.assert_array_equal(self.ds.eligible[self.d], ds.eligible[self.d])

    @unittest.expectedFailure
    def test_features_at_t_ignore_a_missing_candle_at_t_plus_1(self):
        # The existing leakage test multiplies the future by 3.7 but never
        # removes a candle, so it cannot see this path.
        p = _with_hole(self.panel, slice(self.t + 1, self.t + 2), 4)
        ds = build_dataset(p, 24, top_n=12)
        np.testing.assert_array_equal(self.ds.X[self.d], ds.X[self.d])

    def test_causal_audit_copy_separates_decision_from_execution(self):
        p = _with_hole(self.panel, slice(self.t + 1, self.t + 2), 4)
        base, _ = A.build_dataset_audit(self.panel, 24, causal_eligibility=True, top_n=12)
        ds, aux = A.build_dataset_audit(p, 24, causal_eligibility=True, top_n=12)
        np.testing.assert_array_equal(base.X[self.d], ds.X[self.d])
        self.assertTrue(ds.eligible[self.d, 4])
        self.assertFalse(aux["executable"][self.d, 4])
        self.assertTrue(np.isnan(ds.gross[self.d, 4]))   # unfillable pick -> cash

    def test_audit_copy_without_switches_is_identical(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        ref = build_dataset(p, 24, top_n=12)
        cur, _ = A.build_dataset_audit(p, 24, top_n=12)
        np.testing.assert_array_equal(ref.X, cur.X)
        np.testing.assert_array_equal(ref.eligible, cur.eligible)
        np.testing.assert_array_equal(ref.gross, cur.gross)


class PortfolioArchitectureTest(unittest.TestCase):
    def test_top_k_is_fully_invested_even_when_every_prediction_is_negative(self):
        """Documents D1/D1b design: relative ranking, no cash alternative."""
        panel = synthetic_panel(hours=24 * 500, signal=0.2)
        ds = build_dataset(panel, 24, top_n=12)
        cfg = Config(top_k=3, min_train_days=200, refit_days=60, null_draws=2)
        pred = np.where(ds.eligible, -1.0 - np.random.default_rng(0).random(ds.eligible.shape),
                        np.nan)
        pred[: len(pred) // 3] = np.nan          # no prediction before the first block
        res = evaluate(ds, panel.grid_ms, cfg, 0, pred)
        self.assertTrue(np.allclose(res.exposure, 1.0))


class DeflatedSharpeScaleTest(unittest.TestCase):
    def test_pooling_horizons_inflates_the_dsr_benchmark(self):
        """Same annual Sharpe at 4 h, 24 h and 168 h gives per-period Sharpes
        that differ by sqrt(42); pooling them inflates SR0 for short horizons."""
        from trader_binance.overfitting import expected_max_sharpe
        per = [1.0 / np.sqrt(8760 / h) for h in (4, 4, 24, 24, 168, 168)]
        pooled = expected_max_sharpe(per, 52)
        same = expected_max_sharpe([per[2] * 0.9, per[2] * 1.1], 52)
        self.assertGreater(pooled, 3 * same)


if __name__ == "__main__":
    unittest.main()
