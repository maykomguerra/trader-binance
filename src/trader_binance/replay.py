"""Offline 24/7 historical candle coverage and causal replay admission.

Adapted from *ideas and failure cases* of CODEX Trader M7.5 temporal/historical
contracts, without importing NYSE session/calendar dependencies or frozen roles.

Strictly research-only: no strategy execution, simulated orders, ledger or I/O.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

from .market import Candle, SpotSymbol, _utc

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MAX_SLOTS = 300_000  # TB-009-E: 15m over 2018-2024 (~245k); was 10,000


class SlotStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    MISSING = "MISSING"
    FORMING = "FORMING"
    NOT_YET_AVAILABLE = "NOT_YET_AVAILABLE"
    CONFLICT = "CONFLICT"


class ReplayStatus(str, Enum):
    SATISFIED = "SATISFIED"
    INSUFFICIENT = "INSUFFICIENT"
    CONFLICTING = "CONFLICTING"


@dataclass(frozen=True, slots=True)
class CandleReceipt:
    """Separate observed/confirmed availability from candle's claimed closure.

    This is an *offline factual envelope* whose timestamps come from the caller;
    source authenticity is not established by this dataclass.
    """

    candle: Candle
    received_at: datetime
    confirmed_at: datetime | None

    def __post_init__(self) -> None:
        if not isinstance(self.candle, Candle):
            raise ValueError("candle must be Candle")
        object.__setattr__(self, "received_at", _utc(self.received_at, "received_at"))
        if self.received_at < self.candle.open_time:
            raise ValueError("receipt cannot predate candle open")
        if self.candle.closed:
            if self.confirmed_at is None:
                raise ValueError("closed candle requires separate closure confirmation")
            confirmed = _utc(self.confirmed_at, "confirmed_at")
            if confirmed < self.candle.close_time:
                raise ValueError("closure confirmation cannot predate interval close")
            object.__setattr__(self, "confirmed_at", confirmed)
        elif self.confirmed_at is not None:
            raise ValueError("forming candles cannot declare closure confirmation")

    @property
    def available_at(self) -> datetime | None:
        """Earliest instant when a closed candle can become eligible."""
        if not self.candle.closed or self.confirmed_at is None:
            return None
        return max(self.candle.close_time, self.received_at, self.confirmed_at)


@dataclass(frozen=True, slots=True)
class HistoricalWindow:
    """Explicit interval [start,end) on a UTC 24/7 grid, as-of gated."""

    pair: SpotSymbol
    timeframe: timedelta
    start: datetime
    end: datetime
    as_of: datetime
    required_bars: int

    def __post_init__(self) -> None:
        if not isinstance(self.pair, SpotSymbol):
            raise ValueError("pair must be SpotSymbol")
        if not isinstance(self.timeframe, timedelta) or self.timeframe <= timedelta():
            raise ValueError("timeframe must be positive timedelta")
        if self.timeframe.microseconds != 0:
            raise ValueError("timeframe must have whole-second precision")
        if isinstance(self.required_bars, bool) or not isinstance(self.required_bars, int) or self.required_bars < 1:
            raise ValueError("required_bars must be a positive integer")
        for name in ("start", "end", "as_of"):
            object.__setattr__(self, name, _utc(getattr(self, name), name))
        if self.end <= self.start:
            raise ValueError("historical window must have positive duration")
        if ((self.start - _EPOCH) % self.timeframe != timedelta()
            or (self.end - _EPOCH) % self.timeframe != timedelta()):
            raise ValueError("window boundaries must align to the UTC cadence")
        slots = (self.end - self.start) // self.timeframe
        if slots > _MAX_SLOTS:
            raise ValueError("historical window exceeds offline slot budget")

    @property
    def expected_slots(self) -> int:
        return (self.end - self.start) // self.timeframe


@dataclass(frozen=True, slots=True)
class HistoricalSlot:
    start: datetime
    end: datetime
    status: SlotStatus
    candle: Candle | None


@dataclass(frozen=True, slots=True)
class HistoricalResult:
    query: HistoricalWindow
    slots: tuple[HistoricalSlot, ...]
    status: ReplayStatus
    bars: tuple[Candle, ...]

    @property
    def complete(self) -> bool:
        return self.status is ReplayStatus.SATISFIED


def query_historical(evidence: tuple[CandleReceipt, ...], query: HistoricalWindow) -> HistoricalResult:
    """Return *only fully admitted* bars; reject partial, delayed or conflicting history.

    Evidence may arrive out of order. Only receipts whose arrival AND closure
    confirmation existed at query.as_of can contribute. No future leakage.

    When history is insufficient/conflicting, `bars` is empty by construction;
    diagnostic slots remain visible without exposing uncertain candle values.
    """
    if not isinstance(query, HistoricalWindow):
        raise TypeError("query must be HistoricalWindow")
    if not isinstance(evidence, tuple) or not all(isinstance(x, CandleReceipt) for x in evidence):
        raise ValueError("evidence must be tuple of CandleReceipt")

    deduplicated: dict[tuple[SpotSymbol, timedelta, str, str], CandleReceipt] = {}
    for receipt in evidence:
        c = receipt.candle
        key = (c.pair, c.timeframe, c.source, c.source_event_id)
        previous = deduplicated.get(key)
        if previous is not None:
            if previous != receipt:
                raise ValueError("conflicting duplicate event identity")
            continue
        deduplicated[key] = receipt

    by_start: dict[datetime, list[CandleReceipt]] = {}
    for receipt in deduplicated.values():
        c = receipt.candle
        if (c.pair == query.pair and c.timeframe == query.timeframe
            and query.start <= c.open_time < query.end):
            by_start.setdefault(c.open_time, []).append(receipt)

    slots: list[HistoricalSlot] = []
    current = query.start
    while current < query.end:
        end = current + query.timeframe
        relevant = by_start.get(current, [])
        status = SlotStatus.MISSING
        accepted: Candle | None = None
        if end > query.as_of:
            status = SlotStatus.NOT_YET_AVAILABLE
        elif relevant:
            visible = tuple(item for item in relevant if item.received_at <= query.as_of)
            closed = tuple(item for item in visible if item.available_at is not None
                           and item.available_at <= query.as_of)
            if len(closed) > 1:
                status = SlotStatus.CONFLICT
            elif len(closed) == 1:
                status = SlotStatus.AVAILABLE
                accepted = closed[0].candle
            elif any(not item.candle.closed for item in visible):
                status = SlotStatus.FORMING
            else:
                status = SlotStatus.NOT_YET_AVAILABLE
        slots.append(HistoricalSlot(current, end, status, accepted))
        current = end

    statuses = {slot.status for slot in slots}
    if SlotStatus.CONFLICT in statuses:
        result_status = ReplayStatus.CONFLICTING
    elif len(slots) < query.required_bars or statuses != {SlotStatus.AVAILABLE}:
        result_status = ReplayStatus.INSUFFICIENT
    else:
        result_status = ReplayStatus.SATISFIED

    # Fail closed for any gap/conflict/late event; never return a partial feature input.
    bars = tuple(slot.candle for slot in slots if slot.candle is not None) if result_status is ReplayStatus.SATISFIED else ()
    return HistoricalResult(query, tuple(slots), result_status, bars)
