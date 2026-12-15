"""Fair, information-bounded procurement policies."""

"""Fair, information-bounded procurement policies."""

import numpy as np
import pandas as pd


def fixed_quantity(history: pd.Series, usual_quantity: float = 50.0) -> float:
    return float(usual_quantity)


def moving_average(history: pd.Series, window: int = 7) -> float:
    values = history.tail(window)
    return float(values.mean()) if len(values) else 50.0


def seasonal_naive(history: pd.Series) -> float:
    if len(history) >= 7:
        return float(history.iloc[-7])
    return float(history.mean()) if len(history) else 50.0


def apply_risk_guard(quantity: float, cash_on_hand: float, unit_cost: float) -> tuple[float, bool]:
    quantity = max(0.0, float(quantity))
    cost = quantity * unit_cost
    risk_limit = 0.8 * cash_on_hand
    if cost > risk_limit:
        guarded = 0.0 if unit_cost <= 0 else risk_limit / unit_cost
        return float(np.floor(guarded)), True
    return quantity, False
