"""TB-011-C: simulated Spot broker (declared filters, idempotent ids, risk + ledger)."""
from __future__ import annotations

import dataclasses
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

from trader_binance.ledger import EventKind, FinancialLedger, Side
from trader_binance.paper_broker import (
    BrokerReason, ClientOrderIdConflict, DeclaredFilters, ExecutionBar, ExecutionPort,
    FaultInjection, OrderIntent, OrderStatus, OrderType, SimulatedSpotBroker, SymbolStatus,
    UnknownOrderResponse, load_declared_filters, make_client_order_id, verify_order_log,
)
from trader_binance.risk_engine import (
    EntryRequest, RiskAction, RiskDecision, RiskEngine, RiskPolicy, RiskReason, RiskVerdict,
)

FILTERS_FILE = Path(__file__).resolve().parents[1] / "config" / \
    "binance_spot_filters_declared.json"
T0 = datetime(2024, 3, 1, tzinfo=timezone.utc)
H = timedelta(hours=1)
FILTERS = load_declared_filters(FILTERS_FILE)


def _engine(symbol: str = "BTCUSDT") -> RiskEngine:
    return RiskEngine(RiskPolicy(), FILTERS.symbols[symbol].to_risk_rules())


def _entry(ledger: FinancialLedger, at: datetime, *, symbol: str = "BTCUSDT",
           price: D = D("60000"), atr: D = D("1500"), wanted: D = D("1"),
           event: str = "bar-1") -> RiskDecision:
    req = EntryRequest(symbol, event, at, price, atr, wanted,
                       ledger.to_account_snapshot())
    return _engine(symbol).evaluate_entry(req)


def _buy(decision: RiskDecision, *, qty: D | None = None, run: str = "run-A",
         **kw) -> OrderIntent:
    return OrderIntent.create(run_id=run, symbol=decision.symbol, side=Side.BUY,
                              quantity=decision.approved_quantity if qty is None else qty,
                              decided_at=decision.decided_at,
                              source_event_id=decision.source_event_id,
                              reference_price=decision.reference_price, **kw)


def _bar(at: datetime, price: str = "60100", symbol: str = "BTCUSDT") -> ExecutionBar:
    return ExecutionBar(symbol, at, D(price), f"{symbol}-{at:%Y%m%d%H}")


def _fresh(deposit: str = "10000", **kw) -> tuple[FinancialLedger, SimulatedSpotBroker]:
    ledger = FinancialLedger.create(D(deposit), T0)
    return ledger, SimulatedSpotBroker(ledger, FILTERS, **kw)


class DeclaredFiltersTest(unittest.TestCase):
    def test_file_is_declared_unverified_and_feeds_the_risk_engine(self):
        self.assertFalse(FILTERS.verified_against_exchange)
        self.assertEqual(len(FILTERS.file_sha256), 64)
        self.assertEqual(sorted(FILTERS.symbols), ["BTCUSDT", "ETHUSDT"])
        btc = FILTERS.symbols["BTCUSDT"]
        self.assertIs(btc.status, SymbolStatus.TRADING)
        rules = btc.to_risk_rules()
        self.assertEqual((rules.quantity_step, rules.min_quantity, rules.min_notional_quote),
                         (D("0.00001"), D("0.00001"), D("5")))
        self.assertEqual((FILTERS.costs.taker_fee_bps, FILTERS.costs.slippage_bps),
                         (D("10"), D("5")))

    def test_a_file_claiming_verification_is_refused(self):
        data = json.loads(FILTERS_FILE.read_text(encoding="utf-8"))
        data["verified_against_exchange"] = True
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_declared_filters(path)


class ClientOrderIdTest(unittest.TestCase):
    def test_deterministic_and_binance_shaped(self):
        a = make_client_order_id("run", "BTCUSDT", "BUY", "bar-1", T0)
        self.assertEqual(a, make_client_order_id("run", "BTCUSDT", Side.BUY, "bar-1", T0))
        self.assertRegex(a, r"^[A-Za-z0-9_-]{1,36}$")
        self.assertNotEqual(a, make_client_order_id("run", "BTCUSDT", "SELL", "bar-1", T0))
        self.assertNotEqual(a, make_client_order_id("run", "BTCUSDT", "BUY", "bar-1", T0 + H))
        self.assertNotEqual(a, make_client_order_id("run2", "BTCUSDT", "BUY", "bar-1", T0))


class FlowTest(unittest.TestCase):
    def test_port_contract(self):
        _, broker = _fresh()
        self.assertIsInstance(broker, ExecutionPort)

    def test_entry_then_exit_become_ledger_fills(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        self.assertIn(decision.verdict, (RiskVerdict.APPROVED, RiskVerdict.REDUCED))
        order = broker.submit(_buy(decision), decision)
        self.assertIs(order.status, OrderStatus.NEW)
        self.assertEqual(broker.open_orders(), (order,))
        # A bar on another symbol or before the decision never fills it.
        self.assertEqual(broker.on_bar(_bar(T0, symbol="ETHUSDT", price="3000")), ())
        self.assertEqual(broker.on_bar(_bar(T0 - H)), ())
        (filled,) = broker.on_bar(_bar(T0, "60000"))
        self.assertIs(filled.status, OrderStatus.FILLED)
        self.assertEqual(filled.fill_price, D("60030.0000"))  # +5 bps adverse
        qty = decision.approved_quantity
        self.assertEqual(filled.fee_quote, qty * D("60030") * D("0.001"))
        last = ledger.events[-1]
        self.assertIs(last.kind, EventKind.FILL)
        self.assertEqual(filled.ledger_sequence, last.sequence)
        self.assertIn(f"order:{order.client_order_id}", last.line)
        position = ledger.positions["BTCUSDT"]
        self.assertEqual((position.quantity, position.stop_price), (qty, decision.stop_price))
        self.assertEqual(ledger.cash, D("10000") - qty * D("60030") - filled.fee_quote)

        ledger.mark(T0 + H, {"BTCUSDT": D("61000")})
        exit_decision = _engine().record_exit(
            symbol="BTCUSDT", source_event_id="bar-2", decided_at=T0 + 2 * H,
            reference_price=D("61000"), quantity=qty, stop_hit=False,
            stop_price=position.stop_price, equity_quote=ledger.equity)
        sell = OrderIntent.create(run_id="run-A", symbol="BTCUSDT", side="SELL", quantity=qty,
                                  decided_at=T0 + 2 * H, source_event_id="bar-2",
                                  reference_price=D("61000"))
        broker.submit(sell, exit_decision)
        (sold,) = broker.on_bar(_bar(T0 + 2 * H, "61000"))
        self.assertIs(sold.status, OrderStatus.FILLED)
        self.assertEqual(sold.fill_price, D("60969.5000"))  # -5 bps adverse
        self.assertEqual(dict(ledger.positions), {})
        ledger.check_invariants()

    def test_quantities_are_never_rounded_up(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0, wanted=D("0.0123456"))
        # The risk engine floors to the declared step; it never rounds up.
        self.assertLessEqual(decision.approved_quantity, D("0.01234"))
        # The broker never adjusts: an off-step quantity is refused as is.
        intent = _buy(decision, qty=D("0.000015"))
        record = broker.submit(intent, decision)
        self.assertEqual((record.status, record.reason),
                         (OrderStatus.REJECTED, BrokerReason.LOT_SIZE_STEP))
        self.assertEqual(record.intent.quantity, D("0.000015"))


class MinimumsTest(unittest.TestCase):
    def test_below_minimum_is_refused_with_a_reason(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0, wanted=D("1"))
        small = broker.submit(_buy(decision, qty=D("0.00005")), decision)  # 3 USDT < 5
        self.assertEqual((small.status, small.reason),
                         (OrderStatus.REJECTED, BrokerReason.NOTIONAL_MIN))
        ledger2, broker2 = _fresh()
        d2 = _entry(ledger2, T0, event="bar-x")
        tiny = broker2.submit(_buy(d2, qty=D("0.000001")), d2)
        self.assertEqual(tiny.reason, BrokerReason.LOT_SIZE_MIN)
        self.assertEqual(len(ledger.events) + len(ledger2.events), 2)  # deposits only

    def test_200_usdt_account_hits_the_exchange_minimum_in_the_risk_engine(self):
        ledger, _ = _fresh("200")
        # 2% of 200 = 4 USDT of risk over a 2 x 25000 stop distance: 0.00008 BTC,
        # 4.8 USDT at 60000, below the declared 5 USDT minimum notional.
        decision = _entry(ledger, T0, atr=D("25000"))
        self.assertIs(decision.verdict, RiskVerdict.REJECTED)
        self.assertEqual(decision.reasons, (RiskReason.BELOW_EXCHANGE_MINIMUM,))

    def test_max_quantity_and_market_lot(self):
        ledger = FinancialLedger.create(D("100000000"), T0)
        broker = SimulatedSpotBroker(ledger, FILTERS)
        decision = dataclasses.replace(_entry(ledger, T0), approved_quantity=D("500"))
        record = broker.submit(_buy(decision, qty=D("150")), decision)
        self.assertEqual(record.reason, BrokerReason.MARKET_LOT_SIZE_MAX)


class RiskLinkTest(unittest.TestCase):
    def test_no_path_to_execution_without_an_approved_decision(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        for risk, expected in (
                (None, BrokerReason.RISK_DECISION_REQUIRED),
                ("APPROVED", BrokerReason.RISK_DECISION_REQUIRED),
                (dataclasses.replace(decision, verdict=RiskVerdict.REJECTED,
                                     approved_quantity=D("0")),
                 BrokerReason.RISK_NOT_APPROVED),
                (dataclasses.replace(decision, source_event_id="other"),
                 BrokerReason.RISK_DECISION_MISMATCH),
                (dataclasses.replace(decision, action=RiskAction.STRATEGY_EXIT),
                 BrokerReason.RISK_DECISION_MISMATCH)):
            run = f"run-{expected.value}-{type(risk).__name__}-{id(risk)}"
            record = broker.submit(_buy(decision, run=run), risk)
            self.assertEqual((record.status, record.reason), (OrderStatus.REJECTED, expected))
        above = broker.submit(_buy(decision, qty=decision.approved_quantity + D("0.00001"),
                                   run="run-above"), decision)
        self.assertEqual(above.reason, BrokerReason.ABOVE_RISK_APPROVED_QUANTITY)
        self.assertEqual(broker.on_bar(_bar(T0)), ())
        self.assertEqual(len(ledger.events), 1)

    def test_one_decision_serves_one_order(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        first = broker.submit(_buy(decision), decision)
        second = broker.submit(_buy(decision, run="run-B"), decision)
        self.assertIs(first.status, OrderStatus.NEW)
        self.assertEqual(second.reason, BrokerReason.RISK_DECISION_ALREADY_USED)


class IdempotencyTest(unittest.TestCase):
    def test_same_order_twice_executes_once(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        intent = _buy(decision)
        a = broker.submit(intent, decision)
        b = broker.submit(intent, decision)
        self.assertEqual(a, b)
        broker.on_bar(_bar(T0))
        again = broker.submit(intent, decision)
        self.assertIs(again.status, OrderStatus.FILLED)
        broker.on_bar(_bar(T0))
        self.assertEqual(sum(e.kind is EventKind.FILL for e in ledger.events), 1)

    def test_same_id_different_content_records_nothing(self):
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        intent = _buy(decision)
        broker.submit(intent, decision)
        lines = broker.head_sha256
        with self.assertRaises(ClientOrderIdConflict):
            broker.submit(dataclasses.replace(intent, quantity=D("0.001")), decision)
        self.assertEqual(broker.head_sha256, lines)

    def test_lost_acknowledgement_then_retry_does_not_double_fill(self):
        ledger, _ = _fresh()
        decision = _entry(ledger, T0)
        intent = _buy(decision)
        broker = SimulatedSpotBroker(
            ledger, FILTERS, faults=FaultInjection(unknown_response_ids=frozenset(
                {intent.client_order_id})))
        with self.assertRaises(UnknownOrderResponse):
            broker.submit(intent, decision)
        self.assertIs(broker.get_order(intent.client_order_id).status, OrderStatus.NEW)
        retry = broker.submit(intent, decision)
        self.assertIs(retry.status, OrderStatus.NEW)
        self.assertEqual(len(broker.orders()), 1)
        broker.on_bar(_bar(T0))
        self.assertEqual(sum(e.kind is EventKind.FILL for e in ledger.events), 1)


class StatusAndFiltersTest(unittest.TestCase):
    def _with_status(self, status: SymbolStatus) -> DeclaredFilters:
        btc = dataclasses.replace(FILTERS.symbols["BTCUSDT"], status=status)
        return dataclasses.replace(FILTERS, symbols={**FILTERS.symbols, "BTCUSDT": btc})

    def test_cancel_only_and_halt_refuse_new_orders_but_allow_cancel(self):
        for status in (SymbolStatus.CANCEL_ONLY, SymbolStatus.HALT, SymbolStatus.BREAK,
                       SymbolStatus.END_OF_DAY):
            ledger = FinancialLedger.create(D("10000"), T0)
            broker = SimulatedSpotBroker(ledger, self._with_status(status))
            decision = _entry(ledger, T0)
            record = broker.submit(_buy(decision), decision)
            self.assertEqual(record.reason, BrokerReason.SYMBOL_NOT_TRADING, status)
        ledger, broker = _fresh()
        decision = _entry(ledger, T0)
        order = broker.submit(_buy(decision), decision)
        broker.filters = self._with_status(SymbolStatus.CANCEL_ONLY)
        canceled = broker.cancel(order.client_order_id, T0)
        self.assertEqual((canceled.status, canceled.reason),
                         (OrderStatus.CANCELED, BrokerReason.CANCELED_BY_CLIENT))
        self.assertEqual(broker.on_bar(_bar(T0)), ())
        self.assertEqual(broker.cancel(order.client_order_id, T0 + H), canceled)

    def test_unknown_symbol(self):
        ledger, broker = _fresh()
        decision = dataclasses.replace(_entry(ledger, T0), symbol="SOLUSDT")
        record = broker.submit(_buy(decision), decision)
        self.assertEqual(record.reason, BrokerReason.UNKNOWN_SYMBOL)

    def test_price_filter_and_limit_ioc(self):
        ledger, broker = _fresh()
        cases = (("60000.005", BrokerReason.PRICE_FILTER_TICK),
                 ("0.001", BrokerReason.PRICE_FILTER_MIN),
                 ("2000000", BrokerReason.PRICE_FILTER_MAX))
        for n, (price, reason) in enumerate(cases):
            decision = _entry(ledger, T0, event=f"bar-p{n}")
            record = broker.submit(_buy(decision, order_type=OrderType.LIMIT,
                                        limit_price=D(price)), decision)
            self.assertEqual(record.reason, reason)
        decision = _entry(ledger, T0, event="bar-nolimit")
        self.assertEqual(broker.submit(_buy(decision, order_type=OrderType.LIMIT),
                                       decision).reason, BrokerReason.LIMIT_PRICE_REQUIRED)
        low = _entry(ledger, T0, event="bar-low")
        high = _entry(ledger, T0, event="bar-high")
        broker.submit(_buy(low, order_type="LIMIT", limit_price=D("59000.00")), low)
        broker.submit(_buy(high, order_type="LIMIT", limit_price=D("61000.00")), high)
        out = {r.intent.source_event_id: r for r in broker.on_bar(_bar(T0, "60000"))}
        self.assertEqual((out["bar-low"].status, out["bar-low"].reason),
                         (OrderStatus.EXPIRED, BrokerReason.LIMIT_NOT_MARKETABLE))
        self.assertIs(out["bar-high"].status, OrderStatus.FILLED)


class FaultsTest(unittest.TestCase):
    def test_missing_or_late_bar_expires_and_stays_in_cash(self):
        ledger, _ = _fresh()
        broker = SimulatedSpotBroker(ledger, FILTERS, faults=FaultInjection(
            missing_bars=frozenset({("BTCUSDT", T0)})))
        d1 = _entry(ledger, T0)
        broker.submit(_buy(d1), d1)
        (expired,) = broker.on_bar(_bar(T0))
        self.assertEqual((expired.status, expired.reason),
                         (OrderStatus.EXPIRED, BrokerReason.NO_EXECUTABLE_BAR))
        d2 = _entry(ledger, T0 + H, event="bar-2")
        broker.submit(_buy(d2), d2)
        (late,) = broker.on_bar(_bar(T0 + 3 * H))  # gap: the next open is 2 h late
        self.assertIs(late.status, OrderStatus.EXPIRED)
        d3 = _entry(ledger, T0 + 4 * H, event="bar-3")
        broker.submit(_buy(d3), d3)
        (end,) = broker.expire_pending(T0 + 4 * H)
        self.assertEqual(end.reason, BrokerReason.NO_EXECUTABLE_BAR)
        self.assertEqual((ledger.cash, dict(ledger.positions)), (D("10000"), {}))

    def test_forced_rejection_and_insufficient_cash(self):
        ledger, _ = _fresh()
        decision = _entry(ledger, T0)
        intent = _buy(decision)
        broker = SimulatedSpotBroker(ledger, FILTERS, faults=FaultInjection(
            forced_rejections=frozenset({intent.client_order_id})))
        self.assertEqual(broker.submit(intent, decision).reason,
                         BrokerReason.SIMULATED_EXCHANGE_REJECTION)
        ledger2, broker2 = _fresh()
        big = dataclasses.replace(_entry(ledger2, T0), approved_quantity=D("1"))
        broker2.submit(_buy(big), big)  # 1 BTC at ~60k on a 10k account
        (record,) = broker2.on_bar(_bar(T0))
        self.assertEqual((record.status, record.reason),
                         (OrderStatus.REJECTED, BrokerReason.INSUFFICIENT_QUOTE))
        self.assertEqual(ledger2.cash, D("10000"))


class PersistenceTest(unittest.TestCase):
    def _run(self, tmp: Path) -> tuple[FinancialLedger, SimulatedSpotBroker,
                                       tuple[OrderIntent, RiskDecision]]:
        ledger = FinancialLedger.create(D("10000"), T0, path=tmp / "ledger.jsonl")
        broker = SimulatedSpotBroker(ledger, FILTERS, path=tmp / "orders.jsonl")
        decision = _entry(ledger, T0)
        intent = _buy(decision)
        broker.submit(intent, decision)
        rejected = _entry(ledger, T0, symbol="ETHUSDT", price=D("3000"), atr=D("100"),
                          event="eth-1")
        broker.submit(_buy(rejected, qty=D("0.00011")), rejected)  # off-step
        broker.on_bar(_bar(T0))
        return ledger, broker, (intent, decision)

    def test_reopen_rebuilds_the_same_orders_and_keeps_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            ledger, broker, (intent, decision) = self._run(tmp)
            self.assertEqual(verify_order_log(tmp / "orders.jsonl"), broker.head_sha256)
            ledger2 = FinancialLedger.open(tmp / "ledger.jsonl")
            broker2 = SimulatedSpotBroker.open(tmp / "orders.jsonl", ledger2, FILTERS)
            self.assertEqual(broker2.orders(), broker.orders())
            self.assertEqual(broker2.head_sha256, broker.head_sha256)
            self.assertIs(broker2.submit(intent, decision).status, OrderStatus.FILLED)
            broker2.on_bar(_bar(T0))
            self.assertEqual(sum(e.kind is EventKind.FILL for e in ledger2.events), 1)

    def test_crash_between_ledger_fill_and_order_log_is_reconciled(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self._run(tmp)
            log = tmp / "orders.jsonl"
            lines = log.read_text(encoding="utf-8").splitlines(keepends=True)
            log.write_text("".join(lines[:-1]), encoding="utf-8")  # FILLED line lost
            ledger = FinancialLedger.open(tmp / "ledger.jsonl")
            broker = SimulatedSpotBroker.open(log, ledger, FILTERS)
            filled = [r for r in broker.orders() if r.status is OrderStatus.FILLED]
            self.assertEqual(len(filled), 1)
            self.assertEqual(filled[0].reason, BrokerReason.RECONCILED_FROM_LEDGER)
            self.assertEqual(broker.on_bar(_bar(T0)), ())
            self.assertEqual(sum(e.kind is EventKind.FILL for e in ledger.events), 1)

    def test_tampered_order_log_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self._run(tmp)
            log = tmp / "orders.jsonl"
            text = log.read_text(encoding="utf-8")
            log.write_text(text.replace('"status":"REJECTED"', '"status":"NEW"', 1),
                           encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_order_log(log)
            with self.assertRaises(ValueError):
                SimulatedSpotBroker.open(log, FinancialLedger.open(tmp / "ledger.jsonl"),
                                         FILTERS)


if __name__ == "__main__":
    unittest.main()
