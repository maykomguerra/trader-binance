"""TB-006-A: generic causal strategy contract and evaluator (offline only).

A strategy is a pure decision function. At each bar close it receives ONLY the
candles admitted by the 24/7 replay at that close (TB-005-A) and returns a
target exposure in [0, 1] (Spot long/flat) or None ("no opinion yet / keep").
The evaluator — not the strategy — turns target changes into synthetic
intents, which the unchanged TB-005-B simulator fills at the NEXT open with
declared fee and slippage. Strategies never see later candles, never size
from fills, never send orders and cannot touch risk controls.

Sizing: FIXED UNITS by default (exposure 1 == `base_quantity` of base asset).
TB-006-B adds `EquityFractionSizing`: exposure 1 == the whole marked equity
at the decision close, floored to the lot step and kept affordable with a
declared price buffer. Quantities use only information known at the close.

TB-007-A adds an optional independent `RiskEngine`: when given, every BUY is
sized/refused by it, open positions carry a volatility stop checked at each
close, and every risk decision is returned for the audit trail. The strategy
never receives the engine and cannot change or skip it.

Not a live strategy, trading agent, execution adapter or profitable claim.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import ROUND_FLOOR, Decimal, localcontext
from enum import Enum
from typing import Protocol, runtime_checkable

from .indicators import atr_wilder
from .market import Candle, _decimal
from .offline_backtest import (
    CostAssumptions, IntentSide, OfflineIntent, OfflineSimulationResult,
    SimulationStatus, simulate_spot_next_open,
)
from .risk_engine import (
    AccountSnapshot, EntryRequest, OpenPosition, RiskDecision, RiskEngine, stop_hit,
)
from .replay import CandleReceipt, HistoricalWindow, ReplayStatus, query_historical
from .strategy_research import OfflineMetrics, _metrics

_MAX_EVALUATION_SLOTS = 10_000  # TB-009-E: 90 days of 15m (8,640); was 512
_MAX_CONTEXT_SLOTS = 512
_PRECISION = 34
_BPS = Decimal(10_000)
_ONE = Decimal(1)
_ZERO = Decimal(0)


@runtime_checkable
class StrategySpec(Protocol):
    """Contract every research strategy plugin must satisfy.

    Implementations must be immutable and hashable (frozen dataclasses), so a
    candidate can be registered, compared and logged without ambiguity.
    """

    @property
    def family(self) -> str: ...

    @property
    def variant_id(self) -> str: ...

    @property
    def params(self) -> tuple[tuple[str, str], ...]: ...

    @property
    def warmup_bars(self) -> int: ...

    @property
    def base_quantity(self) -> Decimal: ...

    def target_exposure(
        self, admitted: tuple[Candle, ...], previous: Decimal | None,
    ) -> Decimal | None: ...


def check_spec(spec: object) -> StrategySpec:
    """Fail closed on malformed plugins before any evaluation."""
    if not isinstance(spec, StrategySpec):
        raise ValueError("strategy must implement StrategySpec")
    for name in ("family", "variant_id"):
        value = getattr(spec, name)
        if not isinstance(value, str) or not value or value.strip() != value:
            raise ValueError(f"strategy {name} must be a nonblank trimmed string")
    warmup = spec.warmup_bars
    if isinstance(warmup, bool) or not isinstance(warmup, int) or warmup < 1:
        raise ValueError("warmup_bars must be integer >= 1")
    if warmup > _MAX_EVALUATION_SLOTS + _MAX_CONTEXT_SLOTS:
        raise ValueError("warmup_bars exceeds offline research budget")
    _decimal(spec.base_quantity, "base_quantity", positive=True)
    params = spec.params
    if (not isinstance(params, tuple)
        or not all(isinstance(p, tuple) and len(p) == 2
                   and all(isinstance(x, str) for x in p) for p in params)):
        raise ValueError("params must be a tuple of (name, value) string pairs")
    hash(spec)
    return spec


@dataclass(frozen=True, slots=True)
class EquityFractionSizing:
    """Exposure as a fraction of marked equity (cash + base x close).

    `price_buffer_bps` reserves room for an adverse gap between the decision
    close and the next open (+ declared slippage and fee) so buys stay
    affordable; a gap larger than the buffer is REJECTED by the simulator, not
    silently resized. `rebalance_band` skips rebalances smaller than that
    fraction of equity, except moves to or from flat (exposure 0).
    """

    quantity_step: Decimal = Decimal("0.00001")
    price_buffer_bps: Decimal = Decimal("200")
    rebalance_band: Decimal = Decimal("0.05")

    def __post_init__(self) -> None:
        _decimal(self.quantity_step, "quantity_step", positive=True)
        _decimal(self.price_buffer_bps, "price_buffer_bps", positive=False)
        _decimal(self.rebalance_band, "rebalance_band", positive=False)
        if self.rebalance_band >= _ONE:
            raise ValueError("rebalance_band must be < 1")


class DecisionState(str, Enum):
    WARMUP = "WARMUP"
    NOT_ADMITTED = "NOT_ADMITTED"
    DECIDED = "DECIDED"
    RISK_STOP = "RISK_STOP"


@dataclass(frozen=True, slots=True)
class StrategyObservation:
    source_event_id: str
    at: datetime
    state: DecisionState
    target_exposure: Decimal | None
    proposed_side: IntentSide | None


@dataclass(frozen=True, slots=True)
class StrategyComparison:
    """Strategy vs benchmarks, all with SAME cash, window and cost assumptions.

    buy_and_hold: same fixed `base_quantity` bought at the first next open
    (TB-005-C benchmark, kept for continuity).
    buy_and_hold_full: largest quantity (floored to `quantity_step`) that the
    starting cash pays for at the first next open including fee and slippage.
    Sized with that open's price: hindsight is acceptable ONLY because it is a
    passive reference, never a strategy decision.
    """

    status: SimulationStatus
    spec: StrategySpec
    context_slots: int
    observations: tuple[StrategyObservation, ...]
    generated_intents: tuple[OfflineIntent, ...]
    strategy: OfflineSimulationResult
    buy_and_hold: OfflineSimulationResult
    buy_and_hold_full: OfflineSimulationResult
    stay_in_cash: OfflineSimulationResult
    strategy_metrics: OfflineMetrics | None
    buy_and_hold_metrics: OfflineMetrics | None
    buy_and_hold_full_metrics: OfflineMetrics | None
    stay_in_cash_metrics: OfflineMetrics | None
    risk_decisions: tuple[RiskDecision, ...] = ()


def _check_target(value: object, previous: Decimal | None) -> Decimal | None:
    if value is None:
        return previous
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError("target_exposure must be a finite Decimal or None")
    if value < _ZERO or value > _ONE:
        raise ValueError("Spot research exposure must be within [0, 1]")
    return value


def _full_quantity(
    cash: Decimal, next_open: Decimal, costs: CostAssumptions, step: Decimal,
) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        unit_cost = next_open * (_ONE + costs.slippage_bps / _BPS)
        unit_cost *= _ONE + costs.taker_fee_bps / _BPS
        raw = cash / unit_cost
        return +((raw / step).to_integral_value(rounding=ROUND_FLOOR) * step)


def _apply_fill(
    intent: OfflineIntent, fill_bar: Candle, cash: Decimal, held: Decimal,
    costs: CostAssumptions,
) -> tuple[Decimal, Decimal]:
    """Same arithmetic and rejection rules as `simulate_spot_next_open`."""
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        slip = costs.slippage_bps / _BPS
        price = fill_bar.open * (
            _ONE + slip if intent.side is IntentSide.BUY else _ONE - slip
        )
        gross = +(intent.base_quantity * price)
        fee = +(gross * costs.taker_fee_bps / _BPS)
        if gross < costs.min_notional_quote:
            return cash, held
        if intent.side is IntentSide.BUY:
            if cash < gross + fee:
                return cash, held
            return cash - (gross + fee), held + intent.base_quantity
        if held < intent.base_quantity:
            return cash, held
        return cash + (gross - fee), held - intent.base_quantity


def _equity_intent(
    bar: Candle, target: Decimal, cash: Decimal, held: Decimal,
    costs: CostAssumptions, sizing: EquityFractionSizing,
) -> OfflineIntent | None:
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        step = sizing.quantity_step
        equity = cash + held * bar.close
        if target == _ZERO:
            quantity, side = held, IntentSide.SELL
        else:
            unit = bar.close * (_ONE + (costs.slippage_bps + sizing.price_buffer_bps) / _BPS)
            unit *= _ONE + costs.taker_fee_bps / _BPS
            wanted = (target * equity / unit / step).to_integral_value(ROUND_FLOOR) * step
            if wanted > held:
                affordable = (cash / unit / step).to_integral_value(ROUND_FLOOR) * step
                quantity, side = min(wanted - held, affordable), IntentSide.BUY
            else:
                quantity, side = held - wanted, IntentSide.SELL
            if held > 0 and equity > 0:
                if quantity * bar.close < sizing.rebalance_band * equity:
                    return None
        quantity = +quantity
    if quantity <= 0:
        return None
    return OfflineIntent(bar.source_event_id, bar.close_time, side, quantity)


def _risk_gate(
    risk: RiskEngine, intent: OfflineIntent, admitted: tuple[Candle, ...],
    bar: Candle, held: Decimal, stop_price: Decimal | None,
    entry_price: Decimal | None, equity: Decimal,
    peak: Decimal, month_start: Decimal, decisions: list[RiskDecision],
    day: tuple[Decimal, Decimal, int] | None = None,
) -> OfflineIntent | None:
    """Ask the independent engine; it can only shrink or refuse a BUY."""
    if intent.side is IntentSide.SELL:
        decisions.append(risk.record_exit(
            symbol=risk.rules.symbol, source_event_id=bar.source_event_id,
            decided_at=bar.close_time, reference_price=bar.close,
            quantity=intent.base_quantity, stop_hit=False, stop_price=stop_price,
            equity_quote=equity,
        ))
        return intent
    period = risk.policy.atr_period
    atr = None
    if len(admitted) >= period + 1:
        atr = atr_wilder(admitted, period, as_of=bar.close_time).value
    positions: tuple[OpenPosition, ...] = ()
    if held > 0:
        positions = (OpenPosition(
            risk.rules.symbol, held,
            entry_price if entry_price is not None else bar.close, bar.close,
            stop_price if stop_price is not None else _ZERO,
        ),)
    decision = risk.evaluate_entry(EntryRequest(
        risk.rules.symbol, bar.source_event_id, bar.close_time, bar.close, atr,
        intent.base_quantity,
        AccountSnapshot(equity, peak, month_start, positions)
        if day is None else
        AccountSnapshot(equity, peak, month_start, positions, *day),
    ))
    decisions.append(decision)
    if decision.approved_quantity <= 0:
        return None
    return replace(intent, base_quantity=decision.approved_quantity)


def evaluate_strategy(
    evidence: tuple[CandleReceipt, ...],
    window: HistoricalWindow,
    spec: StrategySpec,
    *,
    initial_quote_cash: Decimal,
    costs: CostAssumptions,
    context_slots: int = 0,
    quantity_step: Decimal = Decimal("0.00001"),
    sizing: EquityFractionSizing | None = None,
    risk: RiskEngine | None = None,
) -> StrategyComparison:
    """Evaluate one plugin causally over `window`, trading only inside it.

    `context_slots` > 0 lets indicators read that many admitted candles BEFORE
    `window.start` (read-only warmup; no trades, no PnL there). Every decision
    re-queries the replay with as_of equal to that bar's close, so delayed
    receipts can never create a retroactive signal. The last bar has no next
    open and cannot generate an intent. With context_slots=0 and the EMA/SMA
    plugin this reproduces TB-005-C `evaluate_alignment_research` exactly.
    """
    check_spec(spec)
    if not isinstance(costs, CostAssumptions):
        raise ValueError("costs must be CostAssumptions")
    _decimal(initial_quote_cash, "initial_quote_cash", positive=True)
    _decimal(quantity_step, "quantity_step", positive=True)
    if not isinstance(window, HistoricalWindow):
        raise ValueError("window must be HistoricalWindow")
    if window.expected_slots > _MAX_EVALUATION_SLOTS:
        raise ValueError("historical research window exceeds evaluation budget")
    if sizing is not None and not isinstance(sizing, EquityFractionSizing):
        raise ValueError("sizing must be EquityFractionSizing or None")
    if risk is not None:
        if not isinstance(risk, RiskEngine):
            raise ValueError("risk must be RiskEngine or None")
        if risk.rules.symbol != window.pair.symbol:
            raise ValueError("risk symbol rules do not match the evaluated pair")
        if sizing is None:
            sizing = EquityFractionSizing(quantity_step=risk.rules.quantity_step)
    if sizing is not None:
        quantity_step = sizing.quantity_step
    if (isinstance(context_slots, bool) or not isinstance(context_slots, int)
        or not 0 <= context_slots <= _MAX_CONTEXT_SLOTS):
        raise ValueError(f"context_slots must be integer in [0, {_MAX_CONTEXT_SLOTS}]")

    def blocked() -> StrategyComparison:
        run = simulate_spot_next_open(
            evidence, window, (), initial_quote_cash=initial_quote_cash, costs=costs
        )
        return StrategyComparison(
            SimulationStatus.BLOCKED, spec, context_slots, (), (),
            run, run, run, run, None, None, None, None,
        )

    complete = query_historical(evidence, window)
    if complete.status is not ReplayStatus.SATISFIED:
        return blocked()
    context_start = window.start - window.timeframe * context_slots
    if context_slots:
        context = HistoricalWindow(
            window.pair, window.timeframe, context_start, window.start,
            window.start, context_slots,
        )
        if query_historical(evidence, context).status is not ReplayStatus.SATISFIED:
            return blocked()

    bars = complete.bars
    # TB-009-E fast path, exactly equivalent to re-querying the replay: a
    # prefix query at a bar's close is SATISFIED iff every accepted candle of
    # the prefix (context + window) was available by that close, because the
    # full query already proved each slot has exactly one closed receipt.
    # Otherwise the original query runs and decides (e.g. NOT_ADMITTED).
    context_bars: tuple[Candle, ...] = ()
    if context_slots:
        context_bars = query_historical(evidence, HistoricalWindow(
            window.pair, window.timeframe, context_start, window.start,
            window.start, context_slots,
        )).bars
    all_bars = context_bars + bars
    ready_at: dict[Candle, datetime] = {}
    for receipt in evidence:
        at = receipt.available_at
        if at is not None and (receipt.candle not in ready_at or at < ready_at[receipt.candle]):
            ready_at[receipt.candle] = at
    prefix_ready: list[datetime] = []
    latest: datetime | None = None
    for candle in all_bars:
        at = ready_at[candle]
        latest = at if latest is None or at > latest else latest
        prefix_ready.append(latest)
    observations: list[StrategyObservation] = []
    generated: list[OfflineIntent] = []
    previous: Decimal | None = None
    # Equity-fraction sizing mirrors the TB-005-B fill arithmetic causally:
    # the fill of a decision at bar i-1 happens at bar i's open, which is
    # known at bar i's close. The final simulator run is cross-checked below.
    cash = +initial_quote_cash
    held = _ZERO
    pending: OfflineIntent | None = None
    # Risk state (only with `risk`): stop of the open position, marked peak
    # and month-start equity, all from closes already known at each decision.
    decisions: list[RiskDecision] = []
    stop_price: Decimal | None = None
    entry_price: Decimal | None = None
    pending_stop: Decimal | None = None
    peak = last_equity = +initial_quote_cash
    month_start = last_equity
    month_key: tuple[int, int] | None = None
    # TB-009-A daily state (only when the policy declares `daily`): UTC day of
    # the bar's open, equity marked at the previous close, realized PnL of
    # positions closed today (cash after going flat - cash before the entry)
    # and approved entries decided today.
    daily = risk is not None and risk.policy.daily is not None
    day_key: date | None = None
    day_start = last_equity
    day_realized = _ZERO
    day_entries = 0
    entry_cash = _ZERO

    for index, bar in enumerate(bars[:-1]):
        if daily and bar.open_time.date() != day_key:
            day_key, day_start = bar.open_time.date(), last_equity
            day_realized, day_entries = _ZERO, 0
        if sizing is not None and pending is not None:
            before, cash_before = held, cash
            cash, held = _apply_fill(pending, bar, cash, held, costs)
            if before == 0 and held > 0:
                stop_price = pending_stop
                entry_price = bar.open * (_ONE + costs.slippage_bps / _BPS)
                entry_cash = cash_before
            if held == 0:
                if before > 0:
                    day_realized += cash - entry_cash
                stop_price = entry_price = None
            pending = pending_stop = None
        available = context_slots + index + 1
        if available < spec.warmup_bars:
            observations.append(StrategyObservation(
                bar.source_event_id, bar.close_time, DecisionState.WARMUP, None, None,
            ))
            continue
        # The actual information frontier for this decision.
        prefix = HistoricalWindow(
            window.pair, window.timeframe, context_start,
            bar.close_time, bar.close_time, available,
        )
        if prefix_ready[available - 1] <= bar.close_time:
            admitted_bars = all_bars[:available]
        else:
            admitted_bars = query_historical(evidence, prefix).bars
        if not admitted_bars:
            observations.append(StrategyObservation(
                bar.source_event_id, bar.close_time, DecisionState.NOT_ADMITTED,
                None, None,
            ))
            previous = None
            continue
        if risk is not None:
            with localcontext() as ctx:
                ctx.prec = _PRECISION
                equity = +(cash + held * bar.close)
            key = (bar.open_time.year, bar.open_time.month)
            if key != month_key:
                month_key, month_start = key, last_equity
            peak = max(peak, equity)
            last_equity = equity
            if held > 0 and stop_hit(bar.close, stop_price):
                pending = OfflineIntent(
                    bar.source_event_id, bar.close_time, IntentSide.SELL, held,
                )
                generated.append(pending)
                decisions.append(risk.record_exit(
                    symbol=risk.rules.symbol, source_event_id=bar.source_event_id,
                    decided_at=bar.close_time, reference_price=bar.close,
                    quantity=held, stop_hit=True, stop_price=stop_price,
                    equity_quote=equity,
                ))
                observations.append(StrategyObservation(
                    bar.source_event_id, bar.close_time, DecisionState.RISK_STOP,
                    None, IntentSide.SELL,
                ))
                # TB-009: after a stop the position is flat; the strategy must
                # see that, or a "keep previous" rule would re-buy at once.
                previous = _ZERO
                continue
        target = _check_target(spec.target_exposure(admitted_bars, previous), previous)
        side: IntentSide | None = None
        if target is not None and sizing is not None:
            intent = _equity_intent(bar, target, cash, held, costs, sizing)
            if intent is not None and risk is not None:
                intent = _risk_gate(
                    risk, intent, admitted_bars, bar, held, stop_price, entry_price,
                    equity, peak, month_start, decisions,
                    (day_start, day_realized, day_entries) if daily else None,
                )
                if intent is not None and intent.side is IntentSide.BUY:
                    pending_stop = decisions[-1].stop_price
                    day_entries += 1
            if intent is not None:
                side = intent.side
                generated.append(intent)
                pending = intent
        elif target is not None:
            with localcontext() as ctx:
                ctx.prec = _PRECISION
                delta = target - (previous if previous is not None else _ZERO)
                quantity = +(abs(delta) * spec.base_quantity)
            if delta != 0 and quantity > 0:
                side = IntentSide.BUY if delta > 0 else IntentSide.SELL
                generated.append(OfflineIntent(
                    bar.source_event_id, bar.close_time, side, quantity,
                ))
        previous = target
        observations.append(StrategyObservation(
            bar.source_event_id, bar.close_time, DecisionState.DECIDED, target, side,
        ))

    first_buy: tuple[OfflineIntent, ...] = ()
    full_buy: tuple[OfflineIntent, ...] = ()
    if len(bars) > 1:
        first_buy = (OfflineIntent(
            bars[0].source_event_id, bars[0].close_time,
            IntentSide.BUY, spec.base_quantity,
        ),)
        full_qty = _full_quantity(initial_quote_cash, bars[1].open, costs, quantity_step)
        if full_qty > 0:
            full_buy = (OfflineIntent(
                bars[0].source_event_id, bars[0].close_time, IntentSide.BUY, full_qty,
            ),)

    def run(intents: tuple[OfflineIntent, ...]) -> OfflineSimulationResult:
        return simulate_spot_next_open(
            evidence, window, intents,
            initial_quote_cash=initial_quote_cash, costs=costs,
        )

    research_run = run(tuple(generated))
    if sizing is not None and research_run.status is SimulationStatus.COMPLETE:
        if len(bars) > 1 and pending is not None:
            cash, held = _apply_fill(pending, bars[-1], cash, held, costs)
        if research_run.final_quote_cash != cash or research_run.final_base_quantity != held:
            raise AssertionError("equity-fraction tracker diverged from offline simulator")
    buy_hold = run(first_buy)
    buy_hold_full = run(full_buy)
    cash = run(())
    runs = (research_run, buy_hold, buy_hold_full, cash)
    if any(x.status is not SimulationStatus.COMPLETE for x in runs):
        raise AssertionError("fully admitted history produced blocked offline comparison")
    return StrategyComparison(
        SimulationStatus.COMPLETE, spec, context_slots,
        tuple(observations), tuple(generated),
        research_run, buy_hold, buy_hold_full, cash,
        _metrics(research_run, initial_quote_cash),
        _metrics(buy_hold, initial_quote_cash),
        _metrics(buy_hold_full, initial_quote_cash),
        _metrics(cash, initial_quote_cash),
        tuple(decisions),
    )
