"""TB-005-C: strictly offline causal EMA/SMA research and fair scenario comparison.

Adapt CODEX Trader's EMA/SMA alignment *concept* and fail-closed feature checks
to the independently defined Trader Binance Decimal/UTC/24-7 domain.
Not a live strategy, trading agent, execution adapter or profitable claim.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum

from .indicators import ema_close, sma_close
from .market import _decimal
from .offline_backtest import (
    CostAssumptions, IntentSide, OfflineIntent, OfflineSimulationResult,
    SimulationStatus, simulate_spot_next_open,
)
from .replay import CandleReceipt, HistoricalWindow, ReplayStatus, query_historical

_MAX_EVALUATION_SLOTS = 512
_PRECISION = 34


class ObservationState(str, Enum):
    WARMUP = "WARMUP"
    NOT_ADMITTED = "NOT_ADMITTED"
    EMA_ABOVE_SMA = "EMA_ABOVE_SMA"
    EMA_BELOW_SMA = "EMA_BELOW_SMA"
    EQUAL = "EQUAL"


@dataclass(frozen=True, slots=True)
class AlignmentResearchPolicy:
    ema_period: int
    sma_period: int
    base_quantity: Decimal

    def __post_init__(self) -> None:
        for key in ("ema_period", "sma_period"):
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 2:
                raise ValueError(f"{key} must be integer >= 2")
            if value > _MAX_EVALUATION_SLOTS:
                raise ValueError(f"{key} exceeds offline research budget")
        if self.ema_period == self.sma_period:
            raise ValueError("distinct EMA and SMA periods required for research")
        _decimal(self.base_quantity, "base_quantity", positive=True)

    # --- TB-006-A StrategySpec plugin surface (same semantics as TB-005-C) ---
    @property
    def family(self) -> str:
        return "ema_sma_crossover"

    @property
    def variant_id(self) -> str:
        return f"ema{self.ema_period}_sma{self.sma_period}"

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        return (("ema_period", str(self.ema_period)),
                ("sma_period", str(self.sma_period)))

    @property
    def warmup_bars(self) -> int:
        return max(self.ema_period, self.sma_period)

    def target_exposure(
        self, admitted: tuple, previous: Decimal | None,
    ) -> Decimal | None:
        """1 while EMA > SMA, 0 while EMA < SMA, unchanged on equality.

        Reproduces `evaluate_alignment_research` transitions exactly when the
        generic evaluator turns target changes into unit intents.
        """
        as_of = admitted[-1].close_time
        ema = ema_close(admitted, self.ema_period, as_of=as_of).value
        sma = sma_close(admitted, self.sma_period, as_of=as_of).value
        if ema > sma:
            return Decimal(1)
        if ema < sma:
            return Decimal(0)
        return previous


@dataclass(frozen=True, slots=True)
class CausalObservation:
    source_event_id: str
    at: datetime
    status: ObservationState
    ema: Decimal | None
    sma: Decimal | None
    proposed_side: IntentSide | None


@dataclass(frozen=True, slots=True)
class OfflineMetrics:
    gross_final_equity_quote: Decimal
    net_change_vs_initial_quote: Decimal
    simple_return_pct: Decimal
    max_drawdown_pct: Decimal
    total_hypothetical_fees_quote: Decimal
    hypothetical_fills: int
    rejected_intents: int
    end_base_quantity: Decimal


@dataclass(frozen=True, slots=True)
class ResearchComparison:
    """Each benchmark starts with the SAME cash and SAME assumptions.

    Buy-and-hold purchases the same fixed base_quantity on the next opening;
    this is not necessarily a fully invested or risk-matched benchmark.
    Final open positions are marked GROSS at the final close (not liquidated).
    """

    status: SimulationStatus
    observations: tuple[CausalObservation, ...]
    generated_intents: tuple[OfflineIntent, ...]
    strategy: OfflineSimulationResult
    buy_and_hold: OfflineSimulationResult
    stay_in_cash: OfflineSimulationResult
    strategy_metrics: OfflineMetrics | None
    buy_and_hold_metrics: OfflineMetrics | None
    stay_in_cash_metrics: OfflineMetrics | None


def _metrics(result: OfflineSimulationResult, start: Decimal) -> OfflineMetrics | None:
    if result.status is not SimulationStatus.COMPLETE:
        return None
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        peak = +start
        worst_pct = Decimal(0)
        for point in result.equity_curve:
            if point.gross_equity_quote > peak:
                peak = point.gross_equity_quote
            if peak > 0:
                drawdown = (peak - point.gross_equity_quote) * Decimal(100) / peak
                if drawdown > worst_pct:
                    worst_pct = drawdown
        return OfflineMetrics(
            result.final_gross_equity_quote,
            result.net_change_vs_initial_quote,
            +(result.net_change_vs_initial_quote * Decimal(100) / start),
            +worst_pct,
            result.fees_quote_total,
            len(result.fills),
            len(result.rejected),
            result.final_base_quantity,
        )


def evaluate_alignment_research(
    evidence: tuple[CandleReceipt, ...],
    window: HistoricalWindow,
    policy: AlignmentResearchPolicy,
    *,
    initial_quote_cash: Decimal,
    costs: CostAssumptions,
) -> ResearchComparison:
    """Produce research intents only from fully admitted historical prefixes.

    At each bar close, query the 24/7 replay with as_of equal to THAT close;
    later receipt of older candles cannot retroactively create a trade at an
    earlier time. Last bar has no next opening and cannot generate an intent.
    Generated signals are pure synthetic hypotheses, not trading instructions.
    """
    if not isinstance(policy, AlignmentResearchPolicy):
        raise ValueError("policy must be AlignmentResearchPolicy")
    if not isinstance(costs, CostAssumptions):
        raise ValueError("costs must be CostAssumptions")
    _decimal(initial_quote_cash, "initial_quote_cash", positive=True)
    if not isinstance(window, HistoricalWindow):
        raise ValueError("window must be HistoricalWindow")
    if window.expected_slots > _MAX_EVALUATION_SLOTS:
        raise ValueError("historical research window exceeds evaluation budget")

    complete = query_historical(evidence, window)
    if complete.status is not ReplayStatus.SATISFIED:
        blocked = simulate_spot_next_open(
            evidence, window, (), initial_quote_cash=initial_quote_cash, costs=costs
        )
        return ResearchComparison(
            SimulationStatus.BLOCKED, (), (), blocked, blocked, blocked,
            None, None, None,
        )

    bars = complete.bars
    observations: list[CausalObservation] = []
    generated: list[OfflineIntent] = []
    prior_alignment: ObservationState | None = None
    needed = max(policy.ema_period, policy.sma_period)

    for index, bar in enumerate(bars[:-1]):
        if index + 1 < needed:
            observations.append(CausalObservation(
                bar.source_event_id, bar.close_time, ObservationState.WARMUP,
                None, None, None,
            ))
            continue
        # This query is the *actual information frontier* for this decision.
        prefix = HistoricalWindow(
            window.pair, window.timeframe, window.start,
            bar.close_time, bar.close_time, index + 1,
        )
        admitted = query_historical(evidence, prefix)
        if admitted.status is not ReplayStatus.SATISFIED:
            observations.append(CausalObservation(
                bar.source_event_id, bar.close_time, ObservationState.NOT_ADMITTED,
                None, None, None,
            ))
            prior_alignment = None
            continue
        ema = ema_close(admitted.bars, policy.ema_period, as_of=bar.close_time).value
        sma = sma_close(admitted.bars, policy.sma_period, as_of=bar.close_time).value
        status = (
            ObservationState.EMA_ABOVE_SMA if ema > sma
            else ObservationState.EMA_BELOW_SMA if ema < sma
            else ObservationState.EQUAL
        )
        side: IntentSide | None = None
        if status is ObservationState.EMA_ABOVE_SMA and prior_alignment is not ObservationState.EMA_ABOVE_SMA:
            side = IntentSide.BUY
        elif status is ObservationState.EMA_BELOW_SMA and prior_alignment is ObservationState.EMA_ABOVE_SMA:
            side = IntentSide.SELL
        if status is not ObservationState.EQUAL:
            prior_alignment = status
        if side is not None:
            generated.append(OfflineIntent(
                bar.source_event_id, bar.close_time, side, policy.base_quantity
            ))
        observations.append(CausalObservation(
            bar.source_event_id, bar.close_time, status, ema, sma, side,
        ))

    # All three runs inherit the same admitted history, cost configuration,
    # starting cash and fixed unit base quantity; no retroactive signals.
    benchmark = (
        OfflineIntent(
            bars[0].source_event_id, bars[0].close_time,
            IntentSide.BUY, policy.base_quantity,
        ),
    ) if len(bars) > 1 else ()
    research_run = simulate_spot_next_open(
        evidence, window, tuple(generated),
        initial_quote_cash=initial_quote_cash, costs=costs,
    )
    buy_hold = simulate_spot_next_open(
        evidence, window, benchmark, initial_quote_cash=initial_quote_cash, costs=costs,
    )
    cash = simulate_spot_next_open(
        evidence, window, (), initial_quote_cash=initial_quote_cash, costs=costs,
    )
    if any(x.status is not SimulationStatus.COMPLETE for x in (research_run, buy_hold, cash)):
        raise AssertionError("fully admitted history produced blocked offline comparison")
    return ResearchComparison(
        SimulationStatus.COMPLETE, tuple(observations), tuple(generated),
        research_run, buy_hold, cash,
        _metrics(research_run, initial_quote_cash),
        _metrics(buy_hold, initial_quote_cash),
        _metrics(cash, initial_quote_cash),
    )
