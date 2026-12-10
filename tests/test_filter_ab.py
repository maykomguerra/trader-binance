"""TB-015-A: veto-only entry filter in the paper loop and the A/B comparator (synthetic)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import MappingProxyType
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_paper_loop import CANDLES, FILTERS, START, _cfg, _files, _lines  # noqa: E402
from trader_binance import filter_ab, paper_loop  # noqa: E402
from trader_binance.entry_filters import ENTRY_FILTERS  # noqa: E402
from trader_binance.filter_ab import (  # noqa: E402
    ManifestMismatch, compare_runs, ledger_economic_sha256, random_skip_null, render_report,
)
from trader_binance.paper_loop import FILTER_VETO, PaperConfig, run_paper  # noqa: E402

DAY = timedelta(days=1)


class FilterAbTest(unittest.TestCase):
    """The runs are shared by the tests (read-only after setUpClass)."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls._tmp.name)
        cls.dirs = {}
        for name, strategy, flt, capital in (
                ("a", "BUY_HOLD_BTC", None, "10000"), ("sma", "BUY_HOLD_BTC", "D4_SMA50", "10000"),
                ("pass", "BUY_HOLD_BTC", "PASS_ALL", "10000"),
                ("veto", "BUY_HOLD_BTC", "VETO_ALL", "10000"), ("cash", "CASH", None, "10000"),
                ("sma-200", "BUY_HOLD_BTC", "D4_SMA50", "200")):
            run = cls.root / name
            run_paper(_cfg(strategy, entry_filter=flt, capital=D(capital)), FILTERS, CANDLES,
                      run, dataset_sha256="SYNTHETIC")
            cls.dirs[name] = run

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    # --- the loop ----------------------------------------------------------------

    def test_config_without_filter_is_unchanged_and_unknown_filter_refused(self):
        plain = _cfg("BUY_HOLD_BTC")
        self.assertNotIn("entry_filter", plain.payload(FILTERS))
        self.assertNotEqual(plain.run_id(FILTERS),
                            _cfg("BUY_HOLD_BTC", entry_filter="PASS_ALL").run_id(FILTERS))
        with self.assertRaises(ValueError):
            _cfg("BUY_HOLD_BTC", entry_filter="KRONOS")

    def test_filter_is_only_asked_for_entries_and_every_answer_is_logged(self):
        ticks = _lines(self.dirs["sma"] / "ticks.jsonl")
        seen = 0
        for line in ticks:
            acts = line["actions"]
            for i, act in enumerate(acts):
                if act["type"] != "FILTER":
                    continue
                seen += 1
                self.assertEqual(len(act["input_sha256"]), 64)
                nxt = acts[i + 1]
                self.assertEqual(nxt["symbol"], act["symbol"])
                if act["allow"]:
                    self.assertEqual(nxt["type"], "ENTRY")
                else:
                    self.assertEqual(nxt, {"type": "ENTRY_SKIPPED", "symbol": act["symbol"],
                                           "reason": FILTER_VETO})
                    self.assertIn(FILTER_VETO, line["reasons"])
        self.assertGreater(seen, 0)
        summary = json.loads((self.dirs["sma"] / "summary.json").read_text())
        self.assertEqual(summary["entry_filter"]["name"], "D4_SMA50")
        self.assertEqual(sum(summary["entry_filter"]["decisions"].values()), seen)
        # exits are never filtered: every exit of B is a STOP_EXIT or STRATEGY_EXIT order
        orders = {o["order"]["client_order_id"]: o for o in _lines(self.dirs["sma"] / "orders.jsonl")}
        self.assertTrue(all(o["order"]["reason"] in ("ENTRY", "STOP_EXIT", "STRATEGY_EXIT")
                            for o in orders.values()))

    def test_filter_failure_is_a_veto(self):
        @dataclass(frozen=True)
        class Broken:
            name: str = "BROKEN"
            status: str = "TEST_ONLY"

            def decide(self, symbol, history):
                raise RuntimeError("model unavailable")

        registry = MappingProxyType({**ENTRY_FILTERS, "BROKEN": Broken()})
        with mock.patch.object(paper_loop, "ENTRY_FILTERS", registry), \
                tempfile.TemporaryDirectory() as tmp:
            cfg = PaperConfig("BUY_HOLD_BTC", START, START + 10 * DAY, entry_filter="BROKEN")
            run_paper(cfg, FILTERS, CANDLES, Path(tmp))
            acts = [a for t in _lines(Path(tmp) / "ticks.jsonl") for a in t["actions"]]
            filt = [a for a in acts if a["type"] == "FILTER"]
            self.assertTrue(filt)
            self.assertTrue(all(not a["allow"] and a["reason"] == "FILTER_ERROR" for a in filt))
            self.assertFalse(any(a["type"] == "ENTRY" for a in acts))

    def test_arm_b_stop_and_resume_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "b"
            cfg = _cfg("BUY_HOLD_BTC", entry_filter="D4_SMA50", capital=D("10000"))
            for stop in (START + 7 * DAY, START + 33 * DAY):
                run_paper(cfg, FILTERS, CANDLES, run, until=stop, dataset_sha256="SYNTHETIC")
            run_paper(cfg, FILTERS, CANDLES, run, dataset_sha256="SYNTHETIC")
            self.assertEqual(_files(run), _files(self.dirs["sma"]))

    # --- acceptance criteria ---------------------------------------------------------

    def test_pass_all_reproduces_arm_a(self):
        r = compare_runs(self.dirs["a"], self.dirs["pass"], null_draws=200)
        self.assertTrue(r["arms"]["ledger_identical"])
        self.assertEqual(ledger_economic_sha256(self.dirs["a"]),
                         ledger_economic_sha256(self.dirs["pass"]))
        self.assertEqual(r["counts"]["TAKEN"], r["counts"]["A_TRADES"])
        self.assertEqual(r["counts"]["ADDED"], 0)
        self.assertEqual(r["decision_cost"]["fixed_value"]["difference_quote"], "0")
        self.assertEqual(r["decision_cost"]["portfolio"]["difference_quote"], "0")
        for row in r["trades_a"]:
            self.assertEqual(row["b_quantity"], row["quantity"])
            self.assertEqual(row["b_net_pnl_quote"], row["net_pnl_quote"])

    def test_veto_all_reproduces_cash(self):
        r = compare_runs(self.dirs["a"], self.dirs["veto"], null_draws=200)
        self.assertEqual((self.dirs["veto"] / "ledger.jsonl").read_bytes(),
                         (self.dirs["cash"] / "ledger.jsonl").read_bytes())
        self.assertEqual(r["arms"]["b"]["equity_marked_quote"], "10000")
        self.assertEqual(r["arms"]["b"]["trades"], 0)
        self.assertEqual(r["counts"]["SKIPPED_BY_FILTER"], r["counts"]["A_TRADES"])
        fixed = r["decision_cost"]["fixed_value"]
        self.assertEqual(fixed["pnl_b_quote"], "0")
        self.assertEqual(D(fixed["difference_quote"]), -D(fixed["pnl_a_quote"]))
        self.assertIsNone(r["null_random_skip"]["p_value"])  # skipping all: no alternative

    def test_contributions_add_up_to_the_fixed_value_difference(self):
        for b in ("sma", "veto", "pass"):
            r = compare_runs(self.dirs["a"], self.dirs[b], null_draws=200)
            total = sum((D(x["contribution_fixed_value_quote"]) for x in r["trades_a"]), D(0))
            fixed = r["decision_cost"]["fixed_value"]
            self.assertEqual(total, D(fixed["difference_quote"]), b)
            self.assertEqual(D(fixed["pnl_b_quote"]) - D(fixed["pnl_a_quote"]), total, b)
            for x in r["trades_a"]:
                if x["in_b"] == "TAKEN":
                    self.assertEqual(D(x["contribution_fixed_value_quote"]), 0)
                else:
                    self.assertEqual(D(x["contribution_fixed_value_quote"]),
                                     -D(x["net_pnl_quote"]))

    def test_skipped_trades_carry_the_filter_reason_and_input_hash(self):
        r = compare_runs(self.dirs["a"], self.dirs["sma"], null_draws=200)
        skipped = [x for x in r["trades_a"] if x["in_b"] == "SKIPPED_BY_FILTER"]
        self.assertTrue(skipped)
        for x in skipped:
            self.assertFalse(x["filter_allow"])
            self.assertEqual(x["filter_reason"], "CLOSE_AT_OR_BELOW_SMA50")
            self.assertEqual(len(x["filter_input_sha256"]), 64)
            self.assertIn("sma50=", x["filter_input_summary"])
        ids = {x["id"] for x in skipped}
        top = r["top_skipped"]
        self.assertTrue(set(top["losses_avoided"]) | set(top["gains_missed"]) <= ids)
        self.assertEqual(r["filter"], {"name": "D4_SMA50",
                                       "status": "REJECTED_D-034_ENGINEERING_DEMO_ONLY"})
        codes = {a["code"] for a in r["alerts"]}
        self.assertIn("SAMPLE_BELOW_MINIMUM", codes)
        self.assertIn("FILTER_NOT_A_CANDIDATE", codes)

    def test_added_trades_are_flagged(self):
        real = filter_ab.extract_trades
        extra = {"symbol": "ETHUSDT", "state": "CLOSED",
                 "entry_decided_utc": "2024-02-01T00:00:00Z",
                 "entry_fill_utc": "2024-02-01T00:00:00Z", "exit_decided_utc": None,
                 "exit_fill_utc": None, "exit_reason": "STOP_EXIT", "quantity": "1",
                 "entry_price": "1", "exit_price": "1", "fees_quote": "0", "net_pnl_quote": "-5"}

        def fake(run_dir):
            trades = real(run_dir)
            return trades + [extra] if Path(run_dir) == self.dirs["pass"] else trades

        with mock.patch.object(filter_ab, "extract_trades", side_effect=fake):
            r = compare_runs(self.dirs["a"], self.dirs["pass"], null_draws=50)
        self.assertEqual(r["counts"]["ADDED"], 1)
        self.assertEqual(r["trades_added_b"][0]["symbol"], "ETHUSDT")
        self.assertIn("TRADES_ADDED_BY_ARM_B", {a["code"] for a in r["alerts"]})

    def test_different_manifests_are_refused(self):
        cases = [(self.dirs["a"], self.dirs["sma-200"], "config.capital_virtual_quote"),
                 (self.dirs["sma"], self.dirs["sma"], "arm_a_has_entry_filter"),
                 (self.dirs["a"], self.dirs["cash"], "arm_b_has_no_entry_filter")]
        for a, b, problem in cases:
            with self.assertRaises(ManifestMismatch) as ctx:
                compare_runs(a, b)
            self.assertIn(problem, str(ctx.exception))
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "b"
            run_paper(_cfg("BUY_HOLD_BTC", entry_filter="D4_SMA50"), FILTERS, CANDLES, other,
                      dataset_sha256="OTHER_DATA")
            with self.assertRaises(ManifestMismatch) as ctx:
                compare_runs(self.dirs["a"], other)
            self.assertIn("dataset_sha256", str(ctx.exception))

    def test_tampered_arm_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp) / "b"
            for f in self.dirs["sma"].iterdir():
                (b / f.name).parent.mkdir(exist_ok=True)
                (b / f.name).write_bytes(f.read_bytes())
            text = (b / "ledger.jsonl").read_text().replace('"10000"', '"10001"', 1)
            (b / "ledger.jsonl").write_text(text)
            with self.assertRaises(ManifestMismatch) as ctx:
                compare_runs(self.dirs["a"], b)
            self.assertIn("arm_b_integrity", str(ctx.exception))

    def test_report_is_deterministic_and_has_no_paths(self):
        one = render_report(self.dirs["a"], self.dirs["sma"], null_draws=300)
        two = render_report(self.dirs["a"], self.dirs["sma"], null_draws=300)
        self.assertEqual(one, two)
        self.assertNotIn(str(self.root), one)
        self.assertEqual(json.loads(one)["schema"], "TB-FILTER-AB-REPORT/v1")

    # --- null ------------------------------------------------------------------------

    def test_random_skip_null_is_seeded_and_counts_correctly(self):
        pnls = [D(x) for x in ("-10", "-5", "1", "2", "3", "20")]
        observed = D(15)  # skipping the two losers: the best possible pair
        a = random_skip_null(pnls, 2, observed, draws=2000, seed=7)
        self.assertEqual(a, random_skip_null(pnls, 2, observed, draws=2000, seed=7))
        # only the pair {-10, -5} reaches 15: 1 of 15 pairs, so p is about 1/15
        self.assertAlmostEqual(float(a["p_value"]), 1 / 15, delta=0.02)
        worst = random_skip_null(pnls, 2, D(-23), draws=500, seed=7)
        self.assertEqual(worst["p_value"], "1.000000")
        self.assertIsNone(random_skip_null(pnls, 0, D(0))["p_value"])
        self.assertIsNone(random_skip_null(pnls, 6, D(0))["p_value"])


if __name__ == "__main__":
    unittest.main()
