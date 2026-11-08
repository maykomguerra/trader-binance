"""Deterministic time-quality admission for closed, structurally valid candles.

No machine clock is consulted; the caller supplies the observation time.
Historical replay chooses its own as_of. Quality is not a trading-risk check.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .market import Candle, _utc


class QualityStatus(str, Enum):
    GOOD = "GOOD"
    BAD = "BAD"


class QualityReason(str, Enum):
    USABLE = "USABLE"
    OPEN_CANDLE = "OPEN_CANDLE"
    FUTURE_CANDLE = "FUTURE_CANDLE"
    STALE_CANDLE = "STALE_CANDLE"


@dataclass(frozen=True, slots=True)
class QualityResult:
    status: QualityStatus
    reason: QualityReason


def assess_candle(candle: Candle, *, as_of: datetime, max_age: timedelta) -> QualityResult:
    if not isinstance(candle, Candle):
        raise TypeError("candle must be Candle")
    reference = _utc(as_of, "as_of")
    if not isinstance(max_age, timedelta) or max_age < timedelta():
        raise ValueError("max_age must be non-negative timedelta")
    if not candle.closed:
        return QualityResult(QualityStatus.BAD, QualityReason.OPEN_CANDLE)
    if candle.close_time > reference:
        return QualityResult(QualityStatus.BAD, QualityReason.FUTURE_CANDLE)
    if reference - candle.close_time > max_age:
        return QualityResult(QualityStatus.BAD, QualityReason.STALE_CANDLE)
    return QualityResult(QualityStatus.GOOD, QualityReason.USABLE)
