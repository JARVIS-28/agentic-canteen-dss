"""Shared liquidity limits used by the risk check and its recalculation node."""

import math


def liquidity_limit_for_horizon(horizon_days: int) -> float:
    if horizon_days <= 1:
        return 0.8
    if horizon_days <= 7:
        return 1.5
    return 3.0


def affordable_quantity(cash_on_hand: float, cost_price: float, horizon_days: int) -> int:
    if cost_price <= 0:
        raise ValueError("A positive procurement cost is required for risk recalculation.")

    budget = max(0.0, cash_on_hand) * liquidity_limit_for_horizon(horizon_days)
    return max(0, math.floor(budget / cost_price))
