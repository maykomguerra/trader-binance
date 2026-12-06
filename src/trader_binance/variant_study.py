"""TB-006-B: fixed-variant segmented study with D-014 overfitting gates.

Every PRE-REGISTERED variant is evaluated with FIXED parameters over the same
contiguous out-of-sample segments (no per-fold re-selection). Each segment
starts with fresh virtual cash and may read `context_slots` earlier admitted
candles as read-only warmup. Per-bar returns of all segments are concatenated
(scale-free because every segment restarts from the same cash) and feed the
Sharpe, PSR, Deflated Sharpe and PBO/CSCV statistics of `overfitting.py`.

Selection bias is handled by DSR (N = ledger trials) and PBO across the
variants, not by an in-sample/out-of-sample re-optimization loop.
Offline research only: never a profitability claim or trading authority.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum

from .holdout_research import DeclaredStress
from .offline_backtest import CostAssumptions, OfflineSimulationResult, SimulationStatus
from .overfitting import (
    PboResult, SharpeStats, annualized_sharpe, deflated_sharpe,
    probabilistic_sharpe, probability_of_backtest_overfitting, sharpe_stats,
)
from .replay import CandleReceipt, HistoricalWindow, query_historical
from .strategy_plugin import (
    EquityFractionSizing, StrategySpec, check_spec, evaluate_strategy,
)

_MAX_SEGMENTS = 120
_MAX_TOTAL_SLOTS = 300_000  # TB-009-E; was 10,000
_MAX_VARIANTS = 24
_PRECISION = 34
_SECONDS_PER_YEAR = 31_557_600


@dataclass(frozen=True, slots=True)
class SegmentPlan:
    segment_slots: int
    context_slots: int
    segments: int
    initial_quote_cash: Decimal
    costs: CostAssumptions
    stress_cases: tuple[DeclaredStress, ...]
    sizing: EquityFractionSizing | None = None
    pbo_blocks: int = 16

    def __post_init__(self) -> None:
        for name, low in (("segment_slots", 3), ("context_slots", 0), ("segments", 1)):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < low:
                raise ValueError(f"{name} must be integer >= {low}")
        if self.segments > _MAX_SEGMENTS:
            raise ValueError("too many segments for the offline budget")
        if self.segment_slots > 10_000 or self.context_slots > 512:
            raise ValueError("segment is capped at 10,000 slots and context at 512")
        if self.expected_slots > _MAX_TOTAL_SLOTS:
            raise ValueError("study exceeds the 300,000-slot replay budget")
        if not isinstance(self.costs, CostAssumptions):
            raise ValueError("costs must be CostAssumptions")
        if (not isinstance(self.stress_cases, tuple)
            or not all(isinstance(x, DeclaredStress) for x in self.stress_cases)
            or len({x.label for x in self.stress_cases}) != len(self.stress_cases)):
            raise ValueError("stress_cases must be a tuple of uniquely labeled DeclaredStress")
        if self.sizing is not None and not isinstance(self.sizing, EquityFractionSizing):
            raise ValueError("sizing must be EquityFractionSizing or None")

    @property
    def expected_slots(self) -> int:
        return self.context_slots + self.segments * self.segment_slots


@dataclass(frozen=True, slots=True)
class SegmentOutcome:
    start: datetime
    end: datetime
    net_change_quote: Decimal
    buy_hold_full_net_change_quote: Decimal
    max_drawdown_pct: Decimal
    fills: int
    rejected: int
    fees_quote: Decimal
    stress_net_change_quote: tuple[tuple[str, Decimal], ...]


class GateStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_EVALUATED = "NOT_EVALUATED"


@dataclass(frozen=True, slots=True)
class VariantReport:
    spec: StrategySpec
    segments: tuple[SegmentOutcome, ...]
    returns: tuple[float, ...]
    stats: SharpeStats
    annualized_sharpe: float
    probabilistic_sharpe: float
    deflated_sharpe: float
    sum_net_change_quote: Decimal
    sum_stress_net_change_quote: tuple[tuple[str, Decimal], ...]
    positive_segments: int
    worst_segment_drawdown_pct: Decimal
    total_fills: int
    total_fees_quote: Decimal
    gates: tuple[tuple[str, GateStatus], ...]


@dataclass(frozen=True, slots=True)
class StudyReport:
    status: SimulationStatus
    reason: str
    window: HistoricalWindow
    plan: SegmentPlan
    trials_for_deflation: int
    buy_hold_full: SharpeStats | None
    buy_hold_full_annualized_sharpe: float | None
    buy_hold_full_sum_net_change_quote: Decimal | None
    variants: tuple[VariantReport, ...]
    pbo: PboResult | None


def _bar_returns(result: OfflineSimulationResult, start_cash: Decimal) -> list[float]:
    out: list[float] = []
    prev = start_cash
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        for point in result.equity_curve:
            out.append(float(point.gross_equity_quote / prev - 1))
            prev = point.gross_equity_quote
    return out


def _drawdown(result: OfflineSimulationResult, start: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        peak, worst = start, Decimal(0)
        for point in result.equity_curve:
            peak = max(peak, point.gross_equity_quote)
            worst = max(worst, (peak - point.gross_equity_quote) * 100 / peak)
        return +worst


def run_variant_study(
    evidence: tuple[CandleReceipt, ...],
    window: HistoricalWindow,
    variants: tuple[StrategySpec, ...],
    plan: SegmentPlan,
    *,
    prior_variants: frozenset[tuple[str, str]],
) -> StudyReport:
    """Evaluate every variant on identical segments; compute D-014 gates 3-6, 8.

    `prior_variants` = (family, variant_id) keys already in the research
    ledger; N for deflation is the size of their union with this study's
    variants, so archived and rejected trials keep penalizing new ones.
    Any blocked segment blocks the whole study with no partial metrics.
    """
    if not isinstance(plan, SegmentPlan):
        raise ValueError("plan must be SegmentPlan")
    if (not isinstance(variants, tuple) or not 1 <= len(variants) <= _MAX_VARIANTS):
        raise ValueError(f"variants must be a tuple of 1..{_MAX_VARIANTS} specs")
    for spec in variants:
        check_spec(spec)
        if spec.warmup_bars > plan.context_slots + plan.segment_slots - 1:
            raise ValueError(f"{spec.variant_id}: warmup exceeds context + segment")
    if len({(s.family, s.variant_id) for s in variants}) != len(variants):
        raise ValueError("variant ids must be unique")
    if (not isinstance(prior_variants, frozenset)
        or not all(isinstance(k, tuple) and len(k) == 2 for k in prior_variants)):
        raise ValueError("prior_variants must be a frozenset of (family, variant_id)")
    if (not isinstance(window, HistoricalWindow) or window.expected_slots != plan.expected_slots
        or window.as_of != window.end):
        raise ValueError("window must match plan slots exactly and end at its as_of")
    query_historical(evidence, window)  # global duplicate/conflict check (raises)
    trials = len(prior_variants | {(s.family, s.variant_id) for s in variants})
    step = window.timeframe

    def blocked(reason: str) -> StudyReport:
        return StudyReport(SimulationStatus.BLOCKED, reason, window, plan, trials,
                           None, None, None, (), None)

    per_variant: list[tuple[list[SegmentOutcome], list[float]]] = [([], []) for _ in variants]
    bh_returns: list[float] = []
    bh_sum = Decimal(0)
    for k in range(plan.segments):
        start = window.start + step * (plan.context_slots + k * plan.segment_slots)
        end = start + step * plan.segment_slots
        seg = HistoricalWindow(window.pair, step, start, end, end, plan.segment_slots)
        lo = start - step * plan.context_slots
        sliced = tuple(
            x for x in evidence
            if x.candle.pair == window.pair and x.candle.timeframe == step
            and lo <= x.candle.open_time < end
        )
        for index, spec in enumerate(variants):
            def run(costs: CostAssumptions):
                return evaluate_strategy(
                    sliced, seg, spec, initial_quote_cash=plan.initial_quote_cash,
                    costs=costs, context_slots=plan.context_slots, sizing=plan.sizing,
                )
            base = run(plan.costs)
            if base.status is not SimulationStatus.COMPLETE or base.strategy_metrics is None:
                return blocked(f"SEGMENT_{k + 1}_NOT_ADMITTED")
            stress = tuple(
                (case.label, run(case.costs).strategy.net_change_vs_initial_quote)
                for case in plan.stress_cases
            )
            strat = base.strategy
            per_variant[index][0].append(SegmentOutcome(
                start, end, strat.net_change_vs_initial_quote,
                base.buy_and_hold_full.net_change_vs_initial_quote,
                _drawdown(strat, plan.initial_quote_cash), len(strat.fills),
                len(strat.rejected), strat.fees_quote_total, stress,
            ))
            per_variant[index][1].extend(_bar_returns(strat, plan.initial_quote_cash))
            if index == 0:
                bh_returns.extend(_bar_returns(base.buy_and_hold_full, plan.initial_quote_cash))
                bh_sum += base.buy_and_hold_full.net_change_vs_initial_quote

    bars_per_year = _SECONDS_PER_YEAR / step.total_seconds()
    bh_stats = sharpe_stats(bh_returns)
    stats_all = [sharpe_stats(r) for _, r in per_variant]
    trial_sharpes = [s.sharpe for s in stats_all]
    pbo: PboResult | None = None
    if len(variants) >= 2 and len(bh_returns) >= 2 * plan.pbo_blocks:
        matrix = tuple(zip(*(r for _, r in per_variant)))
        pbo = probability_of_backtest_overfitting(matrix, plan.pbo_blocks)

    reports: list[VariantReport] = []
    for spec, (segments, returns), stats in zip(variants, per_variant, stats_all):
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            total = +sum((s.net_change_quote for s in segments), Decimal(0))
            stress_sums = tuple(
                (case.label, +sum((dict(s.stress_net_change_quote)[case.label]
                                   for s in segments), Decimal(0)))
                for case in plan.stress_cases
            )
            fees = +sum((s.fees_quote for s in segments), Decimal(0))
        fills = sum(s.fills for s in segments)
        dsr = deflated_sharpe(stats, trial_sharpes, trials)
        labeled = dict(stress_sums)
        adverse_ok = (labeled["adverse"] > 0 if "adverse" in labeled
                      else all(v > 0 for v in labeled.values()))
        gates = (
            ("3_costs_and_adverse_stress",
             GateStatus.PASS if total > 0 and adverse_ok else GateStatus.FAIL),
            ("4_beats_full_buy_and_hold_sharpe",
             GateStatus.PASS if stats.sharpe > bh_stats.sharpe else GateStatus.FAIL),
            ("5_deflated_sharpe_ge_0.95",
             GateStatus.PASS if dsr >= 0.95 else GateStatus.FAIL),
            ("6_pbo_lt_0.25",
             GateStatus.NOT_EVALUATED if pbo is None
             else GateStatus.PASS if pbo.pbo < 0.25 else GateStatus.FAIL),
            ("8_at_least_30_oos_fills",
             GateStatus.PASS if fills >= 30 else GateStatus.FAIL),
            ("1_2_7_9_10_study_level", GateStatus.NOT_EVALUATED),
        )
        reports.append(VariantReport(
            spec, tuple(segments), tuple(returns), stats,
            annualized_sharpe(stats, bars_per_year), probabilistic_sharpe(stats), dsr,
            total, stress_sums, sum(s.net_change_quote > 0 for s in segments),
            max(s.max_drawdown_pct for s in segments), fills, fees, gates,
        ))
    return StudyReport(
        SimulationStatus.COMPLETE, "ALL_SEGMENTS_ADMITTED", window, plan, trials,
        bh_stats, annualized_sharpe(bh_stats, bars_per_year), +bh_sum,
        tuple(reports), pbo,
    )
