"""TB-010-B: features are point-in-time, the walk-forward is purged, and the
evaluator finds a planted signal but not noise. Synthetic panels only; not
market data and not evidence of profitability.
"""
from pathlib import Path
import hashlib
import io
import shutil
import unittest
import uuid
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np

from research.tb010.evaluate import (
    Config, _buffered_weights, _vol_scale, evaluate, summary, walk_forward_predictions,
)
from research.tb010.features import build_dataset
from research.tb010.panel import FIELDS, HOUR_MS, Panel, load_panel

START = 1_546_300_800_000  # 2019-01-01T00:00Z


def synthetic_panel(hours=24 * 900, symbols=12, signal=0.0, seed=1) -> Panel:
    rng = np.random.default_rng(seed)
    S = symbols
    names = tuple(["BTCUSDT"] + [f"C{j:02d}USDT" for j in range(1, S)])
    taker = rng.uniform(0.4, 0.6, (hours, S))
    noise = rng.normal(0, 0.01, (hours, S))
    # Planted signal: next hour's return follows this hour's taker imbalance.
    r = noise.copy()
    r[1:] += signal * (taker[:-1] - 0.5)
    close = 100 * np.exp(np.cumsum(r, axis=0))
    open_ = np.vstack([close[:1], close[:-1]])
    qv = rng.uniform(1e6, 2e6, (hours, S))
    data = {"open": open_, "high": np.maximum(open_, close) * 1.001,
            "low": np.minimum(open_, close) * 0.999, "close": close,
            "quote_volume": qv, "taker_buy_quote": qv * taker,
            "trades": np.full((hours, S), 100.0)}
    grid = START + HOUR_MS * np.arange(hours, dtype=np.int64)
    fm = tuple(START + 8 * HOUR_MS * np.arange(hours // 8, dtype=np.int64) for _ in range(S))
    fr = tuple(rng.normal(0, 1e-4, hours // 8) for _ in range(S))
    return Panel(names, grid, data, fm, fr, "0" * 64)


class FeatureTest(unittest.TestCase):
    def test_features_at_t_ignore_everything_after_t(self):
        panel = synthetic_panel(hours=24 * 60)
        ds = build_dataset(panel, 4, top_n=10)
        d = len(ds.times) // 2
        t = int(ds.times[d])
        cut = panel.grid_ms[t] + HOUR_MS
        future = {f: a.copy() for f, a in panel.data.items()}
        for f in FIELDS:
            future[f][t + 1:] *= 3.7
        fr = tuple(np.where(m > cut, r * 50 + 1, r) for m, r in zip(panel.funding_ms, panel.funding_rate))
        changed = Panel(panel.symbols, panel.grid_ms, future, panel.funding_ms, fr, panel.dataset_sha256)
        ds2 = build_dataset(changed, 4, top_n=10)
        np.testing.assert_array_equal(ds.X[d], ds2.X[d])
        np.testing.assert_array_equal(ds.eligible[d], ds2.eligible[d])

    def test_target_is_next_open_to_open_after_horizon(self):
        panel = synthetic_panel(hours=24 * 40)
        ds = build_dataset(panel, 24, top_n=10)
        t, j = int(ds.times[3]), 2
        o = panel.data["open"]
        self.assertAlmostEqual(ds.gross[3, j], o[t + 25, j] / o[t + 1, j] - 1)

    def test_missing_exit_uses_last_close_with_penalty(self):
        panel = synthetic_panel(hours=24 * 40)
        ds0 = build_dataset(panel, 24, top_n=10)
        t, j = int(ds0.times[5]), 3
        for f in FIELDS:
            panel.data[f][t + 10:, j] = np.nan   # delisted inside the holding window
        ds = build_dataset(panel, 24, top_n=12)
        k = int(np.flatnonzero(ds.times == t)[0])
        expected = panel.data["close"][t + 9, j] / panel.data["open"][t + 1, j] * 0.98 - 1
        self.assertAlmostEqual(ds.gross[k, j], expected)

    def test_illiquid_or_short_history_not_eligible(self):
        panel = synthetic_panel(hours=24 * 60)
        panel.data["quote_volume"][:, 5] = 1.0
        for f in FIELDS:
            panel.data[f][: 24 * 50, 6] = np.nan
        ds = build_dataset(panel, 4, top_n=10)
        self.assertFalse(ds.eligible[:, 5].any())
        self.assertFalse(ds.eligible[: 10, 6].any())


class EvaluatorTest(unittest.TestCase):
    def test_walk_forward_is_purged(self):
        panel = synthetic_panel(hours=24 * 500)
        ds = build_dataset(panel, 24, top_n=12)
        cfg = Config(min_train_days=200, refit_days=60)
        seen = []

        class Spy:
            def fit(self, X, y):
                seen.append(len(y))
                self.n = X.shape[1]
                return self

            def predict(self, X):
                return np.zeros(X.shape[0])
        pred = walk_forward_predictions(ds, panel.grid_ms, cfg, Spy)
        self.assertTrue(seen and seen == sorted(seen))
        first = np.flatnonzero(~np.all(np.isnan(pred), axis=1))[0]
        gap = panel.grid_ms[ds.times[first]] - panel.grid_ms[ds.times[0]]
        self.assertGreaterEqual(gap, 200 * 24 * HOUR_MS)

    def test_planted_signal_beats_null_and_noise_does_not(self):
        cfg = Config(top_k=3, min_train_days=200, refit_days=60, null_draws=200,
                     fee_bps=0, slippage_bps=0)
        out = {}
        for name, sig in (("signal", 0.4), ("noise", 0.0)):
            panel = synthetic_panel(hours=24 * 700, signal=sig, seed=7)
            ds = build_dataset(panel, 1, top_n=12)
            res = evaluate(ds, panel.grid_ms, cfg, panel.col("BTCUSDT"))
            out[name] = summary(res, panel.grid_ms)
        self.assertLess(out["signal"]["null_p_value"], 0.01)
        self.assertGreater(out["signal"]["strategy"]["sharpe"], out["signal"]["null_sharpe_p95"])
        self.assertGreater(out["noise"]["null_p_value"], 0.01)

    def test_costs_reduce_returns(self):
        panel = synthetic_panel(hours=24 * 500, signal=0.2)
        ds = build_dataset(panel, 4, top_n=12)
        base = dict(top_k=3, min_train_days=200, refit_days=60, null_draws=10)
        free = evaluate(ds, panel.grid_ms, Config(fee_bps=0, slippage_bps=0, **base), 0)
        paid = evaluate(ds, panel.grid_ms, Config(**base), 0)
        self.assertLess(paid.strategy.sum(), free.strategy.sum())


class D1bConstructionTest(unittest.TestCase):
    def test_buffer_keeps_held_coin_inside_band_and_drops_outside(self):
        elig = np.ones((3, 6), dtype=bool)
        pred = np.array([[6, 5, 4, 3, 2, 1],      # picks 0, 1
                         [6, 3, 5, 4, 2, 1],      # 1 is rank 4: kept with buffer 4
                         [6, 1, 5, 4, 3, 2]], float)  # 1 is last: replaced by 2
        w = _buffered_weights(pred, elig, 2, 4, np.ones(3, bool))
        self.assertEqual([set(np.flatnonzero(r)) for r in w], [{0, 1}, {0, 1}, {0, 2}])
        plain = _buffered_weights(pred, elig, 2, 2, np.ones(3, bool))
        self.assertEqual(set(np.flatnonzero(plain[1])), {0, 2})

    def test_buffer_lowers_turnover_on_noisy_signal(self):
        panel = synthetic_panel(hours=24 * 500, signal=0.2)
        ds = build_dataset(panel, 24, top_n=12)
        base = dict(top_k=3, min_train_days=200, refit_days=60, null_draws=5)
        plain = evaluate(ds, panel.grid_ms, Config(**base), 0)
        band = evaluate(ds, panel.grid_ms, Config(buffer=9, **base), 0)
        self.assertLess(band.turnover.mean(), plain.turnover.mean())

    def test_vol_scale_uses_only_completed_periods(self):
        w = np.full((40, 1), 1.0)
        g = np.concatenate([np.full(20, 0.001), np.tile([0.1, -0.1], 10)])[:, None]
        scale = _vol_scale(w, g, 0.5, 30, 365)
        self.assertEqual(scale[20], 1.0)          # period 20 not yet seen at decision 20
        self.assertLess(scale[39], 1.0)
        g2 = g.copy()
        g2[30:] = 5.0                              # the future does not move earlier scales
        np.testing.assert_array_equal(scale[:31], _vol_scale(w, g2, 0.5, 30, 365)[:31])


class GeneticRulesTest(unittest.TestCase):
    def test_finds_planted_signal_and_writes_readable_rule(self):
        from research.tb010.gp import evaluate_expr, search, to_text
        panel = synthetic_panel(hours=24 * 400, signal=0.6, seed=11)
        ds = build_dataset(panel, 1, top_n=12)
        mask = np.ones(ds.times.size, dtype=bool)
        cfg = Config(top_k=3, fee_bps=0, slippage_bps=0)
        ranked, n = search(ds.X, ds.eligible, ds.gross, mask, cfg, 8760, population=40,
                           generations=6, max_depth=3, seed=1)
        best = ranked[0][1]
        text = to_text(best, ds.feature_names)
        self.assertIn("taker", text)
        self.assertGreater(ranked[0][0], 1.0)
        self.assertGreater(n, 40)
        self.assertEqual(evaluate_expr(best, ds.X).shape, ds.eligible.shape)

    def test_market_only_rule_is_refused(self):
        from research.tb010.gp import fitness
        panel = synthetic_panel(hours=24 * 60)
        ds = build_dataset(panel, 24, top_n=12)
        k = ds.feature_names.index("btc_ret_24h")
        f = fitness(("feat", k), ds.X, ds.eligible, ds.gross, Config(top_k=3), 365, 0.0)
        self.assertEqual(f, -np.inf)

    def test_search_never_reads_rows_outside_mask(self):
        from research.tb010.gp import search
        panel = synthetic_panel(hours=24 * 300, signal=0.3, seed=5)
        ds = build_dataset(panel, 24, top_n=12)
        mask = np.arange(ds.times.size) < ds.times.size // 2
        cfg = Config(top_k=3, buffer=6)
        a = search(ds.X, ds.eligible, ds.gross, mask, cfg, 365, population=20,
                   generations=3, seed=2)
        X2, g2 = ds.X.copy(), ds.gross.copy()
        X2[~mask] = 99.0
        g2[~mask] = 0.5
        b = search(X2, ds.eligible, g2, mask, cfg, 365, population=20, generations=3, seed=2)
        self.assertEqual([e for _, e in a[0]], [e for _, e in b[0]])

    def test_d2_windows_do_not_overlap(self):
        from research.run_tb010_d2 import CONFIRM_FROM, SELECT_FROM, windows
        t = np.arange(START, 1_735_689_600_000, 24 * HOUR_MS)
        s, v, c = windows(t, 24 * HOUR_MS)
        self.assertFalse((s & v).any() or (v & c).any() or (s & c).any())
        self.assertTrue((t[s] + 2 * 24 * HOUR_MS <= SELECT_FROM).all())
        self.assertTrue((t[v] + 2 * 24 * HOUR_MS <= CONFIRM_FROM).all())


def two_asset_panel(days=800, seed=3, drift=None) -> Panel:
    """BTCUSDT and ETHUSDT hourly closes; optional per-hour drift path (T,)."""
    rng = np.random.default_rng(seed)
    hours = days * 24
    r = rng.normal(0, 0.004, (hours, 2))
    if drift is not None:
        r += drift[:, None]
    close = 100 * np.exp(np.cumsum(r, axis=0))
    nan = np.full((hours, 2), 1.0)
    data = {f: nan.copy() for f in FIELDS}
    data["close"] = close
    grid = START + HOUR_MS * np.arange(hours, dtype=np.int64)
    empty = tuple(np.zeros(0, np.int64) for _ in range(2))
    return Panel(("BTCUSDT", "ETHUSDT"), grid, data, empty,
                 tuple(np.zeros(0) for _ in range(2)), "0" * 64)


class ExposureManagerTest(unittest.TestCase):
    def test_weights_at_day_d_ignore_later_prices(self):
        from research.tb010.exposure import ExposureConfig, target_weights
        rng = np.random.default_rng(0)
        prices = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, (400, 2)), axis=0))
        cfg = ExposureConfig(sma_days=50, vol_target=0.5, assets=("BTCUSDT", "ETHUSDT"))
        w = target_weights(prices, cfg)
        changed = prices.copy()
        changed[300:] *= 3.0
        self.assertTrue(np.array_equal(w[:300], target_weights(changed, cfg)[:300]))
        self.assertTrue((w <= 0.5 + 1e-12).all() and (w[:49] == 0).all())

    def test_trend_filter_exits_after_fall_and_vol_target_scales(self):
        from research.tb010.exposure import ExposureConfig, target_weights
        up = np.linspace(100, 200, 150)
        prices = np.concatenate([up, np.linspace(200, 120, 60)])[:, None]
        w = target_weights(prices, ExposureConfig(sma_days=20))
        self.assertEqual(w[100, 0], 1.0)
        self.assertEqual(w[-1, 0], 0.0)
        rng = np.random.default_rng(1)
        wild = 100 * np.exp(np.cumsum(0.01 + rng.normal(0, 0.08, 300)))[:, None]
        v = target_weights(wild, ExposureConfig(sma_days=20, vol_target=0.5))
        self.assertTrue((v[v > 0] < 1.0).all())
        self.assertLess(v[v > 0].mean(), 0.5)

    def test_small_rebalances_skipped_full_exit_always(self):
        from research.tb010.exposure import simulate
        target = np.array([[0.5], [0.52], [0.6], [0.0]])
        rets = np.zeros((4, 1))
        _, turnover, trades, held = simulate(target, rets, 0.001, 0.05)
        self.assertEqual(held[:, 0].tolist(), [0.5, 0.5, 0.6, 0.0])
        self.assertEqual(trades, 3)
        self.assertAlmostEqual(turnover.sum(), 1.2)

    def test_regime_drift_cuts_drawdown_and_test_starts_after_warmup(self):
        from research.tb010.evaluate import summary
        from research.tb010.exposure import ExposureConfig, evaluate_exposure
        days = 800
        drift = np.repeat(np.tile([0.0015, -0.0015], days // 200), 100 * 24)
        panel = two_asset_panel(days, drift=drift)
        test_from = START + 300 * 24 * HOUR_MS
        res, trades = evaluate_exposure(panel, ExposureConfig(sma_days=30, null_draws=50),
                                        test_from)
        self.assertTrue((panel.grid_ms[res.times] >= test_from).all())
        out = summary(res, panel.grid_ms)
        self.assertLess(out["strategy"]["max_drawdown"], out["btc_hold"]["max_drawdown"])
        self.assertGreater(trades, 0)
        self.assertEqual(res.null_sharpes.size, 50)


class PanelLoaderTest(unittest.TestCase):
    def test_loads_collected_layout_and_caches(self):
        root = Path.cwd() / f".tb010b-test-{uuid.uuid4().hex}"
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        folder = root / "spot_1h" / "BTCUSDT"
        folder.mkdir(parents=True)
        lines = []
        for i in range(48):
            o = START + i * HOUR_MS
            lines.append(f"{o},100,101,99,100.5,1,{o + HOUR_MS - 1},100,5,0.5,50,0")
        name = "BTCUSDT-1h-2019-01.zip"
        buf = io.BytesIO()
        with ZipFile(buf, "w", compression=ZIP_DEFLATED) as z:
            z.writestr(name[:-4] + ".csv", "\n".join(lines) + "\n")
        (folder / name).write_bytes(buf.getvalue())
        (folder / (name + ".CHECKSUM")).write_text(
            f"{hashlib.sha256(buf.getvalue()).hexdigest()}  {name}\n")
        panel = load_panel(root)
        self.assertEqual(panel.symbols, ("BTCUSDT",))
        self.assertEqual(panel.data["close"].shape, (48, 1))
        self.assertEqual(panel.data["taker_buy_quote"][0, 0], 50.0)
        self.assertTrue(list(folder.glob(".tb010b-*.npz")))
        again = load_panel(root)
        self.assertEqual(again.dataset_sha256, panel.dataset_sha256)


if __name__ == "__main__":
    unittest.main()
