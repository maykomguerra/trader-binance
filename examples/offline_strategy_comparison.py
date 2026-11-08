"""TB-005-C reproducible, synthetic research; no exchange and no capital.

PowerShell from repository root:
    $env:PYTHONPATH = "src"
    python examples/offline_strategy_comparison.py
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance.market import Candle, SpotSymbol
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.strategy_research import AlignmentResearchPolicy, evaluate_alignment_research

D = Decimal
pair = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
start = datetime(2026, 11, 8, 23, 55, tzinfo=timezone.utc)
minute = timedelta(minutes=1)
closes = ("100", "100", "100", "100", "110", "120", "130", "100", "90", "80", "70")
receipts: list[CandleReceipt] = []
for index, close in enumerate(closes):
    at = start + index * minute
    candle = Candle(
        pair=pair, timeframe=minute, open_time=at, close_time=at + minute,
        open=D(close), high=D(close), low=D(close), close=D(close),
        base_volume=D("0.00042"), quote_volume=None,
        source="TB005C-SYNTHETIC-RESEARCH", source_event_id=f"synthetic-{index}",
        closed=True,
    )
    receipts.append(CandleReceipt(candle, candle.close_time, candle.close_time))
window = HistoricalWindow(
    pair, minute, start, start + len(receipts) * minute,
    start + len(receipts) * minute, len(receipts),
)
result = evaluate_alignment_research(
    tuple(receipts), window,
    AlignmentResearchPolicy(3, 4, D("1")),
    initial_quote_cash=D("200"),
    costs=CostAssumptions(D("10"), D("5")),
)
print("TB-005-C: ESTUDO 100% SINTETICO, SEM BINANCE OU ORDENS")
print("Status:", result.status.value, "| sinais:", len(result.generated_intents))
for name, metrics in (
    ("Estrategia hipotetica", result.strategy_metrics),
    ("Comprar e manter a mesma quantidade", result.buy_and_hold_metrics),
    ("Permanecer em caixa", result.stay_in_cash_metrics),
):
    if metrics is None:
        print(name, "BLOQUEADO")
    else:
        print(name, "saldo marcado:", metrics.gross_final_equity_quote,
              "| variacao:", metrics.net_change_vs_initial_quote,
              "| drawdown max %:", metrics.max_drawdown_pct)
print("CUSTOS HIPOTETICOS; MARCACAO BRUTA SEM TAXA DE LIQUIDACAO FINAL")
print("NAO EVIDENCIA RESULTADOS OU EXPECTATIVA DE RENTABILIDADE")
