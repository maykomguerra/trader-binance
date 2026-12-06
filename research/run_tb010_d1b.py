"""TB-010-D: run the pre-registered D1b study (D1 signal, low-turnover portfolio).

Same data, model, walk-forward, costs and gates as D1; only the portfolio
construction changes (hold band and optional volatility target). Grid fixed in
docs/research/TB-010-D-D1B-PREREGISTRATION.md.

  $env:PYTHONPATH = "src;."
  python research/run_tb010_d1b.py --data-dir C:\\TraderBinanceData\\tb010 `
    --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
    --out C:\\TraderBinanceData\\reports\\tb010-d1b.json
"""
from research.run_tb010_d1 import run_study

FAMILY = "tb010_d1b_ridge_xs_lowturnover"
STUDY = "TB-010-D"
HORIZON = 24


def variants():
    for k in (3, 5):
        for band in (2, 3):
            for vt in (0.0, 0.6):
                yield (f"h24_k{k}_band{band * k}_{'vt60' if vt else 'novt'}", HORIZON,
                       {"top_k": k, "buffer": band * k, "vol_target": vt},
                       (("horizon_h", "24"), ("top_k", str(k)), ("hold_band", str(band * k)),
                        ("vol_target", str(vt)), ("model", "ridge_a10")))


if __name__ == "__main__":
    raise SystemExit(run_study(FAMILY, STUDY, list(variants()), __doc__))
