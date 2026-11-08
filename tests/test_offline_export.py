"""TB-004 integration contract tests: no runtime exchange, no clock, no orders."""

from datetime import timedelta
from decimal import Decimal
import json
import unittest

from trader_binance.offline_export import (
    DATASET_ID,
    SCHEMA_VERSION,
    SOURCE,
    _synthetic_bars,
    build_offline_payload,
    render_offline_payload,
)
from trader_binance.indicators import ema_close, sma_close
from trader_binance.quality import assess_candle


class OfflineExportTests(unittest.TestCase):
    def test_export_is_reproducible_and_parseable(self) -> None:
        self.assertEqual(render_offline_payload(), render_offline_payload())
        payload = json.loads(render_offline_payload())
        self.assertEqual(payload, build_offline_payload())
        self.assertTrue(payload["synthetic"])
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["dataset_id"], DATASET_ID)

    def test_normal_values_are_generated_by_tb003_not_recomputed(self) -> None:
        payload = build_offline_payload()
        normal = payload["scenarios"]["normal"]
        bars = _synthetic_bars()
        self.assertEqual(normal["status"], "READY")
        self.assertEqual(normal["source"], SOURCE)
        self.assertEqual(normal["quality"], {"status": "GOOD", "reason": "USABLE"})
        expected = (sma_close(bars, 3, as_of=bars[-1].close_time), ema_close(bars, 3, as_of=bars[-1].close_time))
        for got, source in zip(normal["indicators"], expected, strict=True):
            self.assertEqual(got["decimal_value"], str(source.value))
            self.assertEqual(got["kind"], source.indicator)
            self.assertEqual(got["period"], source.period)
            self.assertEqual(got["input_event_ids"], list(source.input_event_ids))
            self.assertEqual(got["candle_close_utc"], "2026-11-08T10:05:00Z")
            self.assertIsInstance(got["decimal_value"], str)
            self.assertNotIsInstance(got["decimal_value"], float)

    def test_stale_is_rejected_by_python_quality_gate_and_no_value_leaks(self) -> None:
        payload = build_offline_payload()
        stale = payload["scenarios"]["stale"]
        self.assertEqual(stale["status"], "STALE")
        self.assertEqual(stale["quality"]["status"], "BAD")
        self.assertEqual(stale["quality"]["reason"], "STALE_CANDLE")
        self.assertEqual(stale["indicators"], [])
        bars = _synthetic_bars()
        self.assertEqual(
            assess_candle(bars[-1], as_of=bars[-1].close_time + timedelta(minutes=10),
                          max_age=timedelta(minutes=2)).reason.value,
            "STALE_CANDLE",
        )

    def test_negative_scenarios_never_export_indicator_values(self) -> None:
        payload = build_offline_payload()
        for scenario in ("empty", "error", "unavailable"):
            with self.subTest(scenario=scenario):
                record = payload["scenarios"][scenario]
                self.assertEqual(record["indicators"], [])
                self.assertEqual(record["quality"]["status"], "NOT_EVALUATED")

    def test_export_never_uses_float_for_financial_values(self) -> None:
        payload = build_offline_payload()
        self.assertEqual(payload["scenarios"]["normal"]["indicators"][0]["decimal_value"], "100.04")
        self.assertEqual(payload["scenarios"]["normal"]["indicators"][1]["decimal_value"], "100.0400")
        self.assertEqual(_synthetic_bars()[0].base_volume, Decimal("0.00000042"))


if __name__ == "__main__":
    unittest.main()
