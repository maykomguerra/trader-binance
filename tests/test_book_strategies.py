"""TB-006-E: pre-registered book strategies (P2b) and ETHBTC rotation (P3).

Each rule is checked on hand-built synthetic candles against the exact
pre-registered conditions. Mechanics only, never profitability.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import unittest

from trader_binance.library_research import active_variants, registered_variants
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions, SimulationStatus
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_families import (
    CarterBb20Slope, CarterBb50Rsi3, DidiRatioRotation, ElderRay,
    ElderTripleScreenDaily, SinghTrendBouncer,
)
from trader_binance.strategy_library import REGISTRY
from trader_binance.strategy_plugin import EquityFractionSizing, evaluate_strategy

D = Decimal
UTC = timezone.utc
USDT = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
ETHBTC = SpotSymbol("BINANCE", "ETHBTC", "ETH", "BTC")
START = datetime(2019, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
U = D("0.001")


def bars(rows, pair=USDT):
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, tuple):
            row = (row, row, row, row, 1)
        o, h, low, c, v = (D(str(x)) for x in row)
        t = START + DAY * i
        out.append(Candle(pair, DAY, t, t + DAY, o, h, low, c, v, None, "TB006E", f"e-{i}", True))
    return tuple(out)


def touch(close, low, high):
    return (close, high, low, close, 1)


CALM = [100, 101] * 30
UP = [100 + i for i in range(30)]
DOWN = [130 - i for i in range(30)]


class P2bRuleTests(unittest.TestCase):
    def test_carter_bb50_rsi3_reentry_and_exits(self):
        rule = CarterBb50Rsi3(U)
        self.assertEqual(rule.target_exposure(bars(CALM + [90, 99]), None), 1)
        self.assertEqual(rule.target_exposure(bars(CALM + [99, 100]), None), 0)
        self.assertEqual(rule.target_exposure(bars(CALM + [90, 89]), None), 0)
        self.assertEqual(rule.target_exposure(bars(CALM + [90, 99, 101]), D(1)), 0)  # mean
        self.assertEqual(rule.target_exposure(bars(CALM + [90, 99, 99.5]), D(1)), 1)
        self.assertEqual(rule.target_exposure(bars(CALM + [90, 99, 80]), D(1)), 0)   # 3-sigma stop

    def test_singh_bouncer_needs_prior_strength_and_mean_touch(self):
        rule = SinghTrendBouncer(U)
        strong = [100] * 20 + [110, 108, 106]
        self.assertEqual(rule.target_exposure(bars(strong + [touch(103, 101, 104)]), None), 1)
        self.assertEqual(rule.target_exposure(bars(strong + [touch(105, 104, 106)]), None), 0)
        weak = [100, 100.5] * 12 + [touch(100.2, 99, 101)]
        self.assertEqual(rule.target_exposure(bars(weak), None), 0)

    def test_carter_bb20_slope_buys_touch_of_rising_mean_from_above(self):
        rule = CarterBb20Slope(U)
        self.assertEqual(rule.target_exposure(bars(UP + [touch(121, 119, 122)]), None), 1)
        self.assertEqual(rule.target_exposure(bars(UP + [touch(130, 128, 131)]), None), 0)
        self.assertEqual(rule.target_exposure(bars(DOWN + [touch(110, 100, 112)]), None), 0)

    def test_elder_ray_pullback_in_rising_ema(self):
        rule = ElderRay(U)
        pullback = UP + [(130, 131, 115, 128, 1), (128, 130, 120, 129, 1)]
        self.assertEqual(rule.target_exposure(bars(pullback), None), 1)
        shallow = UP + [(130, 131, 129, 130, 1), (130, 132, 130, 131, 1)]
        self.assertEqual(rule.target_exposure(bars(shallow), None), 0)
        self.assertEqual(rule.target_exposure(bars(UP + DOWN), D(1)), 0)
        self.assertEqual(rule.target_exposure(bars(UP), D(1)), 1)

    def test_triple_screen_daily(self):
        rule = ElderTripleScreenDaily(U)
        trend = [100 + i for i in range(80)]
        dip = [(180, 180, 176, 177, 5), (177, 178, 175, 176, 5)]
        self.assertEqual(rule.target_exposure(bars(trend + dip), None), 1)
        self.assertEqual(rule.target_exposure(bars(trend + [180, 181]), None), 0)
        self.assertEqual(rule.target_exposure(bars(trend + [(180, 180, 100, 101, 5)]), None), 0)
        falling = [200 - i for i in range(80)]
        self.assertEqual(rule.target_exposure(bars(falling + dip), None), 0)


class P3RotationTests(unittest.TestCase):
    def test_didi_alignment_on_ratio(self):
        rule = DidiRatioRotation(D("0.01"))
        rising = [round(0.05 + 0.0005 * i, 6) for i in range(25)]
        falling = [round(0.06 - 0.0005 * i, 6) for i in range(25)]
        self.assertEqual(rule.target_exposure(bars(rising, ETHBTC), None), 1)
        self.assertEqual(rule.target_exposure(bars(falling, ETHBTC), None), 0)

    def test_rotation_runs_in_btc_terms_on_ethbtc(self):
        closes = [round(0.05 + 0.0005 * i, 6) for i in range(40)]
        evidence = tuple(CandleReceipt(c, c.close_time, c.close_time) for c in bars(closes, ETHBTC))
        end = START + DAY * len(closes)
        window = HistoricalWindow(ETHBTC, DAY, START, end, end, len(closes))
        result = evaluate_strategy(
            evidence, window, DidiRatioRotation(D("0.01")), initial_quote_cash=D("0.003"),
            costs=CostAssumptions(D("10"), D("5")), sizing=EquityFractionSizing(),
        )
        self.assertIs(result.status, SimulationStatus.COMPLETE)
        self.assertGreater(result.strategy.final_base_quantity, 0)  # holding ETH
        self.assertGreater(result.strategy_metrics.net_change_vs_initial_quote, 0)  # in BTC


class RegistryTests(unittest.TestCase):
    def test_preregistered_counts_and_quote_routing(self):
        keys = {(v.family, v.variant_id) for e in REGISTRY for v in e.registered_variants}
        self.assertEqual(len(keys), 22)
        self.assertEqual(active_variants("USDT"), ())  # D-018: all archived
        self.assertEqual(active_variants("BTC"), ())
        families = tuple(e.family for e in REGISTRY)
        usdt = [v.variant_id for v in registered_variants(families, "USDT")]
        self.assertEqual(len(usdt), 21)
        self.assertIn("elder_triple_screen_d", usdt)
        self.assertNotIn("didi_ethbtc_3_8_20", usdt)
        self.assertEqual([v.variant_id for v in registered_variants(families, "BTC")],
                         ["didi_ethbtc_3_8_20"])
        self.assertEqual(active_variants("EUR"), ())


if __name__ == "__main__":
    unittest.main()
