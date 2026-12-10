"""TB-011-E: simulated account report built from the paper-run files."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal as D
from pathlib import Path

from test_paper_loop import CANDLES, FILTERS, _cfg, _files

from trader_binance.ledger import FinancialLedger
from trader_binance.paper_loop import KILL_FILE, run_paper
from trader_binance.paper_report import REPORT_SCHEMA, build_paper_report

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "examples" / "export_paper_report.py"


def _codes(report: dict) -> set[str]:
    return {a["code"] for a in report["alerts"]}


class PaperReportTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, name: str, strategy: str = "D4_MA50", **kw) -> tuple[Path, dict]:
        run = self.root / name
        return run, run_paper(_cfg(strategy, **kw), FILTERS, CANDLES, run)

    def test_numbers_match_ledger_replay_and_summary(self):
        run, summary = self._run("d4")
        before = _files(run)
        r = build_paper_report(run)
        self.assertEqual(_files(run), before)  # read-only
        self.assertEqual(r["schema"], REPORT_SCHEMA)
        self.assertTrue(r["simulated"])
        self.assertEqual(r["mode"], "OFFLINE_SIMULATION")
        self.assertIn("SIMULADO", r["notice"])
        self.assertTrue(r["integrity"]["chains_verified"])
        self.assertTrue(r["integrity"]["summary_heads_match"])
        self.assertTrue(r["reconciliation"]["matches"])
        ledger = FinancialLedger.open(run / "ledger.jsonl")
        a = r["account"]
        self.assertEqual(D(a["equity_marked_quote"]), ledger.equity)
        self.assertEqual(D(a["cash_quote"]), ledger.cash)
        self.assertEqual(D(a["fees"]["estimated_quote"]), ledger.fees_paid)
        self.assertIsNone(a["fees"]["observed_quote"])
        self.assertEqual(a["equity_marked_quote"], summary["equity_marked_quote"])
        self.assertEqual(a["max_drawdown_fraction_marked"],
                         summary["max_drawdown_fraction_marked"])
        self.assertEqual(r["orders"]["by_status"], summary["orders_by_status"])
        self.assertEqual(r["risk"]["by_verdict"], summary["risk_decisions_by_verdict"])
        self.assertEqual(r["risk"]["rejections_by_reason"], summary["risk_rejections_by_reason"])
        self.assertEqual(r["minimum_order_refusals"], summary["minimum_order_refusals"])
        self.assertEqual(r["journal"]["by_outcome"], summary["journal_days"])
        self.assertEqual(len(r["equity_curve"]), r["journal"]["days"])
        self.assertEqual(r["equity_curve"][-1]["equity_quote"], a["equity_marked_quote"])
        self.assertIn("STRATEGY_NOT_CANDIDATE", _codes(r))
        self.assertIn("NO_TRADING_AUTHORIZATION", r["limits"])
        self.assertNotIn(str(self.root), json.dumps(r))  # no local paths

    def test_open_position_is_marked_and_cash_is_default(self):
        run, summary = self._run("bh", "BUY_HOLD_BTC")
        r = build_paper_report(run)
        self.assertEqual(len(r["positions"]), len(summary["positions"]))
        for p in r["positions"]:
            self.assertEqual(D(p["market_value_quote"]), D(p["quantity"]) * D(p["mark_price"]))
        run, _ = self._run("cash", "CASH")
        r = build_paper_report(run)
        self.assertEqual(r["account"]["equity_marked_quote"], "10000")
        self.assertEqual(r["orders"]["total"], 0)
        self.assertNotIn("STRATEGY_NOT_CANDIDATE", _codes(r))

    def test_tampered_ledger_shows_no_financial_numbers(self):
        run, _ = self._run("tamper")
        path = run / "ledger.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        lines[5] = lines[5].replace('"cash_after":"', '"cash_after":"1')
        path.write_text("".join(lines), encoding="utf-8", newline="")
        r = build_paper_report(run)
        self.assertFalse(r["integrity"]["chains_verified"])
        self.assertFalse(r["integrity"]["files"]["ledger"]["ok"])
        self.assertIsNone(r["account"])
        self.assertIn("CHAIN_NOT_VERIFIED", _codes(r))

    def test_summary_that_disagrees_with_ledger_is_flagged(self):
        run, _ = self._run("edit")
        s = json.loads((run / "summary.json").read_text(encoding="utf-8"))
        s["equity_marked_quote"] = "99999"
        (run / "summary.json").write_text(json.dumps(s), encoding="utf-8")
        r = build_paper_report(run)
        self.assertFalse(r["reconciliation"]["matches"])
        bad = [c["field"] for c in r["reconciliation"]["checks"] if not c["match"]]
        self.assertEqual(bad, ["equity_marked_quote"])
        self.assertNotEqual(r["account"]["equity_marked_quote"], "99999")
        self.assertIn("RECONCILIATION_MISMATCH", _codes(r))

    def test_kill_switch_engaged_and_pending_file(self):
        run = self.root / "kill"
        cfg = _cfg("BUY_HOLD_BTC")
        run_paper(cfg, FILTERS, CANDLES, run, until=cfg.start.replace(day=20))
        (run / KILL_FILE).write_text("stop\n", encoding="utf-8")
        r = build_paper_report(run)
        self.assertFalse(r["kill_switch"]["engaged"])
        self.assertTrue(r["kill_switch"]["manual_file_present"])
        self.assertIn("KILL_SWITCH_FILE_PRESENT", _codes(r))
        self.assertIn("PAUSED", _codes(r))
        run_paper(cfg, FILTERS, CANDLES, run)
        r = build_paper_report(run)
        self.assertEqual(r["kill_switch"]["causes"], ["MANUAL"])
        self.assertTrue(r["kill_switch"]["exits_only"])
        self.assertIn("KILL_SWITCH_ENGAGED", _codes(r))
        self.assertEqual(r["alerts"][0]["level"], "CRITICAL")

    def test_minimum_refusals_and_dust_are_reported(self):
        run, summary = self._run("tiny", "BUY_HOLD_BTC", capital=D("20"))
        r = build_paper_report(run)
        self.assertEqual(r["minimum_order_refusals"], summary["minimum_order_refusals"])
        self.assertGreater(r["minimum_order_refusals"]["total"], 0)
        self.assertIn("MINIMUM_ORDER_REFUSALS", _codes(r))
        self.assertEqual(r["positions_below_exchange_minimum"],
                         summary["positions_below_exchange_minimum"])
        if r["positions_below_exchange_minimum"]:
            self.assertIn("POSITION_BELOW_MINIMUM", _codes(r))
            self.assertTrue(any(p["below_exchange_minimum"] for p in r["positions"]))

    def test_cli_bundles_the_200_usdt_run_and_fixture_is_current(self):
        run, _ = self._run("main")
        self._run("main-200usdt", capital=D("200"))
        out = self.root / "report.json"
        env = {"PYTHONPATH": str(ROOT / "src")}
        done = subprocess.run([sys.executable, str(CLI), "--run-dir", str(run), "--out",
                               str(out)], capture_output=True, text=True, env=env, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        bundle = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(bundle["schema"], "TB-PAPER-ACCOUNT-BUNDLE/v1")
        self.assertEqual([a["run"]["capital_virtual_quote"] for a in bundle["accounts"]],
                         ["10000", "200"])
        check = subprocess.run([sys.executable, str(CLI), "--fixture", "--check"],
                               capture_output=True, text=True, env=env, check=False)
        self.assertEqual(check.returncode, 0, check.stderr)


if __name__ == "__main__":
    unittest.main()
