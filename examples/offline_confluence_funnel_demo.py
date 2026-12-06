"""TB-009 confluence funnel on SYNTHETIC candles; no exchange and no capital.

Shows the funnel deciding bar by bar (most bars end as NO_TRADE, each with a
reason), the independent risk engine with daily limits sizing the entries,
the chained decision records and an event study of one setup against a
random-entry null. The numbers are fabricated and say nothing about any edge.

PowerShell from repository root:
    $env:PYTHONPATH = "src"
    python examples/offline_confluence_funnel_demo.py
"""
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import random
import tempfile

from trader_binance.confluence import (
    BreakoutSetup, ConfluenceFunnel, DmiTrendVote, DowStructureVote, FibPullbackSetup,
    ImpulseVote, SmaTrendVote, build_decision_records, write_decision_records,
)
from trader_binance.event_study import study_setup_events
from trader_binance.market import Candle, SpotSymbol
from trader_binance.offline_backtest import CostAssumptions
from trader_binance.replay import CandleReceipt, HistoricalWindow
from trader_binance.risk_engine import DailyLimits, RiskEngine, RiskPolicy, SymbolRules
from trader_binance.strategy_plugin import evaluate_strategy

D = Decimal
PAIR = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
HOUR = timedelta(hours=1)
START = datetime(2024, 6, 1, tzinfo=timezone.utc)

rng = random.Random(20261206)
price, bars, prev = 30000.0, [], D("30000")
for i in range(500):
    price *= 1 + 0.0012 + rng.gauss(0, 0.012)
    close = D(f"{price:.2f}")
    t = START + HOUR * i
    hi, lo = max(prev, close) * D("1.004"), min(prev, close) * D("0.996")
    bars.append(Candle(PAIR, HOUR, t, t + HOUR, prev, hi, lo, close, D("1"), None,
                       "TB009_SYNTHETIC_DEMO", f"demo-{i}", True))
    prev = close
bars = tuple(bars)
evidence = tuple(CandleReceipt(b, b.close_time, b.close_time) for b in bars)
window = HistoricalWindow(PAIR, HOUR, bars[0].open_time, bars[-1].close_time,
                          bars[-1].close_time, len(bars))

spec = ConfluenceFunnel(
    "demo", (FibPullbackSetup(), BreakoutSetup()),
    (DowStructureVote(), SmaTrendVote(50), ImpulseVote(), DmiTrendVote()),
    min_score=2, min_reward_risk=D("1"), cost_bps_per_side=D("15"),
    base_quantity=D("0.001"), lookback_bars=120,
)
risk = RiskEngine(RiskPolicy(groups=(), daily=DailyLimits(D("0.03"), None, 2)),
                  SymbolRules("BTCUSDT", D("0.00001"), D("0.00001"), D("5")))
costs = CostAssumptions(D("10"), D("5"))
result = evaluate_strategy(evidence, window, spec, initial_quote_cash=D("200"),
                           costs=costs, risk=risk)
records = build_decision_records(spec, bars, result, "BTCUSDT")
stages = Counter((r.stage.value, r.verdict.value) for r in records)
reasons = Counter(x for r in records if r.verdict.value == "NO_TRADE" for x in r.reasons)
entries = sum(1 for d in result.risk_decisions
              if d.action.value == "ENTRY" and d.approved_quantity > 0)
with tempfile.TemporaryDirectory() as tmp:
    head = write_decision_records(Path(tmp) / "decisions.jsonl", records)

print("TB-009 confluence funnel (synthetic, offline, not an edge claim)")
print(f"bars={len(bars)} decisions={len(records)} approved_entries={entries}")
for (stage, verdict), count in sorted(stages.items()):
    print(f"  {stage:<14} {verdict:<9} {count}")
print("  reasons:", dict(sorted(reasons.items())))
print(f"final_equity_quote={result.strategy.final_quote_cash + result.strategy.final_base_quantity * bars[-1].close:.2f}")
print(f"decision_records_head_sha256={head}")

study = study_setup_events(bars, BreakoutSetup(), costs=costs, max_hold_bars=48,
                           lookback_bars=60, draws=200, min_events=100)
print(f"event_study setup={study.setup_id} events={len(study.events)} "
      f"mean_r={study.mean_r if study.mean_r is None else round(study.mean_r, 3)} "
      f"null_mean_r={study.null_mean_r if study.null_mean_r is None else round(study.null_mean_r, 3)} "
      f"percentile={study.percentile} verdict={study.verdict.value}")
assert stages, "funnel produced no decisions"
assert all(r.reasons for r in records), "every decision needs a reason"
