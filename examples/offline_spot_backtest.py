"""TB-005-B: synthetic-only demonstration of next-open Spot fills.

PowerShell, from the repository root, after setting PYTHONPATH=src:
  python examples/offline_spot_backtest.py
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance.market import Candle, SpotSymbol
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.offline_backtest import (
    CostAssumptions, IntentSide, OfflineIntent, simulate_spot_next_open,
)

D = Decimal
pair = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
base = datetime(2026, 11, 8, 23, 58, tzinfo=timezone.utc)
step = timedelta(minutes=1)
candles = tuple(
    Candle(
        pair=pair, timeframe=step, open_time=base+i*step,
        close_time=base+(i+1)*step, open=D(price),
        high=D(price), low=D(price), close=D(price),
        base_volume=D("0.00042"), quote_volume=None,
        source="SYNTHETIC_OFFLINE_ONLY", source_event_id=f"bar-{i}", closed=True,
    )
    for i, price in enumerate(("100", "110", "120", "130"))
)
evidence = tuple(CandleReceipt(bar, bar.close_time, bar.close_time) for bar in candles)
query = HistoricalWindow(pair, step, base, base+4*step, base+4*step, 4)
signals = (
    OfflineIntent("bar-0", candles[0].close_time, IntentSide.BUY, D(1)),
    OfflineIntent("bar-2", candles[2].close_time, IntentSide.SELL, D(1)),
)
costs = CostAssumptions(D("10"), D("5"))  # hypothetical fees/slippage in bps
report = simulate_spot_next_open(
    evidence, query, signals, initial_quote_cash=D("200"), costs=costs,
)
print("TB-005-B: SIMULACAO OFFLINE, DADOS FICTICIOS, SEM ORDENS OU BINANCE")
print("Status:", report.status.value, "fills hipoteticos:", len(report.fills))
print("Saldo final quote:", report.final_quote_cash)
print("Taxas hipoteticas quote:", report.fees_quote_total)
print("Variacao liquida hipotetica:", report.net_change_vs_initial_quote)
