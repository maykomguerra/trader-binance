"""Executable deterministic *synthetic* example. No network, account or orders.

PowerShell from repository root:
    $env:PYTHONPATH = "src"
    python examples/offline_indicators.py
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance import Candle, SpotSymbol, assess_candle, sma_close, ema_close

pair = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
base = datetime(2026, 11, 8, 10, 0, tzinfo=timezone.utc)
cadence = timedelta(minutes=1)
bars = tuple(
    Candle(
        pair=pair,
        timeframe=cadence,
        open_time=base + i * cadence,
        close_time=base + (i + 1) * cadence,
        open=Decimal(price),
        high=Decimal(price),
        low=Decimal(price),
        close=Decimal(price),
        base_volume=Decimal("0.00042"),
        quote_volume=None,
        source="SYNTHETIC_OFFLINE_FIXTURE",
        source_event_id=f"fixture-{i}",
        closed=True,
    )
    for i, price in enumerate(("100.01", "100.02", "100.03", "100.04", "100.05"))
)
as_of = bars[-1].close_time
print("MERCADO: DADOS SINTÉTICOS — SEM CONEXÃO BINANCE — SEM ORDENS")
print("Quality:", assess_candle(bars[-1], as_of=as_of, max_age=cadence).reason.value)
print("SMA 3:", sma_close(bars, 3, as_of=as_of).value)
print("EMA 3:", ema_close(bars, 3, as_of=as_of).value)
