"""TB-017-A: reusable capital scenarios and an order-feasibility calculator.

The Owner's planned first real capital moved from ~USD 200 to ~USD 100 (planning
only; nothing is authorized). This module names the capital levels the offline
tools use, so tests and studies say which scenario they ran instead of
repeating loose numbers, and answers, from the declared Spot filters alone:

- the smallest order the exchange accepts (minNotional / minQty, rounded UP
  to the lot step, as the exchange would need);
- how much one lot step is worth (the exposure lost by FLOORING a quantity);
- how many positions fit at that minimum;
- the "safe" minimum buy: one that can still be SOLD after an adverse move of
  the stop distance plus costs (below minNotional a remainder becomes dust);
- the capital floor below which a risk-sized entry (risk fraction / stop
  distance, after drawdown cuts) falls under the exchange minimum.

Pure arithmetic on `Decimal`; no data, no network, no orders. It does not change
the risk engine, the broker or any pre-registered run: the forward paper run
(TB-016-A) keeps its own capital.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from types import MappingProxyType
from typing import Mapping

from .offline_backtest import CostAssumptions
from .paper_broker import SymbolFilters

_ZERO = Decimal(0)
_ONE = Decimal(1)
_BPS = Decimal(10000)
_PRECISION = 34


@dataclass(frozen=True, slots=True)
class CapitalScenario:
    """A named amount of VIRTUAL quote capital (USDT) for offline runs."""

    name: str
    capital_quote: Decimal
    purpose: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("scenario name required")
        if not isinstance(self.capital_quote, Decimal) or not self.capital_quote.is_finite() \
                or self.capital_quote <= 0:
            raise ValueError("capital_quote must be a positive finite Decimal")


CAPITAL_SCENARIOS: Mapping[str, CapitalScenario] = MappingProxyType({
    s.name: s for s in (
        CapitalScenario("LAB_10000", Decimal("10000"),
                        "laboratory default (D-037); rounding is negligible"),
        CapitalScenario("PLANNED_200", Decimal("200"),
                        "earlier planned first real capital (D-037 verification)"),
        CapitalScenario("INITIAL_100", Decimal("100"),
                        "current planned first real capital, Owner 2026-12-10; "
                        "planning only, no operation authorized"),
    )})

# The scenario studies should use when they mean "the planned real account".
PLANNED_REAL_SCENARIO = "INITIAL_100"


def get_capital_scenario(name: str) -> CapitalScenario:
    try:
        return CAPITAL_SCENARIOS[name]
    except KeyError:
        raise ValueError(f"unknown capital scenario {name!r}; "
                         f"known: {sorted(CAPITAL_SCENARIOS)}") from None


def _ceil(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_CEILING) * step


def _positive(value: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise ValueError(f"{name} must be a positive finite Decimal")
    return value


def _fraction(value: Decimal, name: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite() or not 0 <= value < 1:
        raise ValueError(f"{name} must be a Decimal in [0, 1)")
    return value


@dataclass(frozen=True, slots=True)
class OrderFeasibility:
    symbol: str
    price: Decimal
    capital_quote: Decimal
    min_order_quantity: Decimal
    min_order_quote: Decimal
    step_value_quote: Decimal
    step_fraction_of_min_order: Decimal
    max_positions_at_minimum: int
    safe_min_order_quote: Decimal
    max_positions_at_safe_minimum: int
    risk_entry_quote: Decimal
    risk_entry_feasible: bool
    min_capital_for_risk_entry: Decimal
    round_trip_cost_quote_at_safe_minimum: Decimal

    def payload(self) -> dict[str, object]:
        return {k: (str(v) if isinstance(v, Decimal) else v)
                for k, v in ((f, getattr(self, f)) for f in self.__slots__)}


def order_feasibility(filters: SymbolFilters, price: Decimal, capital_quote: Decimal,
                      costs: CostAssumptions, *, stop_distance_fraction: Decimal,
                      risk_per_trade_fraction: Decimal = Decimal("0.02"),
                      size_cut_fraction: Decimal = _ZERO,
                      max_position_fraction: Decimal = _ONE) -> OrderFeasibility:
    """What the declared filters allow for one MARKET buy at `price`.

    `stop_distance_fraction` is (entry - stop) / entry, e.g. 2 x ATR / close.
    `size_cut_fraction` is the drawdown cut already applied by the risk engine
    (0.2 per -10% of drawdown by default). `max_position_fraction` caps the
    entry (e.g. 0.5 for the BTC+ETH group). Uses the same minimums the risk
    engine and the broker use (`SymbolFilters.to_risk_rules`).
    """
    _positive(price, "price")
    _positive(capital_quote, "capital_quote")
    _fraction(stop_distance_fraction, "stop_distance_fraction")
    if stop_distance_fraction == 0:
        raise ValueError("stop_distance_fraction must be > 0")
    _fraction(size_cut_fraction, "size_cut_fraction")
    _positive(risk_per_trade_fraction, "risk_per_trade_fraction")
    _positive(max_position_fraction, "max_position_fraction")
    rules = filters.to_risk_rules()
    step = rules.quantity_step
    with localcontext() as ctx:
        ctx.prec = _PRECISION
        cost = (costs.taker_fee_bps + costs.slippage_bps) / _BPS
        qty = _ceil(max(rules.min_quantity, rules.min_notional_quote / price), step)
        if qty <= 0:
            qty = step
        min_quote = qty * price
        step_quote = step * price
        # Sellable after the stop distance and the sell costs: value >= minNotional.
        safe_qty = _ceil(max(qty, rules.min_notional_quote
                             / (price * (1 - stop_distance_fraction) * (1 - cost))), step)
        safe_quote = safe_qty * price
        buy_cost = 1 + cost
        fits_min = int((capital_quote / (min_quote * buy_cost)).to_integral_value(ROUND_FLOOR))
        fits_safe = int((capital_quote / (safe_quote * buy_cost)).to_integral_value(ROUND_FLOOR))
        risk_fraction = risk_per_trade_fraction * (1 - size_cut_fraction)
        wanted = capital_quote * min(max_position_fraction,
                                     risk_fraction / stop_distance_fraction)
        risk_qty = (wanted / price / step).to_integral_value(ROUND_FLOOR) * step
        risk_quote = risk_qty * price
        feasible = risk_qty >= rules.min_quantity and risk_quote >= rules.min_notional_quote \
            and risk_qty > 0
        per_capital = min(max_position_fraction, risk_fraction / stop_distance_fraction)
        floor_capital = +(min_quote / per_capital) if risk_fraction > 0 else Decimal("Infinity")
        round_trip = +(safe_quote * cost * 2)
    return OrderFeasibility(
        filters.symbol, price, capital_quote, qty, +min_quote, +step_quote,
        +(step_quote / min_quote), fits_min, +safe_quote, fits_safe, +risk_quote, feasible,
        floor_capital, round_trip)
