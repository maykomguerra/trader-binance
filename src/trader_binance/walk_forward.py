"""TB-005-E: bounded rolling walk-forward research on synthetic Spot candles.

Reuse TB-005-D sealed chronological holdout, TB-005-C metrics and TB-005-B
simulated fills. No copied pandas/numpy walk-forward engine or trading orders.

Each independent fold: trailing TRAIN -> immediately following OOS TEST.
Selection uses the fold's own past, not its test; OOS partitions never overlap.
Equity resets on each fold (NOT a stitched/compounded trading portfolio).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext

from .holdout_research import HoldoutPlan, HoldoutReport, evaluate_sealed_holdout
from .offline_backtest import SimulationStatus
from .replay import CandleReceipt, HistoricalWindow, query_historical
from .strategy_plugin import StrategySpec, evaluate_strategy
from .strategy_research import OfflineMetrics

# TB-005-L: long collected histories need many small folds. Each fold window is
# still capped at 512 slots by HoldoutPlan; the TOTAL is capped by the TB-005-A
# replay budget (10,000 slots), and every fold only sees its own window slice.
_MAX_FOLDS = 400
_MAX_TOTAL_SLOTS = 10_000
_PRECISION = 34


@dataclass(frozen=True, slots=True)
class RollingWalkForwardPlan:
    """Predeclared rolling TRAIN / disjoint HOLDOUT folds.

    The TOTAL interval consists of one full training window followed by
    `fold_count` nonoverlapping holdouts. Each next training window is the
    previous holdout, if their lengths are equal; otherwise it is the trailing
    fixed-width interval immediately before the next holdout. No extrapolation
    or tail truncation is allowed.
    """

    holdout: HoldoutPlan
    fold_count: int

    def __post_init__(self) -> None:
        if not isinstance(self.holdout, HoldoutPlan):
            raise ValueError("holdout must be HoldoutPlan")
        if (isinstance(self.fold_count, bool) or not isinstance(self.fold_count, int)
            or not 2 <= self.fold_count <= _MAX_FOLDS):
            raise ValueError(f"fold_count must be integer between 2 and {_MAX_FOLDS}")
        if self.expected_slots > _MAX_TOTAL_SLOTS:
            raise ValueError("walk-forward exceeds offline slot budget")

    @property
    def expected_slots(self) -> int:
        return self.holdout.train_slots + self.fold_count * self.holdout.holdout_slots


@dataclass(frozen=True, slots=True)
class FoldAssessment:
    ordinal: int
    report: HoldoutReport
    selected_metrics: OfflineMetrics
    buy_and_hold_metrics: OfflineMetrics
    stay_in_cash_metrics: OfflineMetrics


@dataclass(frozen=True, slots=True)
class AggregateAssessment:
    """Descriptive sum/mean of independent OOS PnLs, NOT compounded returns."""

    folds: int
    positive: int
    negative: int
    flat: int
    selected_policy_changes: int
    sum_independent_net_change_quote: Decimal
    mean_independent_net_change_quote: Decimal
    worst_independent_net_change_quote: Decimal
    sum_independent_buy_hold_net_change_quote: Decimal
    selected_beats_buy_hold_folds: int
    selected_beats_cash_folds: int
    selected_policies: tuple[StrategySpec, ...]


@dataclass(frozen=True, slots=True)
class CostStressAssessment:
    label: str
    sum_independent_net_change_quote: Decimal
    negative_folds: int
    worst_independent_net_change_quote: Decimal


@dataclass(frozen=True, slots=True)
class RollingWalkForwardResult:
    status: SimulationStatus
    reason: str
    expected_folds: int
    failed_fold_ordinal: int | None
    folds: tuple[FoldAssessment, ...]
    aggregate: AggregateAssessment | None
    cost_stress: tuple[CostStressAssessment, ...]

    @property
    def completed(self) -> bool:
        return self.status is SimulationStatus.COMPLETE


def _aggregate(folds: tuple[FoldAssessment, ...]) -> AggregateAssessment:
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        values = tuple(x.selected_metrics.net_change_vs_initial_quote for x in folds)
        buy_hold = tuple(x.buy_and_hold_metrics.net_change_vs_initial_quote for x in folds)
        policies = tuple(x.report.selected_policy for x in folds)
        if any(x is None for x in policies):
            raise AssertionError("complete folds require a selected policy")
        total = sum(values, Decimal(0))
        return AggregateAssessment(
            folds=len(folds),
            positive=sum(x > 0 for x in values),
            negative=sum(x < 0 for x in values),
            flat=sum(x == 0 for x in values),
            selected_policy_changes=sum(a != b for a, b in zip(policies, policies[1:])),
            sum_independent_net_change_quote=+total,
            mean_independent_net_change_quote=+(total / Decimal(len(folds))),
            worst_independent_net_change_quote=min(values),
            sum_independent_buy_hold_net_change_quote=+sum(buy_hold, Decimal(0)),
            selected_beats_buy_hold_folds=sum(a > b for a, b in zip(values, buy_hold)),
            selected_beats_cash_folds=sum(x > 0 for x in values),
            selected_policies=policies,
        )


def _aggregate_cost_stress(
    folds: tuple[FoldAssessment, ...], plan: RollingWalkForwardPlan,
) -> tuple[CostStressAssessment, ...]:
    summaries: list[CostStressAssessment] = []
    for declared in plan.holdout.stress_cases:
        scores = tuple(
            next(
                case.strategy.net_change_vs_initial_quote
                for case in fold.report.selected_policy_cost_stress
                if case.label == declared.label
            )
            for fold in folds
        )
        with localcontext() as ctx:
            ctx.prec = _PRECISION
            total = +sum(scores, Decimal(0))
        summaries.append(CostStressAssessment(
            declared.label, total,
            sum(score < 0 for score in scores),
            min(scores),
        ))
    return tuple(summaries)


def evaluate_rolling_walk_forward(
    evidence: tuple[CandleReceipt, ...],
    full_window: HistoricalWindow,
    plan: RollingWalkForwardPlan,
) -> RollingWalkForwardResult:
    """Run independent causal sealed folds in chronological order.

    Any missing, delayed or conflicting event in ANY fold blocks the WHOLE
    report and conceals all outcomes, even previously computed outcomes.
    No partial successes or silent skipped windows.
    """
    if not isinstance(full_window, HistoricalWindow):
        raise ValueError("full_window must be HistoricalWindow")
    if not isinstance(plan, RollingWalkForwardPlan):
        raise ValueError("plan must be RollingWalkForwardPlan")
    if (not isinstance(evidence, tuple)
        or not all(isinstance(x, CandleReceipt) for x in evidence)):
        raise ValueError("evidence must be tuple of CandleReceipt")
    if (full_window.expected_slots != plan.expected_slots
        or full_window.as_of != full_window.end):
        raise ValueError("full_window must match exact declared slots and as_of")

    train_slots = plan.holdout.train_slots
    test_slots = plan.holdout.holdout_slots
    step = full_window.timeframe
    # One global pass keeps the fail-closed duplicate/conflict identity check
    # over ALL evidence (raises ValueError), before per-fold slicing below.
    query_historical(evidence, full_window)
    assessments: list[FoldAssessment] = []
    last_test_end = None

    for ordinal in range(1, plan.fold_count + 1):
        start = full_window.start + step * ((ordinal - 1) * test_slots)
        end = start + step * (train_slots + test_slots)
        window = HistoricalWindow(
            full_window.pair, step, start, end, end, train_slots + test_slots,
        )
        # Only receipts inside this fold's [start,end) can affect its replay;
        # slicing keeps long histories tractable without changing semantics.
        fold_evidence = tuple(
            x for x in evidence
            if x.candle.pair == window.pair and x.candle.timeframe == step
            and start <= x.candle.open_time < end
        )
        report = evaluate_sealed_holdout(fold_evidence, window, plan.holdout)
        if report.status is not SimulationStatus.COMPLETE:
            return RollingWalkForwardResult(
                SimulationStatus.BLOCKED, report.reason, plan.fold_count,
                ordinal, (), None, (),
            )
        if last_test_end is not None and report.holdout_window.start != last_test_end:
            raise AssertionError("out-of-sample intervals must be contiguous and disjoint")
        last_test_end = report.holdout_window.end

        selected = report.selected_policy
        if selected is None:
            raise AssertionError("no trained policy in completed fold")
        comparison = evaluate_strategy(
            fold_evidence, report.holdout_window, selected,
            initial_quote_cash=plan.holdout.initial_quote_cash,
            costs=plan.holdout.baseline_costs,
            context_slots=train_slots if plan.holdout.warm_start else 0,
        )
        if (comparison.status is not SimulationStatus.COMPLETE
            or comparison.strategy_metrics is None
            or comparison.buy_and_hold_metrics is None
            or comparison.stay_in_cash_metrics is None):
            raise AssertionError("admitted fold must have metrics")
        if comparison.strategy_metrics != next(
            x.metrics for x in report.holdout_parameter_sensitivity
            if x.policy == selected
        ):
            raise AssertionError("holdout selected score and baseline comparison disagree")
        assessments.append(FoldAssessment(
            ordinal, report, comparison.strategy_metrics,
            comparison.buy_and_hold_metrics, comparison.stay_in_cash_metrics,
        ))

    results = tuple(assessments)
    return RollingWalkForwardResult(
        SimulationStatus.COMPLETE, "ALL_FOLDS_ADMITTED_NO_OOS_OVERLAP",
        plan.fold_count, None, results, _aggregate(results),
        _aggregate_cost_stress(results, plan),
    )
