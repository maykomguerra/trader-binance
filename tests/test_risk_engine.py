"""TB-007-A: independent offline risk engine and its integration in the evaluator.

All prices are fabricated. Nothing here is a broker order or a profitability claim.
"""
from dataclasses import FrozenInstanceError, dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, IntentSide, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.risk_engine import (
    AccountSnapshot, CorrelationGroup, EntryRequest, OpenPosition, RiskAction,
    RiskEngine, RiskPolicy, RiskReason, RiskVerdict, SymbolRules, audit_lines,
    stop_hit, verify_audit, write_audit,
)
from trader_binance.strategy_plugin import (
    DecisionState, EquityFractionSizing, evaluate_strategy,
)

D = Decimal
UTC = timezone.utc
AT = datetime(2024, 3, 10, tzinfo=UTC)
BTC = SymbolRules("BTCUSDT", D("0.001"), D("0.001"), D("5"))
NO_GROUPS = RiskPolicy(groups=())


def request(price="50", atr="1", wanted="10", equity="200", peak=None,
            month=None, positions=(), symbol="BTCUSDT"):
    return EntryRequest(
        symbol, "b-1", AT, D(price), None if atr is None else D(atr), D(wanted),
        AccountSnapshot(D(equity), D(peak or equity), D(month or equity), positions),
    )


class PolicyTests(unittest.TestCase):
    def test_owner_defaults(self):
        p = RiskPolicy()
        self.assertEqual(p.risk_per_trade_fraction, D("0.02"))  # Owner: 2%
        self.assertEqual(p.monthly_loss_limit_fraction, D("0.06"))  # Elder default
        self.assertEqual((p.atr_period, p.stop_atr_multiple), (20, D("2")))
        self.assertEqual((p.drawdown_step_fraction, p.drawdown_size_cut_fraction),
                         (D("0.10"), D("0.20")))
        self.assertEqual(len(p.policy_sha256), 64)
        self.assertNotEqual(p.policy_sha256,
                            RiskPolicy(monthly_loss_limit_fraction=D("0.05")).policy_sha256)

    def test_policy_is_immutable_and_validated(self):
        p = RiskPolicy()
        with self.assertRaises(FrozenInstanceError):
            p.risk_per_trade_fraction = D("1")
        with self.assertRaises(ValueError):
            RiskPolicy(risk_per_trade_fraction=D("0.10"))  # above monthly limit
        with self.assertRaises(ValueError):
            RiskPolicy(monthly_loss_limit_fraction=D("1.5"))
        with self.assertRaises(ValueError):
            CorrelationGroup("x", frozenset({"BTCUSDT"}), D("0.5"))


class EntryTests(unittest.TestCase):
    def engine(self, policy=NO_GROUPS, rules=BTC):
        return RiskEngine(policy, rules)

    def test_two_percent_risk_via_atr_stop(self):
        d = self.engine().evaluate_entry(request())
        # distance = 2 x ATR(1) = 2; budget = 2% x 200 = 4 -> 2 units.
        self.assertEqual(d.verdict, RiskVerdict.REDUCED)
        self.assertEqual(d.reasons, (RiskReason.RISK_PER_TRADE_CAP,))
        self.assertEqual((d.approved_quantity, d.stop_price, d.risk_quote),
                         (D("2"), D("48"), D("4")))

    def test_volatility_scales_size(self):
        calm = self.engine().evaluate_entry(request(atr="1"))
        wild = self.engine().evaluate_entry(request(atr="2"))
        self.assertEqual(wild.approved_quantity * 2, calm.approved_quantity)
        self.assertEqual(wild.risk_quote, calm.risk_quote)

    def test_within_limits_is_approved_unchanged(self):
        d = self.engine().evaluate_entry(request(wanted="1.5"))
        self.assertEqual((d.verdict, d.reasons), (RiskVerdict.APPROVED,
                                                  (RiskReason.WITHIN_LIMITS,)))
        self.assertEqual(d.approved_quantity, D("1.5"))

    def test_monthly_lock_blocks_and_caps(self):
        locked = self.engine().evaluate_entry(request(equity="188", peak="200", month="200"))
        self.assertEqual(locked.reasons, (RiskReason.MONTHLY_LIMIT_REACHED,))
        self.assertEqual(locked.approved_quantity, 0)
        # 10 lost of 12 allowed: only 2 of risk left (< 2% x 190 = 3.8).
        capped = self.engine().evaluate_entry(request(equity="190", peak="200", month="200"))
        self.assertIn(RiskReason.MONTHLY_BUDGET_CAP, capped.reasons)
        self.assertEqual(capped.risk_quote, D("2"))

    def test_open_risk_counts_against_month(self):
        eth = OpenPosition("ETHUSDT", D("1"), D("100"), D("120"), D("89"))  # 11 at risk
        d = self.engine().evaluate_entry(request(positions=(eth,)))
        self.assertEqual(d.risk_quote, D("1"))  # 12 - 11
        eth_full = OpenPosition("ETHUSDT", D("1"), D("100"), D("120"), D("88"))
        self.assertEqual(self.engine().evaluate_entry(request(positions=(eth_full,))).reasons,
                         (RiskReason.MONTHLY_LIMIT_REACHED,))
        # Stop at/above entry (breakeven) frees the month budget.
        safe = OpenPosition("ETHUSDT", D("1"), D("100"), D("130"), D("100"))
        self.assertEqual(self.engine().evaluate_entry(request(positions=(safe,))).risk_quote,
                         D("4"))

    def test_drawdown_cuts_twenty_percent_per_ten(self):
        cases = {"200": D("1"), "181": D("1"), "180": D("0.8"),
                 "170": D("0.8"), "158": D("0.6")}
        for equity, mult in cases.items():
            d = self.engine().evaluate_entry(request(equity=equity, peak="200"))
            self.assertEqual(d.size_multiplier, mult, equity)
            self.assertLessEqual(d.risk_quote, D("0.02") * D(equity) * mult)
        halt = RiskEngine(RiskPolicy(groups=(), drawdown_size_cut_fraction=D("0.5")), BTC)
        d = halt.evaluate_entry(request(equity="158", peak="200"))
        self.assertEqual(d.reasons, (RiskReason.DRAWDOWN_HALT,))

    def test_btc_eth_combined_exposure(self):
        engine = self.engine(RiskPolicy())  # default BTC+ETH group at 50%
        eth = OpenPosition("ETHUSDT", D("0.9"), D("100"), D("100"), D("99"))  # 90 of 100 used
        d = engine.evaluate_entry(request(positions=(eth,)))
        self.assertEqual(d.reasons, (RiskReason.GROUP_EXPOSURE_CAP,))
        self.assertEqual(d.approved_quantity, D("0.2"))  # 10 quote / 50
        eth_full = OpenPosition("ETHUSDT", D("1"), D("100"), D("100"), D("99"))
        self.assertEqual(engine.evaluate_entry(request(positions=(eth_full,))).reasons,
                         (RiskReason.GROUP_EXPOSURE_FULL,))

    def test_below_exchange_minimum_is_refused_not_rounded_up(self):
        # Budget 4, distance 2000 -> 0.002 BTC x 5000 = 10 quote < 20 minimum.
        strict = SymbolRules("BTCUSDT", D("0.001"), D("0.001"), D("20"))
        d = self.engine(rules=strict).evaluate_entry(request(atr="1000", price="5000"))
        self.assertEqual(d.verdict, RiskVerdict.REJECTED)
        self.assertEqual(d.reasons, (RiskReason.BELOW_EXCHANGE_MINIMUM,))
        self.assertEqual(d.approved_quantity, 0)
        # Floors to the lot step, never up.
        d = self.engine().evaluate_entry(request(wanted="0.1239"))
        self.assertEqual(d.approved_quantity, D("0.123"))

    def test_other_refusals(self):
        e = self.engine()
        pos = OpenPosition("BTCUSDT", D("0.1"), D("50"), D("50"), D("49"))
        self.assertEqual(e.evaluate_entry(request(positions=(pos,))).reasons,
                         (RiskReason.POSITION_ALREADY_OPEN,))
        self.assertEqual(e.evaluate_entry(request(atr=None)).reasons,
                         (RiskReason.INSUFFICIENT_ATR_HISTORY,))
        self.assertEqual(e.evaluate_entry(request(atr="30")).reasons,
                         (RiskReason.NON_POSITIVE_STOP,))
        with self.assertRaises(ValueError):
            e.evaluate_entry(request(symbol="ETHUSDT"))

    def test_stop_check(self):
        self.assertTrue(stop_hit(D("48"), D("48")))
        self.assertFalse(stop_hit(D("48.01"), D("48")))
        self.assertFalse(stop_hit(D("1"), None))


class AuditTests(unittest.TestCase):
    def test_chain_detects_tampering(self):
        e = RiskEngine(NO_GROUPS, BTC)
        decisions = (e.evaluate_entry(request()),
                     e.record_exit(symbol="BTCUSDT", source_event_id="b-2", decided_at=AT,
                                   reference_price=D("47"), quantity=D("2"),
                                   stop_hit=True, stop_price=D("48"), equity_quote=D("194")))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "risk.jsonl"
            head = write_audit(path, decisions)
            self.assertEqual(verify_audit(path), head)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertIn('"approved_quantity":"2', lines[0])
            self.assertIn('"action":"STOP_EXIT"', lines[1])
            self.assertIn(e.policy.policy_sha256, lines[0])
            path.write_text(lines[0].replace('"approved_quantity":"2', '"approved_quantity":"3') + "\n" + lines[1] + "\n",
                            encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_audit(path)
        self.assertEqual(len(audit_lines(decisions)), 2)


# --- Integration with the TB-006 evaluator ---------------------------------

PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
STEP = timedelta(hours=1)
START = datetime(2024, 1, 1, tzinfo=UTC)
COSTS = CostAssumptions(D("10"), D("5"))
RULES = SymbolRules("BTCUSDT", D("0.0001"), D("0.0001"), D("5"))
FAST = RiskPolicy(atr_period=5, groups=())


def dataset(prices):
    evidence = []
    for i, p in enumerate(prices):
        t = START + STEP * i
        v = D(p)
        c = Candle(PAIR, STEP, t, t + STEP, v, v + 5, v - 5, v, D("1"), None,
                   "TB007A_SYNTHETIC", f"b-{i}", True)
        evidence.append(CandleReceipt(c, c.close_time, c.close_time))
    end = START + STEP * len(prices)
    return tuple(evidence), HistoricalWindow(PAIR, STEP, START, end, end, len(prices))


@dataclass(frozen=True, slots=True)
class AlwaysIn:
    base_quantity: Decimal = D("0.001")
    family: str = "always_in"
    variant_id: str = "v1"
    params: tuple = ()
    warmup_bars: int = 1

    def target_exposure(self, admitted, previous):
        return D(1)


class IntegrationTests(unittest.TestCase):
    def run_crash(self, policy=FAST):
        prices = [1000 + 10 * i for i in range(30)] + [1290 - 40 * i for i in range(1, 31)]
        evidence, window = dataset(prices)
        return evaluate_strategy(evidence, window, AlwaysIn(), initial_quote_cash=D("200"),
                                 costs=COSTS, risk=RiskEngine(policy, RULES))

    def test_risk_sizes_stops_and_locks(self):
        result = self.run_crash()
        self.assertEqual(result.status, SimulationStatus.COMPLETE)
        entries = [d for d in result.risk_decisions if d.action is RiskAction.ENTRY]
        first = entries[0]
        self.assertEqual(first.reasons, (RiskReason.INSUFFICIENT_ATR_HISTORY,))
        approved = [d for d in entries if d.approved_quantity > 0]
        self.assertTrue(approved)
        for d in approved:  # never more than 2% of marked equity at risk
            self.assertLessEqual(d.risk_quote, D("0.02") * d.equity_quote)
        stops = [d for d in result.risk_decisions if d.action is RiskAction.STOP_EXIT]
        self.assertTrue(stops)
        self.assertIn(DecisionState.RISK_STOP, {o.state for o in result.observations})
        reasons = {r for d in entries for r in d.reasons}
        self.assertIn(RiskReason.MONTHLY_LIMIT_REACHED, reasons)
        # Fills only from what the engine approved or forced.
        approved_ids = {d.source_event_id for d in approved} | {d.source_event_id for d in stops}
        self.assertTrue({f.signal_event_id for f in result.strategy.fills} <= approved_ids)
        # Ends flat after the crash; loss stays far from the unprotected run.
        bare = evaluate_strategy(*dataset([1000 + 10 * i for i in range(30)]
                                          + [1290 - 40 * i for i in range(1, 31)]),
                                 AlwaysIn(), initial_quote_cash=D("200"), costs=COSTS,
                                 sizing=EquityFractionSizing())
        self.assertGreater(result.strategy.final_gross_equity_quote,
                           bare.strategy.final_gross_equity_quote)

    def test_audit_of_a_run_verifies(self):
        result = self.run_crash()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run.jsonl"
            write_audit(path, result.risk_decisions)
            verify_audit(path)
            self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()),
                             len(result.risk_decisions))

    def test_strategy_cannot_bypass_engine(self):
        result = self.run_crash()
        buys = [i for i in result.generated_intents if i.side is IntentSide.BUY]
        approved = {d.source_event_id: d.approved_quantity for d in result.risk_decisions
                    if d.action is RiskAction.ENTRY}
        for intent in buys:
            self.assertEqual(intent.base_quantity, approved[intent.source_event_id])

    def test_mismatched_symbol_rules_fail_closed(self):
        evidence, window = dataset([100] * 10)
        eth = SymbolRules("ETHUSDT", D("0.001"), D("0.001"), D("5"))
        with self.assertRaises(ValueError):
            evaluate_strategy(evidence, window, AlwaysIn(), initial_quote_cash=D("200"),
                              costs=COSTS, risk=RiskEngine(FAST, eth))

    def test_without_risk_nothing_changes(self):
        evidence, window = dataset([1000 + 10 * i for i in range(20)])
        plain = evaluate_strategy(evidence, window, AlwaysIn(),
                                  initial_quote_cash=D("200"), costs=COSTS)
        self.assertEqual(plain.risk_decisions, ())


if __name__ == "__main__":
    unittest.main()
