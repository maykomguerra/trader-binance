"""TB-004 deterministic, local-only dashboard artifact.

Reuse the TB-003 domain methods; never implement EMA/SMA twice.
No credentials, broker I/O, network, live clock or executable trading.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

from .indicators import IndicatorValue, ema_close, sma_close
from .market import Candle, SpotSymbol
from .quality import assess_candle

SCHEMA_VERSION = "TB004_OFFLINE_INDICATORS_V1"
DATASET_ID = "TB004_SYNTHETIC_SAMPLE_V1"
SOURCE = "TB004_SYNTHETIC_OFFLINE_FIXTURE"
REFERENCE = datetime(2026, 11, 8, 10, 0, tzinfo=timezone.utc)
CADENCE = timedelta(minutes=1)


def _iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _synthetic_bars() -> tuple[Candle, ...]:
    pair = SpotSymbol("BINANCE", "BTCUSDT", "BTC", "USDT")
    prices = ("100.01", "100.02", "100.03", "100.04", "100.05")
    return tuple(
        Candle(
            pair=pair,
            timeframe=CADENCE,
            open_time=REFERENCE + CADENCE * index,
            close_time=REFERENCE + CADENCE * (index + 1),
            open=Decimal(price),
            high=Decimal(price),
            low=Decimal(price),
            close=Decimal(price),
            base_volume=Decimal("0.00000042"),
            quote_volume=None,
            source=SOURCE,
            source_event_id=f"tb004-synthetic-{index}",
            closed=True,
        )
        for index, price in enumerate(prices)
    )


def _indicator_record(value: IndicatorValue) -> dict[str, object]:
    return {
        "kind": value.indicator,
        "period": value.period,
        "decimal_value": str(value.value),
        "candle_close_utc": _iso_utc(value.as_of),
        "input_event_ids": list(value.input_event_ids),
    }


def _scenario(
    *,
    status: str,
    as_of_utc: str | None,
    quality_status: str,
    quality_reason: str,
    indicators: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    return {
        "status": status,
        "symbol": "BTCUSDT",
        "timeframe": "1m",
        "source": SOURCE,
        "as_of_utc": as_of_utc,
        "quality": {"status": quality_status, "reason": quality_reason},
        "indicators": indicators if indicators is not None else [],
    }


def build_offline_payload() -> dict[str, object]:
    """Build fixed scenarios without writing, reading or using the current clock."""
    bars = _synthetic_bars()
    last = bars[-1]
    cutoff = last.close_time
    good = assess_candle(last, as_of=cutoff, max_age=2 * CADENCE)
    if good.status.value != "GOOD":
        raise ValueError("invalid synthetic normal reference")
    stale_cutoff = cutoff + 10 * CADENCE
    stale = assess_candle(last, as_of=stale_cutoff, max_age=2 * CADENCE)
    if stale.reason.value != "STALE_CANDLE":
        raise ValueError("invalid synthetic stale reference")
    normal = [
        _indicator_record(sma_close(bars, 3, as_of=cutoff)),
        _indicator_record(ema_close(bars, 3, as_of=cutoff)),
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "dataset_id": DATASET_ID,
        "synthetic": True,
        "generator": "trader_binance.offline_export",
        "scenarios": {
            "normal": _scenario(
                status="READY", as_of_utc=_iso_utc(cutoff),
                quality_status=good.status.value,
                quality_reason=good.reason.value,
                indicators=normal,
            ),
            "empty": _scenario(
                status="EMPTY", as_of_utc=None,
                quality_status="NOT_EVALUATED", quality_reason="NO_CANDLES",
            ),
            "stale": _scenario(
                status="STALE", as_of_utc=_iso_utc(stale_cutoff),
                quality_status=stale.status.value, quality_reason=stale.reason.value,
            ),
            "error": _scenario(
                status="ERROR", as_of_utc=None,
                quality_status="NOT_EVALUATED", quality_reason="SYNTHETIC_EXPORT_ERROR",
            ),
            "unavailable": _scenario(
                status="UNAVAILABLE", as_of_utc=None,
                quality_status="NOT_EVALUATED", quality_reason="SOURCE_UNAVAILABLE",
            ),
        },
    }


def render_offline_payload() -> str:
    """Canonical ASCII-safe JSON bytes with no environment/clock dependency."""
    return json.dumps(build_offline_payload(), sort_keys=True, indent=2, ensure_ascii=True) + "\n"
