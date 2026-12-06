"""TB-011-B: financial ledger (Decimal, SHA-256 chain, AccountSnapshot)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import json
import random
import tempfile
import unittest
from pathlib import Path

from trader_binance.ledger import EventKind, FinancialLedger, Side
from trader_binance.risk_engine import (
    EntryRequest, OpenPosition, RiskEngine, RiskPolicy, RiskVerdict, SymbolRules,
)

T0 = datetime(2024, 1, 29, tzinfo=timezone.utc)  # Monday


def _t(days: float) -> datetime:
    return T0 + timedelta(days=days)


def _random_book(path: Path | None = None, seed: int = 7, steps: int = 120) -> FinancialLedger:
    rng = random.Random(seed)
    ledger = FinancialLedger.create(D("10000"), T0, path=path)
    prices = {"BTCUSDT": D("40000"), "ETHUSDT": D("2300"), "SOLUSDT": D("95")}
    for step in range(steps):
        at = _t(step)
        for s in prices:
            prices[s] = (prices[s] * D(str(1 + rng.uniform(-0.05, 0.05)))).quantize(D("0.0001"))
        symbol = rng.choice(sorted(prices))
        held = ledger.positions.get(symbol)
        if held is not None and rng.random() < 0.4:
            qty = held.quantity if rng.random() < 0.5 else (held.quantity / 3).quantize(
                D("0.00000001"))
            if qty > 0:
                gross = qty * prices[symbol]
                ledger.fill(at, symbol, Side.SELL, qty, prices[symbol], gross * D("0.001"),
                            reason="TEST")
        elif ledger.cash > 100:
            qty = (ledger.cash * D("0.2") / prices[symbol]).quantize(D("0.00000001"))
            ledger.fill(at, symbol, Side.BUY, qty, prices[symbol],
                        qty * prices[symbol] * D("0.001"), reason="TEST",
                        stop_price=prices[symbol] * D("0.9"))
        if step % 17 == 5:
            ledger.fee(at, D("0.37"), reason="TEST_CHARGE")
        ledger.mark(at + timedelta(days=1), {s: prices[s] for s in ledger.positions})
        ledger.check_invariants()
    return ledger


class LedgerTests(unittest.TestCase):
    def test_deposit_only_first_and_no_withdrawal_event(self):
        with self.assertRaises(ValueError):
            FinancialLedger().fill(T0, "BTCUSDT", Side.BUY, D(1), D(1), D(0))
        ledger = FinancialLedger.create(D("10000"), T0)
        with self.assertRaises(ValueError):
            ledger._append(EventKind.VIRTUAL_DEPOSIT, T0, {"asset": "USDT", "amount": "5"})
        self.assertEqual({k.value for k in EventKind},
                         {"VIRTUAL_DEPOSIT", "FILL", "FEE", "MARK"})
        with self.assertRaises(ValueError):
            FinancialLedger.create(D("0"), T0)

    def test_buy_sell_cash_average_and_realized(self):
        ledger = FinancialLedger.create(D("1000"), T0)
        ledger.fill(T0, "BTCUSDT", "BUY", D("0.01"), D("40000"), D("0.4"), stop_price=D("38000"))
        ledger.fill(T0, "BTCUSDT", "BUY", D("0.01"), D("42000"), D("0.42"))
        pos = ledger.positions["BTCUSDT"]
        self.assertEqual(pos.quantity, D("0.02"))
        self.assertEqual(pos.average_price, D("41000"))
        self.assertEqual(pos.stop_price, D("38000"))  # a top-up keeps the stop
        self.assertEqual(ledger.cash, D("1000") - D("400.4") - D("420.42"))
        ledger.fill(_t(1), "BTCUSDT", "SELL", D("0.005"), D("44000"), D("0.22"))
        self.assertEqual(ledger.realized_pnl, D("15"))
        self.assertEqual(ledger.fees_paid, D("1.04"))
        self.assertEqual(ledger.balances(), {"USDT": ledger.cash, "BTC": D("0.015")})
        ledger.mark(_t(1), {"BTCUSDT": D("44000")})
        self.assertEqual(ledger.unrealized_pnl, D("45"))
        self.assertEqual(ledger.equity, ledger.cash + D("660"))
        ledger.check_invariants()

    def test_no_negative_balance_and_state_unchanged_on_refusal(self):
        ledger = FinancialLedger.create(D("100"), T0)
        with self.assertRaises(ValueError):
            ledger.fill(T0, "BTCUSDT", "BUY", D("0.01"), D("10000"), D("0.1"))
        with self.assertRaises(ValueError):
            ledger.fill(T0, "BTCUSDT", "SELL", D("0.001"), D("10000"), D("0"))
        with self.assertRaises(ValueError):
            ledger.fee(T0, D("100.01"), reason="X")
        self.assertEqual((ledger.cash, len(ledger.events), dict(ledger.positions)),
                         (D("100"), 1, {}))
        ledger.fill(T0, "BTCUSDT", "BUY", D("0.001"), D("10000"), D("0"))
        with self.assertRaises(ValueError):
            ledger.fill(T0, "BTCUSDT", "SELL", D("0.0011"), D("10000"), D("0"))
        with self.assertRaises(ValueError):  # time must not go back
            ledger.fee(T0 - timedelta(seconds=1), D("1"), reason="X")
        with self.assertRaises(ValueError):  # a mark covers exactly the held positions
            ledger.mark(_t(1), {})
        with self.assertRaises(ValueError):
            ledger.fill(T0, "BTCUSDT", "BUY", D("-1"), D("10000"), D("0"))

    def test_conservation_on_a_random_book(self):
        ledger = _random_book()
        self.assertGreater(len(ledger.events), 150)
        left = ledger.cash + sum(p.quantity * json_mark(ledger, s)
                                 for s, p in ledger.positions.items()) + ledger.fees_paid
        right = ledger.deposit + ledger.realized_pnl + ledger.unrealized_pnl
        self.assertLess(abs(left - right), D("1e-20"))

    def test_reopen_rebuilds_identical_state_and_tamper_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            live = _random_book(path)
            again = FinancialLedger.open(path)
            for attr in ("cash", "equity", "peak_equity", "month_start_equity",
                         "day_start_equity", "realized_pnl", "fees_paid", "head_sha256"):
                self.assertEqual(getattr(again, attr), getattr(live, attr), attr)
            self.assertEqual(dict(again.positions), dict(live.positions))
            self.assertEqual(again.to_account_snapshot(daily=True),
                             live.to_account_snapshot(daily=True))
            # Reopened ledger keeps appending to the same chain.
            again.fee(_t(200), D("1"), reason="AFTER_REOPEN")
            self.assertEqual(FinancialLedger.open(path).head_sha256, again.head_sha256)
            with self.assertRaises(ValueError):
                FinancialLedger.create(D("1"), T0, path=path)
            lines = path.read_text(encoding="utf-8").splitlines()
            cases = {
                "edited amount": lines[:3] + [lines[3].replace('"fee":"', '"fee":"1')]
                + lines[4:],
                "deleted line": lines[:5] + lines[6:],
                "recomputed cash": [_with(lines[0], cash_after="20000")] + lines[1:],
                "late deposit": lines + [_with(lines[0], sequence=len(lines) + 1)],
            }
            for name, bad in cases.items():
                path.write_text("".join(x + "\n" for x in bad), encoding="utf-8")
                with self.assertRaises((ValueError, KeyError), msg=name):
                    FinancialLedger.open(path)
            path.write_text("\n".join(lines), encoding="utf-8")  # truncated last newline
            with self.assertRaises(ValueError):
                FinancialLedger.open(path)

    def test_month_and_day_start_use_the_mark_at_the_boundary(self):
        ledger = FinancialLedger.create(D("1000"), datetime(2024, 1, 30, tzinfo=timezone.utc))
        ledger.fill(datetime(2024, 1, 30, tzinfo=timezone.utc), "ETHUSDT", "BUY", D("1"),
                    D("100"), D("0"))
        jan30_close = datetime(2024, 1, 31, tzinfo=timezone.utc)
        jan31_close = datetime(2024, 2, 1, tzinfo=timezone.utc)
        ledger.mark(jan30_close, {"ETHUSDT": D("110")})
        ledger.mark(jan31_close, {"ETHUSDT": D("120")})  # closes January
        self.assertEqual(ledger.month_start_equity, D("1000"))
        ledger.mark(jan31_close + timedelta(days=1), {"ETHUSDT": D("90")})
        self.assertEqual(ledger.month_start_equity, D("1020"))
        self.assertEqual(ledger.day_start_equity, D("1020"))
        self.assertEqual(ledger.peak_equity, D("1020"))
        self.assertEqual(ledger.equity, D("990"))

    def test_snapshot_feeds_the_risk_engine(self):
        ledger = FinancialLedger.create(D("10000"), T0)
        ledger.fill(T0, "BTCUSDT", "BUY", D("0.05"), D("40000"), D("2"), stop_price=D("38000"))
        ledger.fill(T0, "ETHUSDT", "BUY", D("1"), D("2000"), D("2"), stop_price=D("1900"))
        ledger.mark(_t(1), {"BTCUSDT": D("41000"), "ETHUSDT": D("2100")})
        snap = ledger.to_account_snapshot(exclude={"ETHUSDT"},
                                          extra=[OpenPosition("SOLUSDT", D("1"), D("100"),
                                                              D("100"), D("90"))])
        self.assertEqual(snap.equity_quote, ledger.equity)
        self.assertEqual([p.symbol for p in snap.positions], ["BTCUSDT", "SOLUSDT"])
        btc = snap.positions[0]
        self.assertEqual((btc.entry_price, btc.mark_price, btc.stop_price),
                         (D("40000"), D("41000"), D("38000")))
        self.assertIsNone(snap.day_start_equity_quote)
        daily = ledger.to_account_snapshot(daily=True)
        self.assertEqual(daily.day_entries, 2)
        self.assertEqual(daily.day_realized_pnl_quote, D("-4"))
        engine = RiskEngine(RiskPolicy(), SymbolRules("ADAUSDT", D("1"), D("0"), D("5")))
        decision = engine.evaluate_entry(EntryRequest(
            "ADAUSDT", "e1", _t(1), D("0.5"), D("0.05"), D("100000"), snap))
        self.assertIn(decision.verdict, (RiskVerdict.REDUCED, RiskVerdict.APPROVED))
        self.assertLessEqual(decision.risk_quote, D("0.02") * snap.equity_quote)
        # A position bought after the last mark has no mark yet: refuse to guess.
        ledger.fill(_t(1), "SOLUSDT", "BUY", D("1"), D("100"), D("0"))
        with self.assertRaises(ValueError):
            ledger.to_account_snapshot()


def json_mark(ledger: FinancialLedger, symbol: str) -> D:
    last = next(json.loads(e.line) for e in reversed(ledger.events) if e.kind is EventKind.MARK)
    return D(dict(last["prices"])[symbol])


def _with(line: str, **changes) -> str:
    data = json.loads(line)
    data.update(changes)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
