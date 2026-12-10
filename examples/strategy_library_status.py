"""TB-006-A: print the strategy registry and verify the research-trial ledger.

Offline only. Usage: python examples/strategy_library_status.py [--ledger PATH]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from trader_binance.research_ledger import count_variants, read_trials
from trader_binance.strategy_library import REGISTRY

DEFAULT = Path(__file__).resolve().parents[1] / "docs/research/ledger/TB-RESEARCH-TRIALS.jsonl"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DEFAULT)
    args = parser.parse_args()
    for entry in REGISTRY:
        variants = ", ".join(v.variant_id for v in entry.registered_variants)
        print(f"{entry.family}: {entry.status.value} [{variants}]")
    records = read_trials(args.ledger)  # raises on a broken hash chain
    print(f"Ledger OK: {len(records)} records, {count_variants(records)} distinct variants tried")
    print("NO TRADING AUTHORIZATION; offline research registry only")


if __name__ == "__main__":
    main()
