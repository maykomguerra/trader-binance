"""TB-017-A: what the declared Spot filters allow for a capital scenario.

  $env:PYTHONPATH = "src"
  python examples/capital_feasibility.py --capital-scenario INITIAL_100 `
    --price BTCUSDT=95000 --price ETHUSDT=3500 --stop-distance 0.09

Prints, per symbol: smallest accepted order, value of one lot step, positions
that fit at the minimum and at the "safe" minimum (still sellable after the stop
distance and costs), the risk-sized entry (2% / stop distance, capped by
--max-position) and the capital below which that entry falls under the minimum.
Prices are inputs typed by the operator. Offline arithmetic only: no data
download, API, credentials or orders.
"""
import argparse
import json
from decimal import Decimal
from pathlib import Path

from trader_binance.capital_scenario import (
    CAPITAL_SCENARIOS, PLANNED_REAL_SCENARIO, get_capital_scenario, order_feasibility,
)
from trader_binance.paper_broker import load_declared_filters

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    p = argparse.ArgumentParser(description="Order feasibility per capital scenario")
    p.add_argument("--capital-scenario", choices=sorted(CAPITAL_SCENARIOS),
                   default=PLANNED_REAL_SCENARIO)
    p.add_argument("--price", action="append", required=True, help="SYMBOL=PRICE")
    p.add_argument("--stop-distance", default="0.09", help="(entry - stop) / entry")
    p.add_argument("--size-cut", default="0", help="drawdown cut already applied")
    p.add_argument("--max-position", default="0.5", help="cap per entry (BTC+ETH group)")
    p.add_argument("--filters", type=Path,
                   default=ROOT / "config" / "binance_spot_filters_declared.json")
    args = p.parse_args()
    try:
        filters = load_declared_filters(args.filters)
        scenario = get_capital_scenario(args.capital_scenario)
        out = {"scenario": scenario.name, "capital_virtual_quote": str(scenario.capital_quote),
               "filters_sha256": filters.file_sha256, "symbols": []}
        for item in args.price:
            symbol, _, price = item.partition("=")
            sf = filters.get(symbol)
            if sf is None:
                raise ValueError(f"{symbol} is not in the filter file")
            out["symbols"].append(order_feasibility(
                sf, Decimal(price), scenario.capital_quote, filters.costs,
                stop_distance_fraction=Decimal(args.stop_distance),
                size_cut_fraction=Decimal(args.size_cut),
                max_position_fraction=Decimal(args.max_position)).payload())
    except (OSError, ValueError, ArithmeticError) as exc:
        p.exit(2, f"BLOCKED: {exc}\n")
    print(json.dumps(out, indent=2))
    print("OFFLINE ARITHMETIC; NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
