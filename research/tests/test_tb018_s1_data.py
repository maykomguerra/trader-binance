"""TB-018-S1: synthetic tests for the stablecoin supply collector and gate 0.
Hand-written responses only; no network."""
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from research.tb018.gate0 import evaluate, signal, state, total_supply
from research.tb018.supply import (
    CM_HOST, check_url, check_window, cm_first_url, collect_cm, collect_llama,
    llama_url, read_series_csv, write_series_csv,
)

D0 = date(2019, 1, 1)
D1 = date(2024, 12, 31)


def _days(first=D0, last=D1):
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def _series(growth=0.001, base=1e9, drop=None):
    out, value = {}, base
    for i, d in enumerate(_days()):
        out[d] = value
        value *= (1 - growth) if drop and drop[0] <= d <= drop[1] else (1 + growth)
    return out


def _cm_payload(rows, next_url=None):
    data = [{"asset": a, "time": f"{d.isoformat()}T00:00:00.000000000Z", "SplyCur": str(v)}
            for a, d, v in rows]
    doc = {"data": data}
    if next_url:
        doc["next_page_url"] = next_url
    return json.dumps(doc).encode()


def _llama_payload(series):
    return json.dumps([
        {"date": str(int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())),
         "totalCirculating": {"peggedUSD": v}} for d, v in sorted(series.items())
    ]).encode()


class UrlAndWindow(unittest.TestCase):
    def test_refuses_other_hosts_and_keys(self):
        for url in ("http://community-api.coinmetrics.io/v4/x",
                    "https://api.binance.com/api/v3/order",
                    "https://user:pw@stablecoins.llama.fi/x",
                    f"https://{CM_HOST}/v4/x?api_key=abc"):
            with self.assertRaises(ValueError):
                check_url(url)
        check_url(cm_first_url(D0, D1))
        check_url(llama_url("usdt"))

    def test_refuses_dates_outside_window(self):
        with self.assertRaises(ValueError):
            check_window(D0, date(2025, 1, 1))
        with self.assertRaises(ValueError):
            check_window(date(2018, 12, 31), D1)


class Collect(unittest.TestCase):
    def test_cm_pagination_and_drop_after_2024(self):
        page2 = f"https://{CM_HOST}/v4/timeseries/asset-metrics?next=2"
        pages = {
            cm_first_url(D0, D1): _cm_payload([("usdt", D0, 1.0), ("usdc", D0, 2.0)], page2),
            page2: _cm_payload([("usdt", D1, 3.0), ("usdt", date(2025, 1, 1), 9.0)]),
        }
        series, raws = collect_cm(pages.__getitem__, D0, D1)
        self.assertEqual(series["usdt"], {D0: 1.0, D1: 3.0})
        self.assertEqual(series["usdc"], {D0: 2.0})
        self.assertEqual(len(raws), 2)

    def test_cm_refuses_foreign_next_page(self):
        pages = {cm_first_url(D0, D1): _cm_payload([], "https://evil.example/x")}
        with self.assertRaises(ValueError):
            collect_cm(pages.__getitem__, D0, D1)

    def test_llama_parse_and_csv_roundtrip(self):
        s = {D0: 5.0, date(2025, 3, 1): 7.0}
        pages = {llama_url("usdt"): _llama_payload(s), llama_url("usdc"): _llama_payload(s)}
        series, raws = collect_llama(pages.__getitem__, D0, D1)
        self.assertEqual(series["usdt"], {D0: 5.0})
        self.assertEqual(len(raws), 2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            write_series_csv(path, series)
            self.assertEqual(read_series_csv(path), series)


class Gate0(unittest.TestCase):
    def _primary(self, **kw):
        usdt = _series(**kw)
        return {"usdt": usdt, "usdc": _series(base=5e8, **kw),
                "usdt_eth": {d: v * 0.5 for d, v in usdt.items()},
                "usdt_trx": {d: v * 0.4 for d, v in usdt.items()}}

    def test_signal_uses_lag_two_and_28_days(self):
        supply = {D0 + timedelta(days=i): 100.0 + i for i in range(60)}
        t = D0 + timedelta(days=40)
        self.assertAlmostEqual(signal(supply, t), (100 + 38) / (100 + 10) - 1)
        self.assertEqual(state(-0.01), 0)
        self.assertEqual(state(0.0), 1)
        self.assertIsNone(signal(supply, D0 + timedelta(days=5)))

    def test_identical_sources_pass(self):
        p = self._primary(drop=(date(2022, 5, 1), date(2022, 9, 1)))
        s = {"usdt": p["usdt"], "usdc": p["usdc"]}
        g = evaluate(p, s)
        self.assertTrue(g.passed, g.checks)
        self.assertEqual(g.agreement, 1.0)
        self.assertGreater(g.primary_state_changes, 0)

    def test_gaps_jumps_disagreement_and_partial_aggregate_fail(self):
        p = self._primary()
        for d in _days(date(2021, 1, 1), date(2021, 3, 31)):
            p["usdt"].pop(d)
        p["usdc"][date(2023, 6, 1)] *= 3
        p["usdt_trx"] = {d: v * 5 for d, v in p["usdt_trx"].items()}
        s = {"usdt": _series(drop=(date(2020, 1, 1), date(2024, 12, 31))),
             "usdc": _series(base=5e8, drop=(date(2020, 1, 1), date(2024, 12, 31)))}
        checks = evaluate(p, s).checks
        self.assertEqual(checks, {"1_coverage": False, "2_agreement": False,
                                  "3_jumps": False, "4_aggregation": False})

    def test_total_needs_both_assets(self):
        self.assertEqual(total_supply({"usdt": {D0: 1.0}, "usdc": {}}), {})


if __name__ == "__main__":
    unittest.main()
