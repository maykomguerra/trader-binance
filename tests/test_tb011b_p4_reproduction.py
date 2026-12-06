"""TB-011-B: the P4 study (TB-006-F) rebuilt on the financial ledger must
reproduce, digit for digit, what the private P4 portfolio produced.

The fingerprints below were recorded with `develop@845ca9d` (the private
`_Portfolio` in xs_momentum.py) BEFORE the ledger existed, on synthetic data
only. They cover the full study report (gates, sums, Sharpe, DSR, PBO, stress)
and, per segment, every equity mark, fill, rejection and risk-audit head.
The real-data reproduction is examples/reproduce_xs_momentum_with_ledger.py.
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal as D
import hashlib
import json
import unittest

from trader_binance.risk_engine import RiskPolicy, audit_lines
from trader_binance.xs_momentum import (
    COSTS, STRESS, VARIANTS, MarketPanel, XsVariant, plan_segments, run_xs_momentum_study,
    simulate_segment,
)

from test_xs_momentum import ZERO_COST, _bars, _end, _panel


def _segment_digest(run) -> str:
    payload = {
        "equity": [[d.isoformat(), str(v)] for d, v in run.equity],
        "fills": [[f.day.isoformat(), f.symbol, f.side, str(f.quantity), str(f.price),
                   str(f.fee), f.reason, f.forced_no_bar] for f in run.fills],
        "rejected": sorted(run.rejected.items()),
        "reduced": run.reduced_by_risk,
        "audit": list(audit_lines(tuple(run.risk_decisions))),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def segments_fingerprint(panel: MarketPanel, segments, strategies, policy=None) -> str:
    h = hashlib.sha256()
    for a, b in segments:
        for costs in (COSTS, ZERO_COST) + tuple(c for _, c in STRESS):
            for s in strategies:
                h.update(_segment_digest(simulate_segment(panel, a, b, costs, s, policy))
                         .encode())
    return h.hexdigest()


def study_fingerprint(panel: MarketPanel) -> str:
    segs = plan_segments(panel, _end(panel))
    prior = frozenset({("tsmom", f"v{i}") for i in range(22)})
    report, audits = run_xs_momentum_study(panel, prior_variant_keys=prior, segments=segs)
    heads = {k: hashlib.sha256(audit_lines(v)[-1].encode()).hexdigest() if v else None
             for k, v in audits.items()}
    blob = json.dumps({"report": report, "heads": heads}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _delisting_panel() -> tuple[MarketPanel, object]:
    days = 400
    series = {"BTCUSDT": _bars(days, 0.0, seed=5, volume=9e9)}
    for k in range(22):
        series[f"C{k:02d}USDT"] = _bars(days, -0.003, seed=k, volume=1e6)
    series["WINUSDT"] = _bars(days, 0.01, seed=50, volume=2e6, noise=0.0)[:300]
    last = series["WINUSDT"][-1].day
    start = last - timedelta(days=last.weekday()) - timedelta(days=14)
    return MarketPanel(series), ((start, start + timedelta(days=28)),)


def _volatile_panel() -> MarketPanel:
    """Altcoin-like noise: the risk engine reduces most entries and refuses many
    (below the exchange minimum, monthly lock), as in the real P4 run."""
    series = {"BTCUSDT": _bars(520, 0.001, seed=99, volume=9e9, noise=0.06)}
    for k in range(26):
        series[f"V{k:02d}USDT"] = _bars(520, (k - 13) / 1500, seed=100 + k,
                                        volume=1e6 * (k + 1), noise=0.12 + 0.01 * (k % 5))
    return MarketPanel(series)


GOLDEN = {
    "study": "31caf8d1fe85ff9f025fbfd93c9bf8bef55b5c1c102e70907371bfe3cfd55813",
    "segments": "87ea88b2bb8d5d1ad3b8180dab74883be6afe0667d61ada68e289ad18a66aa0d",
    "volatile_study": "e8fd56f425e15b69e16c091f85a72eb639a94319531abe14e25901e6f0d5b79b",
    "volatile_segments": "e6d8c06d2e686839dfbe818f8f044e1f289a46c3b53a8200870ab272fdad5214",
    "delisting": "c718c0c5aacd071154886ea9c431ce336a19cea6015e6781daf0f4d06d18b35d",
}
ALL = ("BTC_BUY_HOLD", "EQUAL_WEIGHT_UNIVERSE") + VARIANTS


class P4ReproductionTests(unittest.TestCase):
    maxDiff = None

    def test_study_report_is_identical(self):
        self.assertEqual(study_fingerprint(_panel(days=600)), GOLDEN["study"])

    def test_every_segment_mark_fill_and_audit_is_identical(self):
        panel = _panel(n=30, days=520)
        segs = plan_segments(panel, _end(panel))
        self.assertEqual(segments_fingerprint(panel, segs, ALL), GOLDEN["segments"])

    def test_volatile_study_with_risk_refusals_is_identical(self):
        panel = _volatile_panel()
        self.assertEqual(study_fingerprint(panel), GOLDEN["volatile_study"])
        segs = plan_segments(panel, _end(panel))
        self.assertEqual(segments_fingerprint(panel, segs, ALL), GOLDEN["volatile_segments"])

    def test_forced_exit_path_is_identical(self):
        panel, segs = _delisting_panel()
        policy = RiskPolicy(risk_per_trade_fraction=D("0.06"))
        self.assertEqual(segments_fingerprint(panel, segs, (XsVariant(7, 1), XsVariant(7, 3)),
                                              policy), GOLDEN["delisting"])


if __name__ == "__main__":
    unittest.main()
