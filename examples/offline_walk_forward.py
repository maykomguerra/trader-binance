"""TB-005-E: rolling multi-fold Spot research on fixed synthetic evidence.

From repository root:
    $env:PYTHONPATH = "src"
    python examples/offline_walk_forward.py

No Binance data, orders, live/paper connection or financial recommendation.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from trader_binance.holdout_research import DeclaredStress, HoldoutPlan
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.strategy_research import AlignmentResearchPolicy
from trader_binance.walk_forward import (
    RollingWalkForwardPlan, evaluate_rolling_walk_forward,
)

D = Decimal
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
STEP = timedelta(minutes=1)
ORIGIN = datetime(2026, 11, 8, 23, 54, tzinfo=timezone.utc)
TRAIN = ("100", "100", "100", "102", "106", "110", "108", "101", "95", "96", "102", "110")
OOS1 = ("110", "108", "105", "99", "95", "100", "108", "112", "105", "98", "95", "101")
OOS2 = ("101", "110", "115", "120", "115", "108", "100", "93", "95", "105", "110", "112")
OOS3 = ("112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112", "112")
prices = TRAIN + OOS1 + OOS2 + OOS3

policy_set = (
    AlignmentResearchPolicy(3, 4, D("1")),
    AlignmentResearchPolicy(2, 5, D("1")),
    AlignmentResearchPolicy(3, 6, D("1")),
)
plan = RollingWalkForwardPlan(
    HoldoutPlan(
        12, 12, policy_set, D("200"), CostAssumptions(D("10"), D("5")),
        (
            DeclaredStress("adverse", CostAssumptions(D("20"), D("15"))),
            DeclaredStress("severe", CostAssumptions(D("40"), D("35"))),
        ),
    ), 3,
)
receipts: list[CandleReceipt] = []
for index, price in enumerate(prices):
    start = ORIGIN + index * STEP
    value = D(price)
    bar = Candle(
        PAIR, STEP, start, start + STEP,
        value, value, value, value, D("0.00042"), None,
        "TB005E_SYNTHETIC_OFFLINE", f"synthetic-{index}", True,
    )
    receipts.append(CandleReceipt(bar, bar.close_time, bar.close_time))
end = ORIGIN + len(prices) * STEP
window = HistoricalWindow(PAIR, STEP, ORIGIN, end, end, len(prices))
report = evaluate_rolling_walk_forward(tuple(receipts), window, plan)

print("TB-005-E: MULTIPLAS JANELAS SINTETICAS, SEM BINANCE OU ORDENS")
print("Status:", report.status.value, "| Janelas previstas:", report.expected_folds)
if not report.completed:
    print("BLOQUEADO em janela", report.failed_fold_ordinal, "motivo:", report.reason)
else:
    for fold in report.folds:
        chosen = fold.report.selected_policy
        value = fold.selected_metrics.net_change_vs_initial_quote
        benchmark = fold.buy_and_hold_metrics.net_change_vs_initial_quote
        print("Fold", fold.ordinal, "treino ate", fold.report.selection_locked_at.isoformat(),
              "| EMA", chosen.ema_period, "SMA", chosen.sma_period,
              "| OOS:", value, "| comprar/manter:", benchmark,
              "| caixa:", fold.stay_in_cash_metrics.net_change_vs_initial_quote)
    summary = report.aggregate
    print("Contagem OOS positivos/negativos/zerados:",
          summary.positive, summary.negative, summary.flat)
    print("Trocas entre parametros treinados:", summary.selected_policy_changes)
    print("SOMA DESCRITIVA de diferencas de janelas independentes:",
          summary.sum_independent_net_change_quote)
    print("Media por janela:", summary.mean_independent_net_change_quote,
          "| pior janela:", summary.worst_independent_net_change_quote)
    for item in report.cost_stress:
        print("Custos", item.label, "| soma descritiva:", item.sum_independent_net_change_quote,
              "| janelas negativas:", item.negative_folds)
print("SALDOS REINICIADOS EM CADA JANELA; NAO E CURVA DE EQUITY COMPOSTA.")
print("NAO EVIDENCIA RENTABILIDADE REAL NEM AUTORIZA OPERACAO.")
