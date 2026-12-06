"""TB-009-A: daily stop / daily target in the risk engine and the daily journal.

All prices are fabricated. Nothing here is a broker order or a profitability claim.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from trader_binance.daily_journal import (
    NO_NEW_ENTRY_INTENT, WARMUP, DayOutcome, build_daily_journal, decision_day,
    verify_journal, write_journal,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.risk_engine import (
    AccountSnapshot, DailyLimits, EntryRequest, RiskAction, RiskEngine, RiskPolicy,
    RiskReason, RiskVerdict, SymbolRules,
)
from trader_binance.strategy_plugin import evaluate_strategy

D = Decimal
UTC = timezone.utc
AT = datetime(2024, 3, 10, 12, tzinfo=UTC)
BTC = SymbolRules("BTCUSDT", D("0.001"), D("0.001"), D("5"))
# TB-007-A default policy hash on develop before TB-009-A: must not change.
TB007A_DEFAULT_SHA = "956625bb7128d60fe1bcaf10e868e62a6cef20940b2b696e216390d051734260"


def daily_policy(**kw):
    return RiskPolicy(groups=(), daily=DailyLimits(**kw))


def request(equity="200", day_start="200", realized="0", entries=0, wanted="10",
            month=None):
    acct = AccountSnapshot(D(equity), D("200"), D(month or "200"), (),
                           None if day_start is None else D(day_start), D(realized), entries)
    return EntryRequest("BTCUSDT", "b-1", AT, D("50"), D("1"), D(wanted), acct)


class DailyPolicyTests(unittest.TestCase):
    def test_disabled_daily_keeps_tb007a_hash(self):
        self.assertEqual(RiskPolicy().policy_sha256, TB007A_DEFAULT_SHA)
        self.assertNotEqual(RiskPolicy(daily=DailyLimits(D("0.03"))).policy_sha256,
                            TB007A_DEFAULT_SHA)
        self.assertNotEqual(RiskPolicy(daily=DailyLimits(D("0.03"))).policy_sha256,
                            RiskPolicy(daily=DailyLimits(D("0.04"))).policy_sha256)

    def test_validation_and_incoherent_hierarchy_is_refused(self):
        with self.assertRaises(ValueError):
            DailyLimits(D("0"))
        with self.assertRaises(ValueError):
            DailyLimits(target_pause_fraction=D("1.5"))
        with self.assertRaises(ValueError):
            DailyLimits(max_entries=0)
        with self.assertRaises(ValueError):
            DailyLimits(max_entries=True)
        with self.assertRaises(ValueError):  # daily stop below the risk of one trade
            RiskPolicy(daily=DailyLimits(D("0.01")))
        with self.assertRaises(ValueError):  # daily stop above the monthly lock
            RiskPolicy(daily=DailyLimits(D("0.07")))
        with self.assertRaises(ValueError):
            RiskPolicy(daily="3%")
        with self.assertRaises(ValueError):
            AccountSnapshot(D("200"), D("200"), D("200"), (), D("200"), D("0"), -1)


class DailyEngineTests(unittest.TestCase):
    def evaluate(self, policy, **kw):
        return RiskEngine(policy, BTC).evaluate_entry(request(**kw))

    def test_missing_day_state_fails_closed(self):
        d = self.evaluate(daily_policy(loss_limit_fraction=D("0.03")), day_start=None)
        self.assertEqual(d.reasons, (RiskReason.DAILY_STATE_MISSING,))
        self.assertEqual(d.approved_quantity, 0)

    def test_daily_stop_blocks_new_entries(self):
        d = self.evaluate(daily_policy(loss_limit_fraction=D("0.03")), equity="194")
        self.assertEqual((d.verdict, d.reasons),
                         (RiskVerdict.REJECTED, (RiskReason.DAILY_LOSS_LIMIT_REACHED,)))

    def test_daily_stop_caps_the_risk_budget(self):
        # Day lost 2.5 of a 6.0 daily budget: 3.5 left, below 2% x 197.5 = 3.95.
        d = self.evaluate(daily_policy(loss_limit_fraction=D("0.03")), equity="197.5")
        self.assertEqual(d.verdict, RiskVerdict.REDUCED)
        self.assertIn(RiskReason.DAILY_BUDGET_CAP, d.reasons)
        self.assertLessEqual(d.risk_quote, D("3.5"))
        self.assertGreater(d.approved_quantity, 0)

    def test_daily_target_pauses_and_never_enlarges(self):
        policy = daily_policy(target_pause_fraction=D("0.03"))
        hit = self.evaluate(policy, realized="6")
        self.assertEqual(hit.reasons, (RiskReason.DAILY_TARGET_PAUSE,))
        below = self.evaluate(policy, realized="5.99")
        plain = RiskEngine(RiskPolicy(groups=()), BTC).evaluate_entry(request(realized="5.99"))
        self.assertEqual(below.approved_quantity, plain.approved_quantity)
        self.assertEqual(below.risk_quote, plain.risk_quote)
        # A losing day is not "chased": same size as an untouched day.
        losing = self.evaluate(policy, realized="-4", equity="196")
        self.assertLessEqual(losing.risk_quote, D("0.02") * D("196"))

    def test_entry_cap_per_day(self):
        policy = daily_policy(max_entries=2)
        self.assertEqual(self.evaluate(policy, entries=2).reasons,
                         (RiskReason.DAILY_ENTRY_CAP,))
        self.assertGreater(self.evaluate(policy, entries=1).approved_quantity, 0)

    def test_without_daily_policy_day_fields_are_ignored(self):
        engine = RiskEngine(RiskPolicy(groups=()), BTC)
        a = engine.evaluate_entry(request(day_start=None))
        b = engine.evaluate_entry(request(day_start="300", realized="50", entries=99))
        self.assertEqual((a.verdict, a.reasons), (b.verdict, b.reasons))
        self.assertEqual(a.approved_quantity, b.approved_quantity)
        self.assertGreater(a.approved_quantity, 0)


# --- Integration with the evaluator and the journal ------------------------

PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
STEP = timedelta(hours=1)
START = datetime(2024, 1, 1, tzinfo=UTC)
COSTS = CostAssumptions(D("10"), D("5"))
RULES = SymbolRules("BTCUSDT", D("0.0001"), D("0.0001"), D("5"))


def dataset(prices):
    evidence = []
    for i, p in enumerate(prices):
        t = START + STEP * i
        v = D(p)
        c = Candle(PAIR, STEP, t, t + STEP, v, v + 5, v - 5, v, D("1"), None,
                   "TB009A_SYNTHETIC", f"b-{i}", True)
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


@dataclass(frozen=True, slots=True)
class Toggle:
    """In for 3 bars, out for 3 bars: produces several round trips per day."""

    base_quantity: Decimal = D("0.001")
    family: str = "toggle"
    variant_id: str = "v1"
    params: tuple = ()
    warmup_bars: int = 1

    def target_exposure(self, admitted, previous):
        return D(1) if (len(admitted) // 3) % 2 == 0 else D(0)


CRASH = [1000 + 10 * i for i in range(30)] + [1290 - 40 * i for i in range(1, 31)]


def run(prices, spec, policy):
    evidence, window = dataset(prices)
    return evaluate_strategy(evidence, window, spec, initial_quote_cash=D("200"),
                             costs=COSTS, risk=RiskEngine(policy, RULES))


def by_day(decisions):
    days = {}
    for d in decisions:
        days.setdefault(decision_day(d.decided_at), []).append(d)
    return days


class DailyIntegrationTests(unittest.TestCase):
    def test_daily_stop_locks_the_rest_of_the_day(self):
        policy = RiskPolicy(atr_period=5, groups=(), monthly_loss_limit_fraction=D("0.20"),
                            daily=DailyLimits(D("0.03")))
        result = run(CRASH, AlwaysIn(), policy)
        reasons = {r for d in result.risk_decisions for r in d.reasons}
        self.assertIn(RiskReason.DAILY_LOSS_LIMIT_REACHED, reasons)
        for decisions in by_day(result.risk_decisions).values():
            locked = False
            for d in decisions:
                if d.action is RiskAction.ENTRY and locked:
                    self.assertEqual(d.approved_quantity, 0)
                if RiskReason.DAILY_LOSS_LIMIT_REACHED in d.reasons:
                    locked = True
        # Exits are never blocked by the daily stop.
        stops = [d for d in result.risk_decisions if d.action is RiskAction.STOP_EXIT]
        self.assertTrue(all(d.verdict is RiskVerdict.APPROVED for d in stops))

    def test_entry_cap_holds_per_utc_day(self):
        loose = dict(atr_period=5, groups=(), monthly_loss_limit_fraction=D("0.20"))
        free = run(CRASH, AlwaysIn(), RiskPolicy(**loose))
        result = run(CRASH, AlwaysIn(), RiskPolicy(**loose, daily=DailyLimits(max_entries=1)))
        approved = lambda r: [d for d in r.risk_decisions  # noqa: E731
                              if d.action is RiskAction.ENTRY and d.approved_quantity > 0]
        self.assertGreater(len(approved(free)), len(approved(result)))
        self.assertIn(RiskReason.DAILY_ENTRY_CAP,
                      {r for d in result.risk_decisions for r in d.reasons})
        for decisions in by_day(result.risk_decisions).values():
            approved = [d for d in decisions
                        if d.action is RiskAction.ENTRY and d.approved_quantity > 0]
            self.assertLessEqual(len(approved), 1)

    def test_daily_target_pauses_after_realized_profit(self):
        rising = [1000 + 15 * i for i in range(72)]
        free = run(rising, Toggle(), RiskPolicy(atr_period=5, groups=()))
        capped = run(rising, Toggle(), RiskPolicy(
            atr_period=5, groups=(), daily=DailyLimits(target_pause_fraction=D("0.001"))))
        count = lambda r: sum(1 for d in r.risk_decisions  # noqa: E731
                              if d.action is RiskAction.ENTRY and d.approved_quantity > 0)
        self.assertLess(count(capped), count(free))
        self.assertIn(RiskReason.DAILY_TARGET_PAUSE,
                      {r for d in capped.risk_decisions for r in d.reasons})

    def test_journal_records_days_without_trades(self):
        policy = RiskPolicy(atr_period=5, groups=(), monthly_loss_limit_fraction=D("0.20"),
                            daily=DailyLimits(D("0.03")))
        result = run(CRASH + [100] * 30, AlwaysIn(), policy)
        journal = build_daily_journal(result, "BTCUSDT")
        self.assertEqual([r.day for r in journal], sorted({r.day for r in journal}))
        self.assertTrue(any(r.outcome is DayOutcome.TRADED for r in journal))
        quiet = [r for r in journal if r.outcome is DayOutcome.NO_TRADE]
        self.assertTrue(quiet)
        for r in quiet:  # a day without a trade always says why
            self.assertTrue(r.reasons)
            self.assertEqual(r.entries, 0)
        self.assertTrue(any("RISK_DAILY_LOSS_LIMIT_REACHED" in r.reasons for r in journal))
        self.assertEqual(sum(r.decisions for r in journal), len(result.observations))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "journal.jsonl"
            head = write_journal(path, journal)
            self.assertEqual(verify_journal(path), head)
            lines = path.read_text(encoding="utf-8").splitlines()
            lines[0] = lines[0].replace('"entries":', '"entries":1', 1)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_journal(path)

    def test_journal_without_risk_engine(self):
        evidence, window = dataset([1000] * 50)
        result = evaluate_strategy(evidence, window, AlwaysIn(warmup_bars=3),
                                   initial_quote_cash=D("200"), costs=COSTS)
        journal = build_daily_journal(result, "BTCUSDT")
        self.assertEqual(journal[0].outcome, DayOutcome.TRADED)
        self.assertIn(WARMUP, journal[0].reasons)
        self.assertEqual(journal[1].outcome, DayOutcome.NO_TRADE)
        self.assertEqual(journal[1].reasons, (NO_NEW_ENTRY_INTENT,))

    def test_decision_day_uses_bar_open(self):
        self.assertEqual(decision_day(datetime(2024, 1, 2, tzinfo=UTC)).isoformat(),
                         "2024-01-01")
        with self.assertRaises(ValueError):
            decision_day(datetime(2024, 1, 2))


if __name__ == "__main__":
    unittest.main()
