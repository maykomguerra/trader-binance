"""Pure offline Spot long-only fill assumptions on causally admitted candles.

This is a reproducible RESEARCH simulator, not broker execution, an OMS,
a portfolio ledger or evidence of exchange-grade fills.
Adapted concepts/cases: CODEX Trader causal history and open-source
honest-backtester next-bar timing; never reuse perpetual leverage/funding.

All quote/base arithmetic is Decimal. No network, credentials or orders.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, localcontext
from enum import Enum

from .market import Candle, _decimal, _utc
from .replay import CandleReceipt, HistoricalWindow, query_historical, ReplayStatus

_BPS = Decimal("10000")
_PRECISION = 34


class IntentSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class SimulationStatus(str, Enum):
    COMPLETE = "COMPLETE"
    BLOCKED = "BLOCKED"


class RejectionReason(str, Enum):
    UNKNOWN_SOURCE = "UNKNOWN_SOURCE"
    NO_NEXT_BAR = "NO_NEXT_BAR"
    DECISION_BEFORE_CLOSE = "DECISION_BEFORE_CLOSE"
    SOURCE_NOT_KNOWN = "SOURCE_NOT_KNOWN"
    MISSED_NEXT_OPEN = "MISSED_NEXT_OPEN"
    BELOW_MIN_NOTIONAL = "BELOW_MIN_NOTIONAL"
    INSUFFICIENT_QUOTE = "INSUFFICIENT_QUOTE"
    INSUFFICIENT_BASE = "INSUFFICIENT_BASE"


def _non_negative_decimal(value: Decimal, name: str) -> Decimal:
    return _decimal(value, name, positive=False)


@dataclass(frozen=True, slots=True)
class CostAssumptions:
    """Explicit hypothetical fees, slippage and min notional, NOT Binance filters.

    Taker fee is deducted in quote on both sides; real exchange fee assets may
    differ. No maker orders, partial fills, spread model or order book.
    """

    taker_fee_bps: Decimal
    slippage_bps: Decimal
    min_notional_quote: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        for name in ("taker_fee_bps", "slippage_bps", "min_notional_quote"):
            _non_negative_decimal(getattr(self, name), name)
        if self.taker_fee_bps >= _BPS or self.slippage_bps >= _BPS:
            raise ValueError("fees and slippage must each be below 10000 bps")


@dataclass(frozen=True, slots=True)
class OfflineIntent:
    """Research-only hypothesis, associated with one known closed candle.

    It is NOT a broker order and cannot be sent to any execution adapter.
    """

    source_event_id: str
    decision_at: datetime
    side: IntentSide
    base_quantity: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.source_event_id, str) or not self.source_event_id.strip():
            raise ValueError("source_event_id required")
        object.__setattr__(self, "decision_at", _utc(self.decision_at, "decision_at"))
        if not isinstance(self.side, IntentSide):
            raise ValueError("side must be IntentSide")
        _decimal(self.base_quantity, "base_quantity", positive=True)


@dataclass(frozen=True, slots=True)
class SimulatedFill:
    """Hypothetical full market fill at NEXT bar open plus adverse slippage."""

    side: IntentSide
    signal_event_id: str
    fill_bar_event_id: str
    fill_at: datetime
    base_quantity: Decimal
    price_quote_per_base: Decimal
    gross_quote: Decimal
    fee_quote: Decimal
    cash_after_quote: Decimal
    base_after: Decimal


@dataclass(frozen=True, slots=True)
class RejectedIntent:
    signal_event_id: str
    side: IntentSide
    reason: RejectionReason


@dataclass(frozen=True, slots=True)
class EquityPoint:
    """Gross closing mark only; does NOT assume instant liquidation or fees."""

    at: datetime
    quote_cash: Decimal
    base_quantity: Decimal
    closing_mark_quote: Decimal
    gross_equity_quote: Decimal


@dataclass(frozen=True, slots=True)
class OfflineSimulationResult:
    status: SimulationStatus
    reason: str
    fills: tuple[SimulatedFill, ...]
    rejected: tuple[RejectedIntent, ...]
    equity_curve: tuple[EquityPoint, ...]
    final_quote_cash: Decimal
    final_base_quantity: Decimal
    final_gross_equity_quote: Decimal
    net_change_vs_initial_quote: Decimal
    fees_quote_total: Decimal


def simulate_spot_next_open(
    evidence: tuple[CandleReceipt, ...],
    window: HistoricalWindow,
    intents: tuple[OfflineIntent, ...],
    *,
    initial_quote_cash: Decimal,
    costs: CostAssumptions,
) -> OfflineSimulationResult:
    """Evaluate explicit intents against admitted 24/7 history, no broker I/O.

    The decision must be after its source candle became available, and no later
    than the immediately following bar's open. The fill is an idealized
    zero-latency market fill at the next OPEN with adverse slippage, even though
    the bar is only known to the evaluator in hindsight. No same-candle fills.
    Invalid/missing/conflicted history returns BLOCKED with no fills or signals.
    """
    _non_negative_decimal(initial_quote_cash, "initial_quote_cash")
    if not isinstance(costs, CostAssumptions):
        raise ValueError("costs must be CostAssumptions")
    if not isinstance(intents, tuple) or not all(isinstance(i, OfflineIntent) for i in intents):
        raise ValueError("intents must be tuple of OfflineIntent")
    if len({item.source_event_id for item in intents}) != len(intents):
        raise ValueError("duplicate source_event_id in intents")
    history = query_historical(evidence, window)
    if history.status is not ReplayStatus.SATISFIED:
        return OfflineSimulationResult(
            SimulationStatus.BLOCKED, history.status.value, (), (), (),
            initial_quote_cash, Decimal(0), initial_quote_cash, Decimal(0), Decimal(0),
        )

    bars = history.bars
    unique_ids = [b.source_event_id for b in bars]
    if len(unique_ids) != len(set(unique_ids)):
        raise ValueError("ambiguous source_event_id within admitted history")
    indices = {value: n for n, value in enumerate(unique_ids)}
    receipts = {
        r.candle.source_event_id: r for r in evidence
        if r.candle.pair == window.pair and r.candle.timeframe == window.timeframe
        and r.candle.source_event_id in indices
    }
    ordered = sorted(intents, key=lambda x: (indices.get(x.source_event_id, len(bars)),
                                            x.source_event_id))
    fills: list[SimulatedFill] = []
    rejected: list[RejectedIntent] = []
    fills_by_index: dict[int, SimulatedFill] = {}
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        cash = +initial_quote_cash
        position = Decimal(0)
        total_fees = Decimal(0)

        for intent in ordered:
            index = indices.get(intent.source_event_id)
            reason: RejectionReason | None = None
            if index is None:
                reason = RejectionReason.UNKNOWN_SOURCE
            elif index + 1 >= len(bars):
                reason = RejectionReason.NO_NEXT_BAR
            else:
                prev = bars[index]
                nxt = bars[index + 1]
                receipt = receipts.get(prev.source_event_id)
                if intent.decision_at < prev.close_time:
                    reason = RejectionReason.DECISION_BEFORE_CLOSE
                elif (receipt is None or receipt.available_at is None
                      or intent.decision_at < receipt.available_at):
                    reason = RejectionReason.SOURCE_NOT_KNOWN
                elif intent.decision_at > nxt.open_time:
                    reason = RejectionReason.MISSED_NEXT_OPEN
                else:
                    # No real book, maker assumptions, spread or liquidity.
                    slip = costs.slippage_bps / _BPS
                    price = nxt.open * (
                        Decimal(1) + slip if intent.side is IntentSide.BUY
                        else Decimal(1) - slip
                    )
                    gross = +(intent.base_quantity * price)
                    fee = +(gross * costs.taker_fee_bps / _BPS)
                    if gross < costs.min_notional_quote:
                        reason = RejectionReason.BELOW_MIN_NOTIONAL
                    elif intent.side is IntentSide.BUY:
                        debit = gross + fee
                        if cash < debit:
                            reason = RejectionReason.INSUFFICIENT_QUOTE
                        else:
                            cash -= debit
                            position += intent.base_quantity
                    elif position < intent.base_quantity:
                        reason = RejectionReason.INSUFFICIENT_BASE
                    else:
                        cash += gross - fee
                        position -= intent.base_quantity
                    if reason is None:
                        total_fees += fee
                        fill = SimulatedFill(
                            intent.side, intent.source_event_id, nxt.source_event_id,
                            nxt.open_time, intent.base_quantity, +price, +gross,
                            +fee, +cash, +position,
                        )
                        fills.append(fill)
                        fills_by_index[index + 1] = fill
            if reason is not None:
                rejected.append(RejectedIntent(intent.source_event_id, intent.side, reason))

        # Reconstruct the path from individual fills (no use of final cash at
        # earlier timestamps). Ordered by candle index, preserving history.
        running_cash = +initial_quote_cash
        running_base = Decimal(0)
        points: list[EquityPoint] = []
        for index, bar in enumerate(bars):
            fill = fills_by_index.get(index)
            if fill is not None:
                if fill.side is IntentSide.BUY:
                    running_cash -= fill.gross_quote + fill.fee_quote
                    running_base += fill.base_quantity
                else:
                    running_cash += fill.gross_quote - fill.fee_quote
                    running_base -= fill.base_quantity
            gross_mark = +(running_cash + running_base * bar.close)
            points.append(EquityPoint(
                bar.close_time, +running_cash, +running_base, +bar.close, gross_mark
            ))
        if running_cash != cash or running_base != position:
            raise AssertionError("offline accounting mismatch")
        final_equity = points[-1].gross_equity_quote
        return OfflineSimulationResult(
            SimulationStatus.COMPLETE, "FULLY_ADMITTED_OFFLINE_REPLAY",
            tuple(fills), tuple(rejected), tuple(points),
            +cash, +position, final_equity,
            +(final_equity - initial_quote_cash), +total_fees,
        )
