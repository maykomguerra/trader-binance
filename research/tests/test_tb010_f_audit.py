"""TB-010-F: regression tests for the defects found by the methodological
audit (D-035) and fixed without changing any pre-registered parameter.
Synthetic data only; not evidence of profitability.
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

    def test_return_after_hole_is_not_counted_as_one_hour(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        r1 = F.hourly_log_returns(p.data["close"])
        # No 1 h return exists across a 6 h hole (it would be a 7 h return).
        self.assertTrue(np.isnan(r1[self.t, 4]))
        self.assertTrue(np.isnan(r1[self.t - 6:self.t, 4]).all())

    def test_hole_does_not_create_zero_returns_in_volatility(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        r1 = F.hourly_log_returns(p.data["close"])
        # Only 17 genuine 1 h returns exist in the last 24 rows.
        self.assertEqual(F._rolling_count(r1, 24)[self.t, 4], 17)

    def test_multi_hour_return_needs_an_observed_start(self):
        p = _with_hole(self.panel, slice(self.t - 24, self.t - 23), 4)
        ds = build_dataset(p, 24, top_n=12)
        base = build_dataset(self.panel, 24, top_n=12)
        k = ds.feature_names.index("ret_24h")
        self.assertEqual(ds.X[self.d, 4, k], 0.0)          # missing -> neutral rank
        self.assertNotEqual(base.X[self.d, 4, k], 0.0)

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

    def test_decision_set_ignores_whether_hour_t_plus_1_exists(self):
        p = _with_hole(self.panel, slice(self.t + 1, self.t + 2), 4)
        ds = build_dataset(p, 24, top_n=12)
        np.testing.assert_array_equal(self.ds.eligible[self.d], ds.eligible[self.d])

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

    def test_unfilled_pick_is_not_executable_and_has_no_target(self):
        p = _with_hole(self.panel, slice(self.t + 1, self.t + 2), 4)
        ds = build_dataset(p, 24, top_n=12)
        self.assertTrue(ds.eligible[self.d, 4])
        self.assertFalse(ds.executable[self.d, 4])
        self.assertTrue(np.isnan(ds.gross[self.d, 4]))

    def test_unfilled_pick_stays_in_cash_without_cost(self):
        from research.tb010.evaluate import _buffered_weights, _topk_weights
        elig = np.ones((2, 4), dtype=bool)
        exe = elig.copy()
        exe[0, 0] = False
        pred = np.array([[4, 3, 2, 1], [4, 3, 2, 1]], float)
        inv = np.ones(2, bool)
        w = _topk_weights(pred, elig, 2, inv, exe)
        self.assertEqual(w[0].tolist(), [0.0, 0.5, 0.0, 0.0])   # slot of coin 0 is cash
        b = _buffered_weights(pred, elig, 2, 4, inv, exe)
        self.assertEqual(b[0].tolist(), [0.0, 0.5, 0.0, 0.0])
        self.assertEqual(b[1].tolist(), [0.5, 0.5, 0.0, 0.0])   # coin 0 bought when fillable

    def test_fixed_build_equals_audit_copy_with_both_corrections(self):
        p = _with_hole(self.panel, slice(self.t - 6, self.t), 4)
        p = _with_hole(p, slice(self.t + 1, self.t + 2), 5)
        ref = build_dataset(p, 24, top_n=12)
        cur, _ = A.build_dataset_audit(p, 24, gap_aware=True, causal_eligibility=True, top_n=12)
        np.testing.assert_array_equal(ref.X, cur.X)
        np.testing.assert_array_equal(ref.eligible, cur.eligible)
        np.testing.assert_array_equal(ref.gross, cur.gross)


class AvailabilityTest(unittest.TestCase):
    def test_candle_closed_after_the_hour_is_not_used_at_that_decision(self):
        panel = synthetic_panel(hours=24 * 60)
        ds0 = build_dataset(panel, 24, top_n=12)
        d, j = 10, 4
        t = int(ds0.times[d])
        late = np.zeros(panel.data["close"].shape, dtype=bool)
        late[t, j] = True
        p = Panel(panel.symbols, panel.grid_ms, panel.data, panel.funding_ms,
                  panel.funding_rate, panel.dataset_sha256, late)
        ds = build_dataset(p, 24, top_n=12)
        self.assertTrue(ds0.eligible[d, j])
        self.assertFalse(ds.eligible[d, j])
        self.assertTrue(ds.eligible[d + 1, j])      # known one decision later

    def test_loader_flags_close_stamp_after_the_hour(self):
        import hashlib
        import io
        import shutil
        import uuid
        from pathlib import Path
        from zipfile import ZIP_DEFLATED, ZipFile
        from research.tb010.panel import HOUR_MS, load_panel
        from research.tests.test_tb010_research import START
        root = Path.cwd() / f".tb011a-test-{uuid.uuid4().hex}"
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        folder = root / "spot_1h" / "BTCUSDT"
        folder.mkdir(parents=True)
        lines = []
        for i in range(48):
            o = START + i * HOUR_MS
            close = o + HOUR_MS + 2397 if i == 5 else o + HOUR_MS - 1
            lines.append(f"{o},100,101,99,100.5,1,{close},100,5,0.5,50,0")
        name = "BTCUSDT-1h-2019-01.zip"
        buf = io.BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
            z.writestr(name[:-4] + ".csv", "\n".join(lines) + "\n")
        (folder / name).write_bytes(buf.getvalue())
        (folder / (name + ".CHECKSUM")).write_text(
            f"{hashlib.sha256(buf.getvalue()).hexdigest()}  {name}\n")
        for _ in range(2):  # parse, then cache
            panel = load_panel(root)
            self.assertEqual(np.flatnonzero(panel.late[:, 0]).tolist(), [5])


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


class RunnerGateTest(unittest.TestCase):
    def test_dsr_trials_are_grouped_by_horizon(self):
        from types import SimpleNamespace as NS
        from research.run_tb010_d1 import trial_sharpes_by_horizon
        rows = [{"_horizon": h, "_stats": NS(sharpe=s)}
                for h, s in ((4, 0.01), (24, 0.05), (4, 0.02), (168, 0.1))]
        self.assertEqual(trial_sharpes_by_horizon(rows), {4: [0.01, 0.02], 24: [0.05], 168: [0.1]})

    def test_gate7_uses_weights_actually_held(self):
        from research.run_tb010_d1 import top_contributor
        panel = synthetic_panel(hours=24 * 400, signal=0.2)
        ds = build_dataset(panel, 24, top_n=12)
        cfg = Config(top_k=2, buffer=6, min_train_days=200, refit_days=60, null_draws=2)
        res = evaluate(ds, panel.grid_ms, cfg, 0)
        live = np.isin(ds.times, res.times)
        contrib = (res.extra["weights"] * np.nan_to_num(ds.gross[live])).sum(axis=0)
        self.assertEqual(top_contributor(res, ds), int(np.argmax(contrib)))
        self.assertEqual(res.extra["weights"].shape, (live.sum(), len(panel.symbols)))


if __name__ == "__main__":
    unittest.main()
