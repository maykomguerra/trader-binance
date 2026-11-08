"""TB-005: reproduce 24/7 causal historical lookup offline; no trading."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance.market import SpotSymbol, Candle
from trader_binance.replay import CandleReceipt, HistoricalWindow, query_historical
from trader_binance.indicators import sma_close

utc = timezone.utc
pair = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
start = datetime(2026, 11, 8, 23, 58, tzinfo=utc)
step = timedelta(minutes=1)
receipts = []
for i, value in enumerate(("100.01", "100.02", "100.03")):
    bar = Candle(
        pair=pair, timeframe=step, open_time=start + i * step, close_time=start + (i + 1) * step,
        open=Decimal(value), high=Decimal(value), low=Decimal(value), close=Decimal(value),
        base_volume=Decimal("0.00042"), quote_volume=None,
        source="SYNTHETIC_REPLAY", source_event_id=f"event-{i}", closed=True,
    )
    receipts.append(CandleReceipt(bar, bar.close_time, bar.close_time))
query = HistoricalWindow(pair, step, start, start + 3 * step, start + 3 * step, 3)
result = query_historical(tuple(receipts), query)
print("REPLAY 24/7 SINTÉTICO; SEM BINANCE, SEM ORDENS")
print("Coverage:", result.status.value, "slots:", len(result.slots))
print("SMA3:", sma_close(result.bars, 3, as_of=query.as_of).value if result.complete else "BLOCKED")
