"""TB-011-D: offline paper-trading loop (risk -> broker -> ledger -> journal, kill switch)."""
from __future__ import annotations

import dataclasses
import json
import math
import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

from trader_binance.market import Candle, SpotSymbol
from trader_binance.paper_broker import load_declared_filters, verify_order_log
from trader_binance.paper_loop import (
    KILL_FILE, STRATEGIES, PaperConfig, PaperIntegrityError, PaperLoop, check_target,
    run_paper, verify_tick_log,
)
from trader_binance.daily_journal import verify_journal
from trader_binance.ledger import FinancialLedger
from trader_binance.risk_engine import verify_audit

FILTERS = load_declared_filters(Path(__file__).resolve().parents[1] / "config" /
                                "binance_spot_filters_declared.json")
UTC = timezone.utc
H = timedelta(hours=1)
DATA_FROM = datetime(2023, 11, 1, tzinfo=UTC)
START = datetime(2024, 1, 1, tzinfo=UTC)
END = datetime(2024, 3, 1, tzinfo=UTC)


def _series(symbol: str, base: str, start_price: float, seed: int, *,
            crash_at: datetime | None = None, skip: frozenset = frozenset()) -> tuple:
    rng = random.Random(seed)
    pair = SpotSymbol("BINANCE", symbol, base, "USDT")
    out, price, t = [], start_price, DATA_FROM
    while t < END:
        days = (t - DATA_FROM).days
        drift = 0.0004 if days < 75 else -0.0005  # up, then down: exercises D4
        new = price * math.exp(drift + rng.gauss(0, 0.006))
        if crash_at is not None and t == crash_at:
            new = price * 0.80
        o, c = D(f"{price:.2f}"), D(f"{new:.2f}")
        hi = max(o, c) * D("1.002")
        lo = min(o, c) * D("0.998")
        if t not in skip:
            out.append(Candle(pair, H, t, t + H, o, hi.quantize(D("0.01")),
                              lo.quantize(D("0.01")), c, D("10"), D("100000"), "synthetic",
                              f"{symbol}:{int(t.timestamp())}", True))
        price, t = new, t + H
    return tuple(out)


def _candles(**kw) -> dict:
    return {"BTCUSDT": _series("BTCUSDT", "BTC", 40000.0, 1, **kw),
            "ETHUSDT": _series("ETHUSDT", "ETH", 2200.0, 2)}


CANDLES = _candles()


def _cfg(strategy: str = "CASH", **kw) -> PaperConfig:
    return PaperConfig(strategy, START, END, **kw)


def _files(run: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(run.iterdir()) if p.is_file()}


def _lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


class ConfigTest(unittest.TestCase):
    def test_sealed_period_and_unknown_strategy_are_refused(self):
        with self.assertRaises(ValueError):
            PaperConfig("CASH", START, datetime(2025, 1, 2, tzinfo=UTC))
        with self.assertRaises(ValueError):
            PaperConfig("MY_IDEA", START, END)
        self.assertEqual(sorted(STRATEGIES), ["BUY_HOLD_BTC", "CASH", "D4_MA50"])
        self.assertTrue(STRATEGIES["D4_MA50"].status.startswith("REJECTED"))

    def test_target_validation(self):
        syms = ("BTCUSDT", "ETHUSDT")
        self.assertEqual(check_target({}, syms), {})
        for bad in ({"BTCUSDT": D("0.7"), "ETHUSDT": D("0.4")}, {"BTCUSDT": D("-0.1")},
                    {"SOLUSDT": D("0.1")}, {"BTCUSDT": 0.5}):
            with self.assertRaises(ValueError):
                check_target(bad, syms)


class LoopTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_cash_never_trades_and_journals_every_day_with_reason(self):
        run = self.root / "cash"
        s = run_paper(_cfg(), FILTERS, CANDLES, run)
        self.assertEqual(s["status"], "COMPLETE")
        self.assertEqual(s["equity_marked_quote"], "10000")
        self.assertEqual(s["orders_by_status"], {})
        days = _lines(run / "journal.jsonl")
        self.assertEqual(len(days), 60)
        self.assertTrue(all(d["outcome"] == "NO_TRADE" for d in days))
        self.assertTrue(all("STRATEGY_TARGET_CASH" in d["reasons"] for d in days))
        self.assertEqual(len(_lines(run / "ticks.jsonl")), 60 * 24)
        for check in (verify_tick_log, verify_journal, verify_audit, verify_order_log):
            check(run / {verify_tick_log: "ticks.jsonl", verify_journal: "journal.jsonl",
                         verify_audit: "risk_audit.jsonl",
                         verify_order_log: "orders.jsonl"}[check])

    def test_buy_hold_goes_through_risk_and_respects_the_group_cap(self):
        run = self.root / "bh"
        s = run_paper(_cfg("BUY_HOLD_BTC"), FILTERS, CANDLES, run)
        self.assertGreaterEqual(s["orders_by_status"].get("FILLED", 0), 1)
        risk = _lines(run / "risk_audit.jsonl")
        orders = _lines(run / "orders.jsonl")
        audited = {(r["symbol"], r["source_event_id"], r["decided_at_utc"]) for r in risk}
        for o in orders:  # every order has an audited risk decision before it
            self.assertIsNotNone(o["risk_key"])
            key = (o["order"]["symbol"], o["order"]["source_event_id"],
                   o["order"]["decided_at_utc"].replace(".000000Z", "Z"))
            self.assertIn(key, audited)
        for r in risk:  # the 50% BTC+ETH group cap of D-018 binds the entry size
            if r["action"] == "ENTRY" and r["verdict"] != "REJECTED":
                value = D(r["approved_quantity"]) * D(r["reference_price"])
                self.assertLessEqual(value, D("0.5") * D(r["equity_quote"]))
        ledger = FinancialLedger.open(run / "ledger.jsonl")
        ledger.check_invariants()

    def test_d4_rejected_strategy_runs_as_exercise(self):
        run = self.root / "d4"
        s = run_paper(_cfg("D4_MA50"), FILTERS, CANDLES, run)
        self.assertEqual(s["strategy_status"], "REJECTED_D-034_EXERCISE_ONLY")
        self.assertEqual(s["status"], "COMPLETE")
        self.assertGreaterEqual(s["risk_decisions_by_action"].get("ENTRY", 0), 1)

    def test_stop_and_resume_is_byte_identical(self):
        for strategy in ("BUY_HOLD_BTC", "D4_MA50"):
            a, b = self.root / f"{strategy}-a", self.root / f"{strategy}-b"
            run_paper(_cfg(strategy), FILTERS, CANDLES, a)
            for stop in (START + 5 * H, START + timedelta(days=20, hours=7),
                         START + timedelta(days=41)):
                paused = run_paper(_cfg(strategy), FILTERS, CANDLES, b, until=stop)
                self.assertEqual(paused["status"], "PAUSED")
            run_paper(_cfg(strategy), FILTERS, CANDLES, b)
            self.assertEqual(_files(a), _files(b), strategy)

    def test_resume_with_other_config_is_refused(self):
        run = self.root / "x"
        run_paper(_cfg("CASH"), FILTERS, CANDLES, run, until=START + 3 * H)
        with self.assertRaises(ValueError):
            run_paper(_cfg("BUY_HOLD_BTC"), FILTERS, CANDLES, run)

    def test_manual_kill_switch_blocks_entries_allows_exits_and_is_latched(self):
        run = self.root / "kill"
        cfg = _cfg("D4_MA50")
        run_paper(cfg, FILTERS, CANDLES, run, until=START + timedelta(days=20))
        (run / KILL_FILE).write_text("stop", encoding="utf-8")
        run_paper(cfg, FILTERS, CANDLES, run, until=START + timedelta(days=21))
        (run / KILL_FILE).unlink()
        s = run_paper(cfg, FILTERS, CANDLES, run)
        self.assertEqual(s["kill_switch"]["causes"], ["MANUAL"])  # still latched
        after = [t for t in _lines(run / "ticks.jsonl") if t["tick_utc"] > "2024-01-21T00"]
        buys = [a for t in after for a in t["actions"] if a["type"] == "ENTRY"]
        self.assertEqual(buys, [])
        exits = [a for t in after for a in t["actions"]
                 if a["type"] in ("STRATEGY_EXIT", "STOP_EXIT")]
        self.assertTrue(exits, "exits must stay allowed under the kill switch")

    def test_operator_clears_the_kill_switch(self):
        run = self.root / "clear"
        cfg = _cfg("BUY_HOLD_BTC")
        (run).mkdir()
        (run / KILL_FILE).write_text("stop", encoding="utf-8")
        run_paper(cfg, FILTERS, CANDLES, run, until=START + timedelta(days=25))
        with self.assertRaises(ValueError):  # file still there
            run_paper(cfg, FILTERS, CANDLES, run, clear_kill_switch=True)
        (run / KILL_FILE).unlink()
        s = run_paper(cfg, FILTERS, CANDLES, run, clear_kill_switch=True)
        self.assertFalse(s["kill_switch"]["engaged"])
        self.assertGreaterEqual(s["orders_by_status"].get("FILLED", 0), 1)

    def test_missing_bar_engages_data_stale(self):
        gap = START + timedelta(days=30, hours=5)
        candles = _candles(skip=frozenset({gap}))
        run = self.root / "stale"
        s = run_paper(_cfg("BUY_HOLD_BTC"), FILTERS, candles, run)
        self.assertEqual(s["kill_switch"]["causes"], ["DATA_STALE"])
        ticks = _lines(run / "ticks.jsonl")
        hit = [t for t in ticks if t["missing"]]
        self.assertEqual([t["missing"] for t in hit], [["BTCUSDT"]])
        later = [a for t in ticks if t["tick_utc"] > hit[0]["tick_utc"]
                 for a in t["actions"] if a["type"] == "ENTRY"]
        self.assertEqual(later, [])

    def test_intraday_stop_exits_on_the_hourly_close(self):
        crash = START + timedelta(days=30, hours=10)
        candles = _candles(crash_at=crash)
        run = self.root / "stop"
        run_paper(_cfg("BUY_HOLD_BTC"), FILTERS, candles, run)
        stops = [(t["tick_utc"], a) for t in _lines(run / "ticks.jsonl")
                 for a in t["actions"] if a["type"] == "STOP_EXIT"]
        hit = [x for x in stops if x[0] == "2024-01-31T11:00:00Z"]
        self.assertEqual(len(hit), 1)  # decided on the crash bar close, not at 00:00
        self.assertEqual(hit[0][1]["status"], "NEW")

    def test_tampering_halts_the_loop(self):
        run = self.root / "tamper"
        cfg = _cfg("BUY_HOLD_BTC")
        loop = PaperLoop(cfg, FILTERS, CANDLES, run).open()
        loop.run(until=START + timedelta(days=25))
        with (run / "risk_audit.jsonl").open("a", encoding="utf-8") as h:
            h.write('{"forged":true}\n')
        with self.assertRaises(PaperIntegrityError):
            loop.run()
        self.assertEqual(json.loads((run / "summary.json").read_text())["status"],
                         "HALTED_INTEGRITY")
        with self.assertRaises(ValueError):  # reopening also refuses the broken chain
            run_paper(cfg, FILTERS, CANDLES, run)

    def test_files_beyond_the_last_committed_tick_are_refused(self):
        run = self.root / "crash"
        cfg = _cfg("CASH")
        run_paper(cfg, FILTERS, CANDLES, run, until=START + timedelta(days=2))
        ledger = FinancialLedger.open(run / "ledger.jsonl")
        ledger.fee(START + timedelta(days=2), D("1"), reason="written after the commit")
        with self.assertRaises(PaperIntegrityError):
            run_paper(cfg, FILTERS, CANDLES, run)

    def test_invalid_strategy_target_stays_in_cash(self):
        @dataclasses.dataclass(frozen=True)
        class Greedy:
            name: str = "CASH"
            status: str = "TEST"
            warmup_days: int = 1

            def decide(self, history):
                return {"BTCUSDT": D("1"), "ETHUSDT": D("1")}

        run = self.root / "greedy"
        loop = PaperLoop(_cfg(), FILTERS, CANDLES, run)
        loop.strategy = Greedy()
        s = loop.open().run()
        self.assertEqual(s["orders_by_status"], {})
        days = _lines(run / "journal.jsonl")
        self.assertTrue(all("INVALID_TARGET" in d["reasons"] for d in days))

    def test_tiny_capital_counts_minimum_refusals_and_does_not_spam_dust(self):
        run = self.root / "small"
        s = run_paper(_cfg("BUY_HOLD_BTC", capital=D("5")), FILTERS, CANDLES, run)
        mins = s["minimum_order_refusals"]
        self.assertGreater(mins["risk_below_exchange_minimum"], 0)
        self.assertEqual(s["orders_by_status"], {})  # refused by risk, never sent
        self.assertEqual(mins["total"], mins["risk_below_exchange_minimum"])

    def test_dust_sell_is_retried_once_a_day(self):
        crash = START + timedelta(days=30, hours=10)
        run = self.root / "dust"
        s = run_paper(_cfg("BUY_HOLD_BTC", capital=D("20")), FILTERS,
                      _candles(crash_at=crash), run)
        sells = [o for o in _lines(run / "orders.jsonl") if o["order"]["side"] == "SELL"
                 and o["status"] == "REJECTED"]
        if sells:  # every retry after the first is on a daily tick
            self.assertEqual(sells[0]["broker_reason"], "NOTIONAL_MIN")
            self.assertTrue(all("T00:00:00" in o["order"]["decided_at_utc"]
                                for o in sells[1:]))
            self.assertEqual(s["positions_below_exchange_minimum"], ["BTCUSDT"])

    def test_200_usdt_verification_reports_minimums(self):
        run = self.root / "v200"
        s = run_paper(_cfg("D4_MA50", capital=D("200")), FILTERS, CANDLES, run)
        self.assertIn("minimum_order_refusals", s)
        self.assertEqual(s["capital_virtual_quote"], "200")


if __name__ == "__main__":
    unittest.main()


class CliTest(unittest.TestCase):
    """Loader + CLI on synthetic monthly ZIPs in the TB-010-A layout."""

    def _write_month(self, root: Path, candles: tuple, symbol: str, month: str) -> None:
        import hashlib
        import io
        import zipfile
        rows = []
        for c in candles:
            if c.open_time.strftime("%Y-%m") != month:
                continue
            o = int(c.open_time.timestamp() * 1000)
            rows.append(",".join([str(o), str(c.open), str(c.high), str(c.low), str(c.close),
                                  "10", str(o + 3_599_999), "100000", "50", "5", "50000",
                                  "0"]))
        name = f"{symbol}-1h-{month}"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(name + ".csv", "\n".join(rows) + "\n")
        folder = root / "spot_1h" / symbol
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{name}.zip").write_bytes(buf.getvalue())
        digest = hashlib.sha256(buf.getvalue()).hexdigest()
        (folder / f"{name}.zip.CHECKSUM").write_text(f"{digest}  {name}.zip\n")

    def test_cli_runs_resumes_and_does_the_200_usdt_verification(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for symbol in ("BTCUSDT", "ETHUSDT"):
                for month in ("2023-11", "2023-12", "2024-01", "2024-02"):
                    self._write_month(root / "data", CANDLES[symbol], symbol, month)
            script = Path(__file__).resolve().parents[1] / "examples" / "run_offline_paper.py"
            base = [sys.executable, str(script), "--data-dir", str(root / "data"),
                    "--run-dir", str(root / "run"), "--strategy", "D4_MA50",
                    "--end", "2024-03-01", "--warmup-from", "2023-11", "--verification-200"]
            env = {"PYTHONPATH": str(script.parents[1] / "src"), "PATH": ""}
            first = subprocess.run(base + ["--until", "2024-02-01"], capture_output=True,
                                   text=True, env=env)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertIn("status=PAUSED", first.stdout)
            second = subprocess.run(base, capture_output=True, text=True, env=env)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertIn("status=COMPLETE", second.stdout)
            self.assertIn("[200 USDT]", second.stdout)
            self.assertIn("minimum-order refusals", second.stdout)
            self.assertTrue((root / "run-200usdt" / "summary.json").exists())
            sealed = subprocess.run(base[:-1] + ["--end", "2025-02-01"], capture_output=True,
                                    text=True, env=env)
            self.assertEqual(sealed.returncode, 2)
