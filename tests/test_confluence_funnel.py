"""TB-009-B/C + funnel: structure features, regime, confluence, event study.

All prices are fabricated. Nothing here is an order, a broker call or a
profitability claim. The central checks are causality (truncation and
no-repaint), "layers only restrict" and an auditable reason for every
NO_TRADE.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import random
import tempfile
import unittest

from trader_binance.confluence import (
    BreakoutSetup, ConfluenceFunnel, ContextEffect, DmiTrendVote, DowStructureVote,
    EventCalendar, EventWindow, FibPullbackSetup, FIB_PLACEBO_RATIOS, ImpulseVote,
    SetupSignal, SmaTrendVote, Stage, Verdict, Vote, ablation_variants,
    build_decision_records, verify_decision_records, write_decision_records,
)
from trader_binance.event_study import EventVerdict, ExitReason, study_setup_events
from trader_binance.indicators import atr_wilder
from trader_binance.market import Candle, SpotSymbol
from trader_binance.market_structure import (
    PivotKind, StructureTrend, UpSwing, Pivot, breaks_last_low, confirmed_pivots,
    dow_trend, last_up_swing, touch_with_rejection,
)
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.regime import (
    Direction, RegimeSeries, RegimeThresholds, Volatility, build_regime_series,
    calibrate_tharp_thresholds, dmi_series, wilder_atr_series,
)
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.risk_engine import DailyLimits, RiskEngine, RiskPolicy, SymbolRules
from trader_binance.strategy_plugin import check_spec, evaluate_strategy

D = Decimal
UTC = timezone.utc
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
START = datetime(2024, 1, 1, tzinfo=UTC)
COSTS = CostAssumptions(D("10"), D("5"))


def candles(closes, *, step=HOUR, start=START, spread="0.004"):
    """OHLC around a close path: open = previous close, wicks +/- spread."""
    out, prev = [], D(closes[0])
    s = D(spread)
    for i, c in enumerate(closes):
        c = D(c)
        o = prev
        hi, lo = max(o, c) * (1 + s), min(o, c) * (1 - s)
        t = start + step * i
        out.append(Candle(PAIR, step, t, t + step, o, hi, lo, c, D("1"), None,
                          "TB009_SYNTHETIC", f"b-{i}", True))
        prev = c
    return tuple(out)


def walk(seed, n, start=30000.0, drift=0.0005, vol=0.012):
    rng = random.Random(seed)
    price, out = start, []
    for _ in range(n):
        price *= 1 + drift + rng.gauss(0, vol)
        out.append(f"{max(price, 1):.2f}")
    return out


def zigzag(n, start=100.0, up=6, down=3, step_up=0.02, step_down=0.015):
    out, price, i = [], start, 0
    while len(out) < n:
        for _ in range(up):
            price *= 1 + step_up
            out.append(f"{price:.4f}")
        for _ in range(down):
            price *= 1 - step_down
            out.append(f"{price:.4f}")
        i += 1
    return out[:n]


# --- stubs to drive each funnel stage deterministically -----------------------

@dataclass(frozen=True)
class StubSetup:
    fire: bool = True
    invalidation_ratio: Decimal = D("0.98")
    target_ratio: Decimal = D("1.06")
    setup_id: str = "stub"
    warmup_bars: int = 2

    def signal(self, bars):
        if not self.fire:
            return None
        c = bars[-1].close
        return SetupSignal(self.setup_id, bars[-1].close_time, c,
                           c * self.invalidation_ratio, c * self.target_ratio, "stub")


@dataclass(frozen=True)
class StubVote:
    value: int
    label: str = "v"
    warmup_bars: int = 1

    @property
    def name(self):
        return self.label

    def vote(self, bars):
        return Vote(self.label, self.value, "stub")


def funnel(**kw):
    base = dict(variant_label="t", setups=(StubSetup(),),
                components=(StubVote(1, "a"), StubVote(1, "b")), min_score=2,
                min_reward_risk=D("2"), cost_bps_per_side=D("15"),
                base_quantity=D("0.001"), lookback_bars=20)
    base.update(kw)
    return ConfluenceFunnel(**base)


def regime_label_series(direction, trending=True, at=START):
    from trader_binance.regime import RegimeLabel
    return RegimeSeries((RegimeLabel(at, at, direction, Volatility.CALM, trending,
                                     D("0"), D("0.01"), "x"),))


class MarketStructureTests(unittest.TestCase):
    def test_pivot_is_confirmed_only_k_bars_later(self):
        bars = candles(["100", "101", "102", "105", "103", "102", "101", "100"])
        k = 2
        none_yet = confirmed_pivots(bars[:5], k, as_of=bars[4].close_time)
        self.assertNotIn(PivotKind.HIGH, {p.kind for p in none_yet})
        got = confirmed_pivots(bars[:6], k, as_of=bars[5].close_time)
        highs = [p for p in got if p.kind is PivotKind.HIGH]
        self.assertEqual(len(highs), 1)
        self.assertEqual(highs[0].bar_open_time, bars[3].open_time)
        self.assertEqual(highs[0].confirmed_at, bars[5].close_time)

    def test_truncation_and_no_repaint_on_random_paths(self):
        for seed in range(6):
            bars = candles(walk(seed, 160))
            full = confirmed_pivots(bars, 3, as_of=bars[-1].close_time)
            for t in range(10, len(bars), 7):
                prefix = confirmed_pivots(bars[:t + 1], 3, as_of=bars[t].close_time)
                expected = tuple(p for p in full if p.confirmed_at <= bars[t].close_time)
                self.assertEqual(prefix, expected, (seed, t))

    def test_future_candle_is_refused(self):
        bars = candles(walk(1, 20))
        with self.assertRaises(ValueError):
            confirmed_pivots(bars, 2, as_of=bars[10].close_time)

    def test_dow_trend_and_structure_break(self):
        up = candles(zigzag(80))
        pivots = confirmed_pivots(up, 2, as_of=up[-1].close_time)
        self.assertEqual(dow_trend(pivots), StructureTrend.UP)
        down = candles(list(reversed(zigzag(80))))
        self.assertEqual(dow_trend(confirmed_pivots(down, 2, as_of=down[-1].close_time)),
                         StructureTrend.DOWN)
        self.assertEqual(dow_trend(()), StructureTrend.UNDEFINED)
        low = [p for p in pivots if p.kind is PivotKind.LOW][-1]
        self.assertTrue(breaks_last_low(low.price - 1, pivots))
        self.assertFalse(breaks_last_low(low.price + 1, pivots))

    def test_fibonacci_levels_and_rejection(self):
        t = START
        swing = UpSwing(Pivot(PivotKind.LOW, t, t, D("100")),
                        Pivot(PivotKind.HIGH, t + HOUR, t + HOUR, D("200")))
        self.assertEqual(swing.retracement(D("0.5")), D("150"))
        self.assertEqual(swing.retracement(D("0.618")), D("138.2"))
        self.assertEqual(swing.extension(D("1.272")), D("227.2"))
        bar = Candle(PAIR, HOUR, t, t + HOUR, D("155"), D("156"), D("150.5"), D("153"),
                     D("1"), None, "S", "x", True)
        self.assertTrue(touch_with_rejection(bar, D("150"), D("4")))
        self.assertFalse(touch_with_rejection(bar, D("150"), D("1")))  # too far
        closes_below = replace(bar, close=D("151"), open=D("151"))
        self.assertFalse(touch_with_rejection(closes_below, D("152"), D("8")))

    def test_last_up_swing_uses_low_before_high(self):
        bars = candles(zigzag(60))
        pivots = confirmed_pivots(bars, 2, as_of=bars[-1].close_time)
        swing = last_up_swing(pivots)
        self.assertIsNotNone(swing)
        self.assertLess(swing.low.bar_open_time, swing.high.bar_open_time)
        self.assertLess(swing.low.price, swing.high.price)


class RegimeTests(unittest.TestCase):
    def test_atr_series_matches_point_function(self):
        bars = candles(walk(3, 80))
        series = wilder_atr_series(bars, 14)
        for i in (14, 15, 40, 79):
            self.assertEqual(series[i], atr_wilder(bars[:i + 1], 14,
                                                   as_of=bars[i].close_time).value)
        self.assertIsNone(series[13])

    def test_dmi_is_bounded_and_truncation_stable(self):
        bars = candles(walk(4, 120))
        full = dmi_series(bars, 14)
        self.assertIsNone(full[26])
        self.assertIsNotNone(full[27])
        for i in range(27, 120, 13):
            v = full[i]
            for x in (v.plus_di, v.minus_di, v.adx):
                self.assertTrue(D(0) <= x <= D(100))
            self.assertEqual(dmi_series(bars[:i + 1], 14)[-1], v)

    def test_calibration_refuses_sealed_2025(self):
        daily = candles(walk(5, 330, drift=0.001, vol=0.03), step=DAY,
                        start=datetime(2024, 3, 1, tzinfo=UTC))
        self.assertGreater(daily[-1].close_time, datetime(2025, 1, 1, tzinfo=UTC))
        with self.assertRaises(ValueError):
            calibrate_tharp_thresholds(daily)
        ok = calibrate_tharp_thresholds(daily[:250])
        self.assertLess(ok.calibrated_until, date(2025, 1, 1))
        with self.assertRaises(ValueError):
            RegimeThresholds(D("0.1"), D("0.03"), calibrated_until=date(2025, 1, 1))

    def test_labels_direction_and_point_in_time_lookup(self):
        th = RegimeThresholds(D("0.10"), D("0.03"), lookback=20, atr_period=10, dmi_period=5)
        rising = candles([f"{100 * 1.01 ** i:.4f}" for i in range(60)], step=DAY)
        labels = build_regime_series(rising, th, latency=HOUR)
        self.assertEqual(labels[-1].direction, Direction.UP)
        flat = candles(["100", "101"] * 30, step=DAY)
        self.assertEqual(build_regime_series(flat, th)[-1].direction, Direction.SIDEWAYS)
        series = RegimeSeries(labels)
        first = labels[0]
        self.assertIsNone(series.at(first.as_of))           # latency not elapsed
        self.assertEqual(series.at(first.available_at), first)
        self.assertEqual(series.at(rising[-1].close_time + DAY), labels[-1])
        # truncation: labels from a prefix equal the prefix of labels
        short = build_regime_series(rising[:40], th, latency=HOUR)
        self.assertEqual(short, labels[:len(short)])


class FunnelStageTests(unittest.TestCase):
    bars = candles(walk(7, 40))

    def test_contract_validation(self):
        check_spec(funnel())
        with self.assertRaises(ValueError):
            funnel(allowed_directions=frozenset({Direction.DOWN}))
        with self.assertRaises(ValueError):
            funnel(components=tuple(StubVote(1, f"c{i}") for i in range(6)), min_score=1)
        with self.assertRaises(ValueError):
            funnel(min_score=3)
        with self.assertRaises(ValueError):
            funnel(components=(SmaTrendVote(50),), min_score=1, lookback_bars=20)

    def test_each_layer_vetoes_with_reason(self):
        b = self.bars
        self.assertEqual(funnel(lookback_bars=60).decide(b).reasons, ("WARMUP",))
        d = funnel(regime=RegimeSeries(())).decide(b)
        self.assertEqual((d.stage, d.reasons), (Stage.REGIME, ("REGIME_UNAVAILABLE",)))
        d = funnel(regime=regime_label_series(Direction.DOWN)).decide(b)
        self.assertEqual(d.reasons, ("REGIME_DOWN",))
        d = funnel(regime=regime_label_series(Direction.UP, trending=False),
                   require_trending=True).decide(b)
        self.assertEqual(d.reasons, ("REGIME_NO_TREND",))
        d = funnel(setups=(StubSetup(fire=False),)).decide(b)
        self.assertEqual((d.stage, d.reasons), (Stage.SETUP, ("NO_SETUP",)))
        d = funnel(components=(StubVote(1, "a"), StubVote(0, "b"))).decide(b)
        self.assertEqual((d.stage, d.reasons, d.score), (Stage.CONFLUENCE, ("SCORE_1_BELOW_2",), 1))
        d = funnel(setups=(StubSetup(target_ratio=D("1.02")),)).decide(b)
        self.assertEqual(d.reasons, ("REWARD_RISK_BELOW_MINIMUM",))
        d = funnel(setups=(StubSetup(invalidation_ratio=D("1.01")),)).decide(b)
        self.assertEqual(d.reasons, ("INVALIDATION_NOT_BELOW_ENTRY",))
        at = b[-1].close_time
        cal = EventCalendar((EventWindow("FOMC", "fed", at - DAY, at - HOUR, at + HOUR,
                                         ContextEffect.VETO),))
        d = funnel(context=cal).decide(b)
        self.assertEqual((d.stage, d.reasons), (Stage.CONTEXT, ("CONTEXT_VETO_FOMC",)))
        late = EventCalendar((EventWindow("FOMC", "fed", at + HOUR, at - HOUR, at + DAY,
                                          ContextEffect.VETO),))
        self.assertEqual(funnel(context=late).decide(b).verdict, Verdict.ENTER)
        red = EventCalendar((EventWindow("CPI", "bls", at - DAY, at - HOUR, at + HOUR,
                                         ContextEffect.REDUCE),))
        self.assertEqual(funnel(context=red).decide(b).exposure, D("0.5"))
        ok = funnel(regime=regime_label_series(Direction.UP)).decide(b)
        self.assertEqual((ok.stage, ok.verdict, ok.exposure), (Stage.CANDIDATE, Verdict.ENTER, D(1)))
        self.assertEqual(ok.regime, "UP/CALM/TREND")

    def test_decision_ignores_history_beyond_lookback(self):
        real = ConfluenceFunnel("r", (FibPullbackSetup(), BreakoutSetup()),
                                (DowStructureVote(), SmaTrendVote(20), ImpulseVote(),
                                 DmiTrendVote()), 1, D("1"), D("15"), D("0.001"),
                                lookback_bars=120)
        bars = candles(walk(11, 400))
        for t in range(150, 400, 25):
            a = real.decide(bars[:t + 1])
            b = real.decide(bars[t + 1 - 120:t + 1])
            self.assertEqual(a, b)


class FunnelInvariantTests(unittest.TestCase):
    def test_entries_only_when_every_layer_passed(self):
        spec = ConfluenceFunnel("inv", (FibPullbackSetup(), BreakoutSetup()),
                                (DowStructureVote(), SmaTrendVote(20), ImpulseVote(),
                                 DmiTrendVote()), 1, D("1.5"), D("15"), D("0.001"),
                                lookback_bars=80)
        entered = 0
        for seed in range(4):
            bars = candles(walk(seed, 260, drift=0.002))
            for t in range(80, 260):
                d = spec.decide(bars[:t + 1])
                if d.verdict is Verdict.ENTER:
                    entered += 1
                    self.assertIsNotNone(d.setup)
                    self.assertGreaterEqual(d.score, spec.min_score)
                    self.assertGreaterEqual(d.expected_rr, spec.min_reward_risk)
                    self.assertLess(d.setup.invalidation_price, d.setup.reference_price)
                else:
                    self.assertEqual(d.exposure, 0)
                    self.assertTrue(d.reasons)
        self.assertGreater(entered, 0)

    def test_placebo_and_ablation_variants(self):
        placebo = FibPullbackSetup(ratios=FIB_PLACEBO_RATIOS, label="fib_placebo")
        self.assertEqual(placebo.setup_id, "fib_placebo")
        base = funnel(components=(StubVote(1, "a"), StubVote(1, "b"), StubVote(1, "c")),
                      min_score=3)
        abl = ablation_variants(base)
        self.assertEqual([v.variant_id for v in abl], ["t-minus-a", "t-minus-b", "t-minus-c"])
        self.assertTrue(all(v.min_score == 2 and len(v.components) == 2 for v in abl))


def dataset(bars):
    ev = tuple(CandleReceipt(b, b.close_time, b.close_time) for b in bars)
    return ev, HistoricalWindow(PAIR, HOUR, bars[0].open_time, bars[-1].close_time,
                                bars[-1].close_time, len(bars))


class FunnelEvaluationTests(unittest.TestCase):
    def test_evaluation_with_risk_engine_and_auditable_records(self):
        bars = candles(walk(21, 400, drift=0.0015))
        evidence, window = dataset(bars)
        spec = ConfluenceFunnel("eval", (FibPullbackSetup(), BreakoutSetup()),
                                (DowStructureVote(), SmaTrendVote(20), ImpulseVote()),
                                1, D("1"), D("15"), D("0.001"), lookback_bars=60)
        risk = RiskEngine(RiskPolicy(groups=(), daily=DailyLimits(D("0.03"), D("0.05"), 2)),
                          SymbolRules("BTCUSDT", D("0.00001"), D("0.00001"), D("5")))
        result = evaluate_strategy(evidence, window, spec, initial_quote_cash=D("200"),
                                   costs=COSTS, risk=risk)
        records = build_decision_records(spec, bars, result, "BTCUSDT")
        self.assertEqual(len(records), len(result.observations))
        self.assertTrue(all(r.reasons for r in records))
        no_trade = [r for r in records if r.verdict is Verdict.NO_TRADE]
        self.assertTrue(no_trade)
        self.assertTrue({r.stage for r in no_trade} & {Stage.SETUP, Stage.CONFLUENCE})
        entries = [d for d in result.risk_decisions if d.approved_quantity > 0
                   and d.action.value == "ENTRY"]
        self.assertGreater(len(entries), 0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.jsonl"
            head = write_decision_records(path, records)
            self.assertEqual(verify_decision_records(path), head)
            lines = path.read_text(encoding="utf-8").splitlines()
            lines[1] = lines[1].replace("NO_TRADE", "ENTER", 1)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_decision_records(path)

    def test_after_a_risk_stop_the_strategy_sees_flat(self):
        # Holding rule "keep previous" must not re-buy right after a stop.
        @dataclass(frozen=True)
        class EnterOnceThenHold:
            family: str = "t"
            variant_id: str = "hold"
            params: tuple = ()
            warmup_bars: int = 25
            base_quantity: Decimal = D("0.001")

            def target_exposure(self, admitted, previous):
                if previous is not None and previous > 0:
                    return None
                return D(1) if len(admitted) == 25 else D(0)

        closes = ["100"] * 30 + [f"{100 - 3 * i}" for i in range(1, 15)] + ["60"] * 10
        bars = candles(closes)
        evidence, window = dataset(bars)
        risk = RiskEngine(RiskPolicy(groups=()),
                          SymbolRules("BTCUSDT", D("0.00001"), D("0.00001"), D("1")))
        result = evaluate_strategy(evidence, window, EnterOnceThenHold(),
                                   initial_quote_cash=D("200"), costs=COSTS, risk=risk)
        states = [o.state.value for o in result.observations]
        self.assertIn("RISK_STOP", states)
        after = states.index("RISK_STOP")
        buys_after = [o for o in result.observations[after + 1:]
                      if o.proposed_side is not None and o.proposed_side.value == "BUY"]
        self.assertEqual(buys_after, [])


class EventStudyTests(unittest.TestCase):
    def test_conservative_exits_and_determinism(self):
        bars = candles(walk(31, 500, drift=0.002, vol=0.01))

        @dataclass(frozen=True)
        class EveryTenth:
            setup_id: str = "every10"
            warmup_bars: int = 2

            def signal(self, window):
                if int(window[-1].source_event_id[2:]) % 10:
                    return None
                c = window[-1].close
                return SetupSignal(self.setup_id, window[-1].close_time, c,
                                   c * D("0.97"), c * D("1.06"), "x")

        a = study_setup_events(bars, EveryTenth(), costs=COSTS, max_hold_bars=24,
                               lookback_bars=20, draws=50, min_events=5)
        b = study_setup_events(bars, EveryTenth(), costs=COSTS, max_hold_bars=24,
                               lookback_bars=20, draws=50, min_events=5)
        self.assertEqual(a, b)
        self.assertGreater(len(a.events), 5)
        self.assertTrue({e.exit_reason for e in a.events} <= set(ExitReason))
        for e in a.events:
            self.assertGreaterEqual(e.exit_index, e.entry_index)
            if e.exit_reason is ExitReason.STOP:
                self.assertLess(e.r_multiple, 0)
        prev_exit = -1
        for e in a.events:
            self.assertGreater(e.entry_index, prev_exit)  # non-overlapping
            prev_exit = e.exit_index
        self.assertIn(a.verdict, set(EventVerdict))
        few = study_setup_events(bars, EveryTenth(), costs=COSTS, max_hold_bars=24,
                                 lookback_bars=20, draws=20, min_events=1000)
        self.assertEqual(few.verdict, EventVerdict.INCONCLUSIVE)

    def test_stop_assumed_first_when_bar_hits_both(self):
        t = START
        mk = lambda i, o, h, l, c: Candle(PAIR, HOUR, t + HOUR * i, t + HOUR * (i + 1),  # noqa: E731
                                          D(o), D(h), D(l), D(c), D("1"), None, "S",
                                          f"b-{i}", True)
        bars = (mk(0, "100", "101", "99", "100"), mk(1, "100", "101", "99", "100"),
                mk(2, "100", "120", "80", "100"), mk(3, "100", "101", "99", "100"))

        @dataclass(frozen=True)
        class Once:
            setup_id: str = "once"
            warmup_bars: int = 1

            def signal(self, window):
                if window[-1].source_event_id != "b-1":
                    return None
                return SetupSignal("once", window[-1].close_time, D("100"), D("95"),
                                   D("110"), "x")

        res = study_setup_events(bars, Once(), costs=CostAssumptions(D("0"), D("0")),
                                 max_hold_bars=5, lookback_bars=1, draws=10, min_events=1)
        self.assertEqual(res.events[0].exit_reason, ExitReason.STOP)
        self.assertEqual(res.events[0].r_multiple, D(-1))


if __name__ == "__main__":
    unittest.main()
