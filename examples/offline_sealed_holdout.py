"""TB-005-D: completely synthetic holdout with predeclared candidates/costs.

From repository root, Python 3.13, PYTHONPATH=src:
    python examples/offline_sealed_holdout.py

Not an optimization service, Binance backtest or trading recommendation.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance.holdout_research import (
    DeclaredStress, HoldoutPlan, evaluate_sealed_holdout,
)
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_research import AlignmentResearchPolicy

D = Decimal
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
ORIGIN = datetime(2026, 11, 8, 23, 54, tzinfo=timezone.utc)
STEP = timedelta(minutes=1)
TRAIN = ("100", "100", "100", "102", "106", "110", "108", "101", "95", "96", "102", "110")
HOLDOUT = ("110", "108", "105", "99", "95", "100", "108", "112", "105", "98", "95", "101")
PRICES = TRAIN + HOLDOUT

# Candidate configurations and adverse costs are declared BEFORE test evaluation.
plan = HoldoutPlan(
    12, 12, (
        AlignmentResearchPolicy(3, 4, D("1")),
        AlignmentResearchPolicy(2, 5, D("1")),
        AlignmentResearchPolicy(3, 6, D("1")),
    ),
    D("200"),
    CostAssumptions(D("10"), D("5")),
    (
        DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),
        DeclaredStress("severe", CostAssumptions(D("40"), D("35"))),
    ),
)

receipts: list[CandleReceipt] = []
for index, price in enumerate(PRICES):
    start = ORIGIN + index * STEP
    close = start + STEP
    p = D(price)
    candle = Candle(
        PAIR, STEP, start, close, p, p, p, p,
        D("0.00042"), None, "TB005D_SYNTHETIC", f"synthetic-{index}", True,
    )
    receipts.append(CandleReceipt(candle, close, close))

end = ORIGIN + len(PRICES) * STEP
window = HistoricalWindow(PAIR, STEP, ORIGIN, end, end, len(PRICES))
report = evaluate_sealed_holdout(tuple(receipts), window, plan)

print("TB-005-D: HOLDOUT SINTETICO OFFLINE, SEM BINANCE, SEM ORDENS")
print("Status:", report.status.value, "| Motivo:", report.reason)
print("Treino:", report.train_window.start.isoformat(), "ate", report.train_window.end.isoformat())
print("Holdout:", report.holdout_window.start.isoformat(), "ate", report.holdout_window.end.isoformat())
if report.completed:
    choice = report.selected_policy
    print("Configuracao escolhida SOMENTE no treino:", f"EMA{choice.ema_period}/SMA{choice.sma_period}")
    for scored in report.training_scores:
        print("Treino", f"EMA{scored.policy.ema_period}/SMA{scored.policy.sma_period}",
              "variacao:", scored.metrics.net_change_vs_initial_quote)
    print("Teste reservado, sensibilidade de parametros (sem resselecionar):")
    for scored in report.holdout_parameter_sensitivity:
        print("Teste", f"EMA{scored.policy.ema_period}/SMA{scored.policy.sma_period}",
              "variacao:", scored.metrics.net_change_vs_initial_quote,
              "fills hipoteticos:", scored.metrics.hypothetical_fills)
    for scored in report.selected_policy_cost_stress:
        print("Custo", scored.label, "variacao:", scored.strategy.net_change_vs_initial_quote,
              "taxas:", scored.strategy.total_hypothetical_fees_quote,
              "benchmark buy-hold:", scored.buy_and_hold.net_change_vs_initial_quote,
              "caixa:", scored.stay_in_cash.net_change_vs_initial_quote)
print("APENAS DEMONSTRACAO DE TESTES. NENHUMA EVIDENCIA DE RETORNO REAL.")
