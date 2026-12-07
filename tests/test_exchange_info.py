"""TB-008-A: exchangeInfo parsing, declared x exchange report, verified filters (offline)."""
import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from trader_binance.exchange_info import (
    DECLARED_LOOSER, DECLARED_STRICTER, EQUAL, MISSING, build_verified_document,
    compare_with_declared, load_verified_filters, parse_exchange_info,
)
from trader_binance.paper_broker import SymbolStatus, load_declared_filters

ROOT = Path(__file__).resolve().parents[1]
DECLARED = load_declared_filters(ROOT / "config" / "binance_spot_filters_declared.json")
URL = 'https://data-api.binance.vision/api/v3/exchangeInfo?symbols=["BTCUSDT","ETHUSDT"]'


def _symbol(symbol, base, lot_min, lot_step, market_max):
    # Official response layout; values are the 2026-10-20 public snapshot recorded in
    # docs/validation/TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md (reconstructed fixture).
    return {
        "symbol": symbol, "status": "TRADING", "baseAsset": base, "quoteAsset": "USDT",
        "filters": [
            {"filterType": "PRICE_FILTER", "minPrice": "0.01000000",
             "maxPrice": "1000000.00000000", "tickSize": "0.01000000"},
            {"filterType": "LOT_SIZE", "minQty": lot_min, "maxQty": "9000.00000000",
             "stepSize": lot_step},
            {"filterType": "ICEBERG_PARTS", "limit": 100},
            {"filterType": "MARKET_LOT_SIZE", "minQty": "0.00000000", "maxQty": market_max,
             "stepSize": "0.00000000"},
            {"filterType": "TRAILING_DELTA", "minTrailingAboveDelta": 10},
            {"filterType": "PERCENT_PRICE_BY_SIDE", "bidMultiplierUp": "5"},
            {"filterType": "NOTIONAL", "minNotional": "5.00000000", "applyMinToMarket": True,
             "maxNotional": "9000000.00000000", "applyMaxToMarket": False,
             "avgPriceMins": 5},
            {"filterType": "MAX_NUM_ORDERS", "maxNumOrders": 200},
        ],
    }


BASE = {
    "timezone": "UTC", "serverTime": 1792500254407, "rateLimits": [], "exchangeFilters": [],
    "symbols": [
        _symbol("BTCUSDT", "BTC", "0.00001000", "0.00001000", "142.98370104"),
        _symbol("ETHUSDT", "ETH", "0.00010000", "0.00010000", "3741.28963125"),
    ],
}


def _raw(data=None) -> bytes:
    return json.dumps(BASE if data is None else data).encode()


def _verdicts(report):
    return {(r["symbol"], r["field"]): r["verdict"] for r in report["rows"]}


class ExchangeInfoTests(unittest.TestCase):
    def test_reproduces_manual_check_of_2026_10_20(self):
        snap = parse_exchange_info(_raw(), ["BTCUSDT", "ETHUSDT"])
        report = compare_with_declared(DECLARED, snap)
        self.assertTrue(report["ok"])
        not_equal = {k: v for k, v in _verdicts(report).items() if v != EQUAL}
        self.assertEqual(not_equal, {
            ("BTCUSDT", "MARKET_LOT_SIZE.maxQty"): DECLARED_STRICTER,
            ("ETHUSDT", "MARKET_LOT_SIZE.maxQty"): DECLARED_STRICTER,
        })
        self.assertEqual(report["unmodeled_filters"]["BTCUSDT"],
                         ["ICEBERG_PARTS", "MAX_NUM_ORDERS", "PERCENT_PRICE_BY_SIDE",
                          "TRAILING_DELTA"])
        self.assertEqual(report["declared_filters_sha256"], DECLARED.file_sha256)

    def test_looser_declared_value_fails_report(self):
        data = copy.deepcopy(BASE)
        data["symbols"][0]["filters"][6]["minNotional"] = "10.00000000"  # exchange stricter
        data["symbols"][1]["filters"][1]["stepSize"] = "0.00100000"
        report = compare_with_declared(DECLARED, parse_exchange_info(_raw(data),
                                                                      ["BTCUSDT", "ETHUSDT"]))
        self.assertFalse(report["ok"])
        v = _verdicts(report)
        self.assertEqual(v[("BTCUSDT", "NOTIONAL.minNotional")], DECLARED_LOOSER)
        self.assertEqual(v[("ETHUSDT", "LOT_SIZE.stepSize")], DECLARED_LOOSER)

    def test_status_and_missing_symbol(self):
        data = copy.deepcopy(BASE)
        data["symbols"][0]["status"] = "BREAK"
        snap = parse_exchange_info(_raw(data), ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
        self.assertEqual(snap.missing_symbols, ("SOLUSDT",))
        v = _verdicts(compare_with_declared(DECLARED, snap))
        self.assertEqual(v[("BTCUSDT", "status")], DECLARED_LOOSER)
        self.assertEqual(v[("SOLUSDT", "symbol")], MISSING)
        with self.assertRaises(ValueError):
            build_verified_document(snap, DECLARED, source_url=URL,
                                    received_at=datetime.now(timezone.utc))

    def test_fail_closed_on_bad_input(self):
        cases = []
        unknown = copy.deepcopy(BASE)
        unknown["symbols"][0]["status"] = "PRE_TRADING"
        cases.append(_raw(unknown))
        no_price = copy.deepcopy(BASE)
        del no_price["symbols"][0]["filters"][0]
        cases.append(_raw(no_price))
        float_value = copy.deepcopy(BASE)
        float_value["symbols"][0]["filters"][1]["minQty"] = 0.00001
        cases.append(_raw(float_value))
        no_time = copy.deepcopy(BASE)
        del no_time["serverTime"]
        cases.append(_raw(no_time))
        cases.append(b"<html>blocked</html>")
        for raw in cases:
            with self.subTest(raw=raw[:40]), self.assertRaises(ValueError):
                parse_exchange_info(raw, ["BTCUSDT"])

    def test_legacy_min_notional_is_mapped(self):
        data = copy.deepcopy(BASE)
        data["symbols"][0]["filters"][6] = {"filterType": "MIN_NOTIONAL",
                                            "minNotional": "5.00000000",
                                            "applyToMarket": True, "avgPriceMins": 5}
        snap = parse_exchange_info(_raw(data), ["BTCUSDT"])
        self.assertEqual(snap.symbols["BTCUSDT"].filters["NOTIONAL"]["minNotional"], "5")
        self.assertEqual(snap.symbols["BTCUSDT"].filters["NOTIONAL"]["maxNotional"], "0")

    def test_verified_document_round_trip(self):
        snap = parse_exchange_info(_raw(), ["BTCUSDT", "ETHUSDT"])
        doc = build_verified_document(snap, DECLARED, source_url=URL,
                                      received_at=datetime(2026, 10, 20, 12, 44, 15,
                                                           tzinfo=timezone.utc))
        self.assertEqual(doc["server_time_utc"], "2026-10-20T12:44:14.407000Z")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "verified.json"
            path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            loaded = load_verified_filters(path)
            self.assertTrue(loaded.verified_against_exchange)
            btc = loaded.get("BTCUSDT")
            self.assertEqual(btc.status, SymbolStatus.TRADING)
            self.assertEqual(btc.market_lot.max_qty, Decimal("142.98370104"))
            self.assertEqual(btc.lot.step_size, DECLARED.get("BTCUSDT").lot.step_size)
            self.assertEqual(btc.to_risk_rules(), DECLARED.get("BTCUSDT").to_risk_rules())
            self.assertEqual(loaded.costs, DECLARED.costs)
            with self.assertRaises(ValueError):
                load_declared_filters(path)  # declared loader still refuses it
            doc["verified_against_exchange"] = False
            path.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_verified_filters(path)



def _load_cli():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "tb008a_cli", ROOT / "examples" / "fetch_binance_exchange_info.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ExchangeInfoCliTests(unittest.TestCase):
    """The CLI is tested with an injected fetch: no network in tests."""

    @classmethod
    def setUpClass(cls):
        cls.cli = _load_cli()

    def _fetch(self, data=None):
        def fetch(url):
            self.cli.check_url(url)
            if url.endswith("/api/v3/time"):
                return b'{"serverTime": 1792500254000}'
            return _raw(data)
        return fetch

    def test_allowlist(self):
        ok = [self.cli.exchange_info_url(["BTCUSDT"]),
              "https://data-api.binance.vision/api/v3/time"]
        for url in ok:
            self.cli.check_url(url)
        bad = ["http://data-api.binance.vision/api/v3/time",
               "https://api.binance.com/api/v3/exchangeInfo",
               "https://data-api.binance.vision/api/v3/account",
               "https://data-api.binance.vision/api/v3/order",
               "https://data-api.binance.vision/sapi/v1/capital/config/getall",
               "https://data-api.binance.vision.evil.example/api/v3/time",
               "https://user@data-api.binance.vision/api/v3/time"]
        for url in bad:
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.cli.check_url(url)

    def test_no_credentials_or_private_endpoints_in_cli(self):
        source = (ROOT / "examples" / "fetch_binance_exchange_info.py").read_text("utf-8")
        for term in ("X-MBX-APIKEY", "signature", "/sapi", "/api/v3/order", "/api/v3/account",
                     "userDataStream", "websocket", "hmac", "api.binance.com", "testnet", "secret"):
            self.assertNotIn(term.lower(), source.lower())

    def test_run_writes_evidence_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            code = self.cli.run(["BTCUSDT", "ETHUSDT"], out,
                                ROOT / "config" / "binance_spot_filters_declared.json",
                                fetch=self._fetch())
            self.assertEqual(code, 0)
            self.assertEqual((out / "exchange_info.raw.json").read_bytes(), _raw())
            self.assertTrue(load_verified_filters(out / "verified_filters.json")
                            .verified_against_exchange)
            report = json.loads((out / "diff_report.json").read_text("utf-8"))
            self.assertTrue(report["ok"])
            with self.assertRaises(ValueError):
                self.cli.run(["BTCUSDT"], out,
                             ROOT / "config" / "binance_spot_filters_declared.json",
                             fetch=self._fetch())

    def test_run_exit_2_when_declared_is_looser(self):
        data = copy.deepcopy(BASE)
        data["symbols"][0]["filters"][6]["minNotional"] = "10.00000000"
        with tempfile.TemporaryDirectory() as tmp:
            code = self.cli.run(["BTCUSDT", "ETHUSDT"], Path(tmp) / "run",
                                ROOT / "config" / "binance_spot_filters_declared.json",
                                fetch=self._fetch(data))
            self.assertEqual(code, 2)

    def test_bad_response_writes_nothing(self):
        def fetch(url):
            if url.endswith("/api/v3/time"):
                return b'{"serverTime": 1792500254000}'
            return b"<html>blocked</html>"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "run"
            with self.assertRaises(ValueError):
                self.cli.run(["BTCUSDT"], out,
                             ROOT / "config" / "binance_spot_filters_declared.json", fetch=fetch)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
