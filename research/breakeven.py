"""Cost breakeven of a finished run, price only vs price + funding (D-047).

Report only, no gate. First order on the run's own P&L decomposition (the
`decomposition` dict of research/tb_res003/carry.py, also stored in the C1
JSON report): costs = fees + slippage at the run's cost level, and scaling
every cost component by k changes P&L by (k - 1) * costs. Ignored: the
second-order effect of a smaller equity on later position sizes. Idea from
"Machine Learning for Trading", 3rd ed., ch. 18 (Stefan Jansen); no code
copied.

For each source, `k_zero` is the cost multiplier at which total P&L is zero
and `k_target` the one at which the annualized return equals the target.
k < 1 means the gross result does not pay even the run's own costs; a
negative k means the gross result is already a loss.
"""
from __future__ import annotations


def breakeven_from_decomposition(dec: dict, equity0: float, days: int,
                                 target_annual: float = 0.04) -> dict:
    if equity0 <= 0 or days < 1:
        raise ValueError("equity0 > 0 and days >= 1 required")
    costs = float(dec["spot_fees"] + dec["perp_fees"] + dec["slippage"])
    price_only = float(dec["basis_and_price_residual"] - dec["liquidation_loss"])
    with_funding = price_only + float(dec["funding_net"])
    target_pnl = equity0 * ((1 + target_annual) ** (days / 365.0) - 1)

    def k(gross: float, goal: float) -> float | None:
        return (gross - goal) / costs if costs > 0 else None

    return {
        "method": "first_order_on_decomposition",
        "costs_usdt": costs,
        "gross_price_only_usdt": price_only,
        "gross_price_plus_funding_usdt": with_funding,
        "funding_net_usdt": float(dec["funding_net"]),
        "identity_error_usdt": with_funding - costs - float(dec["total_pnl"]),
        "target_annual": target_annual,
        "price_only": {"k_zero": k(price_only, 0.0), "k_target": k(price_only, target_pnl)},
        "price_plus_funding": {"k_zero": k(with_funding, 0.0),
                               "k_target": k(with_funding, target_pnl)},
    }
