"""TB-017-A: capital scenarios and order feasibility under the declared Spot filters."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from trader_binance.capital_scenario import (
    CAPITAL_SCENARIOS, PLANNED_REAL_SCENARIO, CapitalScenario, get_capital_scenario,
    order_feasibility,
)
from trader_binance.paper_loop import PaperConfig, run_paper

import test_paper_loop
from test_paper_loop import CANDLES, END, FILTERS, START

ROOT = Path(__file__).resolve().parents[1]
BTC = FILTERS.get("BTCUSDT")
ETH = FILTERS.get("ETHUSDT")


class ScenarioTest(unittest.TestCase):
    def test_named_scenarios(self):
        self.assertEqual(get_capital_scenario("INITIAL_100").capital_quote, D("100"))
        self.assertEqual(get_capital_scenario("PLANNED_200").capital_quote, D("200"))
        self.assertEqual(get_capital_scenario("LAB_10000").capital_quote, D("10000"))
        self.assertEqual(PLANNED_REAL_SCENARIO, "INITIAL_100")
        self.assertIn(PLANNED_REAL_SCENARIO, CAPITAL_SCENARIOS)
        with self.assertRaises(ValueError):
            get_capital_scenario("INITIAL_50")
        with self.assertRaises(TypeError):
            CAPITAL_SCENARIOS["X"] = CAPITAL_SCENARIOS["LAB_10000"]  # read-only

    def test_invalid_scenario(self):
        for bad in (D("0"), D("-1"), D("NaN"), 100):
            with self.assertRaises(ValueError):
                CapitalScenario("X", bad, "x")
        with self.assertRaises(ValueError):
            CapitalScenario(" ", D("1"), "x")


class FeasibilityTest(unittest.TestCase):
    def _f(self, filters=BTC, price="43000", capital="100", **kw):
        kw.setdefault("stop_distance_fraction", D("0.09"))
        return order_feasibility(filters, D(price), D(capital), FILTERS.costs, **kw)

    def test_minimum_order_rounds_up_to_the_step(self):
        f = self._f()
        # 5 / 43000 = 0.0001162..., ceiled to 0.00012 BTC
        self.assertEqual(f.min_order_quantity, D("0.00012"))
        self.assertEqual(f.min_order_quote, D("5.16"))
        self.assertEqual(f.step_value_quote, D("0.43"))
        self.assertGreaterEqual(f.min_order_quote, BTC.notional.min_notional)

    def test_positions_that_fit_at_100(self):
        f = self._f()
        # 100 / (5.16 x 1.0015) = 19.35
        self.assertEqual(f.max_positions_at_minimum, 19)
        self.assertGreater(f.safe_min_order_quote, f.min_order_quote)
        self.assertLessEqual(f.max_positions_at_safe_minimum, f.max_positions_at_minimum)

    def test_safe_minimum_is_still_sellable_after_the_stop(self):
        f = self._f(filters=ETH, price="4000", stop_distance_fraction=D("0.12"))
        cost = (FILTERS.costs.taker_fee_bps + FILTERS.costs.slippage_bps) / 10000
        after = f.safe_min_order_quote * (1 - D("0.12")) * (1 - cost)
        self.assertGreaterEqual(after, ETH.notional.min_notional)
        one_step_less = (f.safe_min_order_quote - f.step_value_quote) * (1 - D("0.12")) \
            * (1 - cost)
        self.assertLess(one_step_less, ETH.notional.min_notional)

    def test_risk_entry_and_capital_floor(self):
        f = self._f(price="100000", stop_distance_fraction=D("0.10"), max_position_fraction=D("0.5"))
        # 2% / 10% = 20% of 100 = 20 USDT, floored to 0.0002 BTC
        self.assertEqual(f.risk_entry_quote, D("20.00000"))
        self.assertTrue(f.risk_entry_feasible)
        self.assertEqual(f.min_capital_for_risk_entry, D("25"))
        at_floor = self._f(price="100000", capital="25", stop_distance_fraction=D("0.10"))
        self.assertTrue(at_floor.risk_entry_feasible)
        below = self._f(price="100000", capital="24.99", stop_distance_fraction=D("0.10"))
        self.assertFalse(below.risk_entry_feasible)

    def test_drawdown_cut_raises_the_floor(self):
        f = self._f(price="100000", stop_distance_fraction=D("0.12"),
                    size_cut_fraction=D("0.6"))
        self.assertGreater(f.min_capital_for_risk_entry, D("70"))  # 100 after -30% = 70
        cut70 = self._f(price="100000", capital="70", stop_distance_fraction=D("0.12"),
                        size_cut_fraction=D("0.6"))
        self.assertFalse(cut70.risk_entry_feasible)

    def test_group_cap_limits_the_entry(self):
        f = self._f(price="100000", stop_distance_fraction=D("0.01"),
                    max_position_fraction=D("0.5"))
        self.assertEqual(f.risk_entry_quote, D("50.00000"))

    def test_payload_is_json(self):
        data = json.loads(json.dumps(self._f().payload()))
        self.assertEqual(data["symbol"], "BTCUSDT")
        self.assertEqual(D(data["min_order_quote"]), D("5.16"))

    def test_invalid_inputs(self):
        for kw in ({"price": "0"}, {"capital": "-1"}):
            with self.assertRaises(ValueError):
                self._f(**kw)
        for stop in (D("0"), D("1"), D("-0.1")):
            with self.assertRaises(ValueError):
                self._f(stop_distance_fraction=stop)
        with self.assertRaises(ValueError):
            self._f(size_cut_fraction=D("1"))


class PaperRunAtScenarioTest(unittest.TestCase):
    def test_initial_100_runs_without_minimum_refusals(self):
        scenario = get_capital_scenario("INITIAL_100")
        with tempfile.TemporaryDirectory() as tmp:
            s = run_paper(PaperConfig("D4_MA50", START, END, capital=scenario.capital_quote),
                          FILTERS, CANDLES, Path(tmp) / "run")
        self.assertEqual(s["capital_virtual_quote"], "100")
        self.assertEqual(s["minimum_order_refusals"]["total"], 0)
        self.assertEqual(s["positions_below_exchange_minimum"], [])

    def test_cli_capital_scenario_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for symbol in ("BTCUSDT", "ETHUSDT"):
                for month in ("2023-11", "2023-12", "2024-01", "2024-02"):
                    test_paper_loop.CliTest._write_month(None, root / "data", CANDLES[symbol], symbol, month)
            env = {"PYTHONPATH": str(ROOT / "src"), "PATH": ""}
            out = subprocess.run(
                [sys.executable, str(ROOT / "examples" / "run_offline_paper.py"),
                 "--data-dir", str(root / "data"), "--run-dir", str(root / "run"),
                 "--strategy", "BUY_HOLD_BTC", "--end", "2024-03-01", "--warmup-from",
                 "2023-11", "--capital-scenario", "INITIAL_100"],
                capture_output=True, text=True, env=env)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("[INITIAL_100 100 USDT]", out.stdout)
            summary = json.loads((root / "run-initial_100" / "summary.json").read_text())
            self.assertEqual(summary["capital_virtual_quote"], "100")
            self.assertTrue((root / "run" / "summary.json").exists())

    def test_feasibility_cli(self):
        env = {"PYTHONPATH": str(ROOT / "src"), "PATH": ""}
        out = subprocess.run(
            [sys.executable, str(ROOT / "examples" / "capital_feasibility.py"),
             "--price", "BTCUSDT=43000", "--price", "ETHUSDT=2300"],
            capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout[:out.stdout.rindex("}") + 1])
        self.assertEqual(data["scenario"], "INITIAL_100")
        self.assertEqual([s["symbol"] for s in data["symbols"]], ["BTCUSDT", "ETHUSDT"])
        bad = subprocess.run(
            [sys.executable, str(ROOT / "examples" / "capital_feasibility.py"),
             "--price", "SOLUSDT=100"], capture_output=True, text=True, env=env)
        self.assertEqual(bad.returncode, 2)


if __name__ == "__main__":
    unittest.main()
