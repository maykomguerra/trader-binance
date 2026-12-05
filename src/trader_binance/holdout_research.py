"""TB-005-D: sealed chronological holdout and predeclared cost/parameter sensitivity.

Reuses TB-005-C research comparisons without another trading/indicator engine.
Reference: CODEX Trader I08B temporal holdout tests, adapted from NYSE/RTH
to Spot UTC/24-7/Decimal, with completely independent source contracts.

This is synthetic offline research, not walk-forward optimization, risk control
or evidence of profitable trading. Never open exchange connections.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from .market import _decimal
from .offline_backtest import CostAssumptions, SimulationStatus
from .replay import (
    CandleReceipt, HistoricalWindow, ReplayStatus, query_historical,
)
from .strategy_plugin import StrategySpec, check_spec, evaluate_strategy
from .strategy_research import OfflineMetrics

_MAX_CANDIDATES = 12
_MAX_STRESSES = 5
_MAX_TOTAL_SLOTS = 512


@dataclass(frozen=True, slots=True)
class DeclaredStress:
    """An adverse cost case declared before validation, not retrofitted."""

    label: str
    costs: CostAssumptions

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label or self.label.strip() != self.label:
            raise ValueError("stress label must be nonblank and trimmed")
        if not isinstance(self.costs, CostAssumptions):
            raise ValueError("stress costs must be CostAssumptions")


@dataclass(frozen=True, slots=True)
class HoldoutPlan:
    """One chronological non-overlapping split, no re-selection on test results.

    The holdout is evaluated as an independent reset/cold-start run. It does
    NOT carry training position or seed EMA with training candles. Those
    omissions are intentional and must be disclosed in any comparison.
    """

    train_slots: int
    holdout_slots: int
    candidates: tuple[StrategySpec, ...]
    initial_quote_cash: Decimal
    baseline_costs: CostAssumptions
    stress_cases: tuple[DeclaredStress, ...]
    # TB-006-A: when True the holdout may READ the training candles as
    # indicator warmup (no trades, no PnL there). Default keeps TB-005-D
    # cold-start semantics bit-for-bit.
    warm_start: bool = False

    def __post_init__(self) -> None:
        for name in ("train_slots", "holdout_slots"):
            size = getattr(self, name)
            if isinstance(size, bool) or not isinstance(size, int) or size < 3:
                raise ValueError(f"{name} must be integer >= 3")
        if self.train_slots + self.holdout_slots > _MAX_TOTAL_SLOTS:
            raise ValueError("holdout plan exceeds offline slot budget")
        if (not isinstance(self.candidates, tuple)
            or not 1 <= len(self.candidates) <= _MAX_CANDIDATES
            or not all(isinstance(x, StrategySpec) for x in self.candidates)):
            raise ValueError("candidates must be a bounded tuple of research policies")
        for candidate in self.candidates:
            check_spec(candidate)
        if len(set(self.candidates)) != len(self.candidates):
            raise ValueError("candidate policies must be distinct")
        if not isinstance(self.warm_start, bool):
            raise ValueError("warm_start must be bool")
        max_period = max(x.warmup_bars for x in self.candidates)
        if self.train_slots <= max_period:
            raise ValueError("both partitions need warmup plus at least one decision bar")
        if not self.warm_start and self.holdout_slots <= max_period:
            raise ValueError("both partitions need warmup plus at least one decision bar")
        _decimal(self.initial_quote_cash, "initial_quote_cash", positive=True)
        if not isinstance(self.baseline_costs, CostAssumptions):
            raise ValueError("baseline_costs must be CostAssumptions")
        if (not isinstance(self.stress_cases, tuple)
            or not 1 <= len(self.stress_cases) <= _MAX_STRESSES
            or not all(isinstance(x, DeclaredStress) for x in self.stress_cases)):
            raise ValueError("stress_cases must be a bounded nonempty tuple")
        if len({x.label for x in self.stress_cases}) != len(self.stress_cases):
            raise ValueError("stress case labels must be unique")
        for case in self.stress_cases:
            if (case.costs.taker_fee_bps < self.baseline_costs.taker_fee_bps
                or case.costs.slippage_bps < self.baseline_costs.slippage_bps
                or case.costs.min_notional_quote != self.baseline_costs.min_notional_quote):
                raise ValueError("stress cannot reduce costs or change notional policy")
            if (case.costs.taker_fee_bps == self.baseline_costs.taker_fee_bps
                and case.costs.slippage_bps == self.baseline_costs.slippage_bps):
                raise ValueError("stress must increase fee or slippage")


@dataclass(frozen=True, slots=True)
class CandidateScore:
    """Performance measured independently within one partition.

    Changes are gross marked equity versus each partition's fresh quote cash;
    open positions are NOT liquidated at the boundary.
    """

    policy: StrategySpec
    metrics: OfflineMetrics


@dataclass(frozen=True, slots=True)
class StressScore:
    label: str
    costs: CostAssumptions
    strategy: OfflineMetrics
    buy_and_hold: OfflineMetrics
    stay_in_cash: OfflineMetrics


@dataclass(frozen=True, slots=True)
class HoldoutReport:
    status: SimulationStatus
    reason: str
    train_window: HistoricalWindow
    holdout_window: HistoricalWindow
    selection_locked_at: datetime
    train_coverage: ReplayStatus
    holdout_coverage: ReplayStatus
    selected_policy: StrategySpec | None
    training_scores: tuple[CandidateScore, ...]
    holdout_parameter_sensitivity: tuple[CandidateScore, ...]
    selected_policy_cost_stress: tuple[StressScore, ...]

    @property
    def completed(self) -> bool:
        return self.status is SimulationStatus.COMPLETE


def _score(
    evidence: tuple[CandleReceipt, ...],
    window: HistoricalWindow,
    policy: StrategySpec,
    costs: CostAssumptions,
    initial_cash: Decimal,
    context_slots: int = 0,
) -> tuple[CandidateScore, OfflineMetrics, OfflineMetrics]:
    result = evaluate_strategy(
        evidence, window, policy, initial_quote_cash=initial_cash, costs=costs,
        context_slots=context_slots,
    )
    if (result.status is not SimulationStatus.COMPLETE
        or result.strategy_metrics is None
        or result.buy_and_hold_metrics is None
        or result.stay_in_cash_metrics is None):
        raise AssertionError("admitted offline partitions must produce complete metrics")
    return (
        CandidateScore(policy, result.strategy_metrics),
        result.buy_and_hold_metrics,
        result.stay_in_cash_metrics,
    )


def evaluate_sealed_holdout(
    evidence: tuple[CandleReceipt, ...],
    full_window: HistoricalWindow,
    plan: HoldoutPlan,
) -> HoldoutReport:
    """Select on TRAIN ONLY, lock configuration, then assess TEST as unseen.

    The test window is disjoint and starts with fresh quote cash and fresh
    EMA/SMA warmup. Candidate scores on test are descriptive sensitivity ONLY;
    they are never used to replace the selected policy.
    """
    if not isinstance(full_window, HistoricalWindow):
        raise ValueError("full_window must be HistoricalWindow")
    if not isinstance(plan, HoldoutPlan):
        raise ValueError("plan must be HoldoutPlan")
    if (full_window.expected_slots != plan.train_slots + plan.holdout_slots
        or full_window.as_of != full_window.end):
        raise ValueError("full_window must match plan exactly and end at its as_of")
    if not isinstance(evidence, tuple) or not all(isinstance(x, CandleReceipt) for x in evidence):
        raise ValueError("evidence must be tuple of CandleReceipt")

    boundary = full_window.start + full_window.timeframe * plan.train_slots
    training = HistoricalWindow(
        full_window.pair, full_window.timeframe, full_window.start,
        boundary, boundary, plan.train_slots
    )
    holdout = HistoricalWindow(
        full_window.pair, full_window.timeframe, boundary, full_window.end,
        full_window.end, plan.holdout_slots
    )
    train_gate = query_historical(evidence, training)
    test_gate = query_historical(evidence, holdout)

    if train_gate.status is not ReplayStatus.SATISFIED or test_gate.status is not ReplayStatus.SATISFIED:
        reason = (
            "TRAIN_NOT_ADMITTED" if train_gate.status is not ReplayStatus.SATISFIED
            else "HOLDOUT_NOT_ADMITTED"
        )
        return HoldoutReport(
            SimulationStatus.BLOCKED, reason, training, holdout, boundary,
            train_gate.status, test_gate.status, None, (), (), (),
        )

    # Selection entirely independent of holdout candles: chronological lock.
    training_scores = tuple(
        _score(evidence, training, candidate, plan.baseline_costs, plan.initial_quote_cash)[0]
        for candidate in plan.candidates
    )
    selected = max(training_scores, key=lambda item: item.metrics.net_change_vs_initial_quote).policy

    context = plan.train_slots if plan.warm_start else 0
    holdout_scores = tuple(
        _score(evidence, holdout, candidate, plan.baseline_costs,
               plan.initial_quote_cash, context)[0]
        for candidate in plan.candidates
    )
    adverse = tuple(
        (score, metrics_bh, metrics_cash, case)
        for case in plan.stress_cases
        for score, metrics_bh, metrics_cash in (
            _score(evidence, holdout, selected, case.costs,
                   plan.initial_quote_cash, context),
        )
    )
    return HoldoutReport(
        SimulationStatus.COMPLETE, "TRAIN_SELECTED_TEST_SEALED",
        training, holdout, boundary,
        train_gate.status, test_gate.status, selected,
        training_scores, holdout_scores,
        tuple(
            StressScore(case.label, case.costs, scored.metrics, bnh, cash)
            for scored, bnh, cash, case in adverse
        ),
    )
