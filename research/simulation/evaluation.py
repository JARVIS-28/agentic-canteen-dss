"""Chronological forecasting and inventory-policy evaluation."""

from typing import Dict

import numpy as np
import pandas as pd

from .forecasting import (
    context_ridge_fit,
    context_features,
    moving_average,
    seasonal_naive,
)
from .metrics import mae, mean_forecast_bias, rmse, wape
from .policies import apply_risk_guard


def chronological_forecasts(frame: pd.DataFrame, train_days: int) -> Dict[str, np.ndarray]:
    train = frame.iloc[:train_days].copy()
    test = frame.iloc[train_days:].copy()
    forecasts = {"moving_average": [], "seasonal_naive": []}
    for ablation in ("full", "no_calendar", "no_weather"):
        context_model = context_ridge_fit(train, ablation)
        forecasts["context_" + ablation] = np.maximum(
            0.0, context_model.predict(context_features(test, ablation))
        )
    context_predictions = forecasts["context_full"]

    history = train["demand"].copy()
    for day, row in test.iterrows():
        forecasts["moving_average"].append(moving_average(history))
        forecasts["seasonal_naive"].append(seasonal_naive(history))
        history = pd.concat([history, pd.Series([int(row["demand"])])], ignore_index=True)

    forecasts["fixed_50"] = np.full(len(test), 50.0)
    forecasts["context_adjusted"] = context_predictions
    return forecasts


def forecasting_metrics(actual: np.ndarray, forecasts: Dict[str, np.ndarray]) -> pd.DataFrame:
    rows = []
    for name, predicted in forecasts.items():
        rows.append({
            "method": name,
            "mae": mae(actual, predicted),
            "rmse": rmse(actual, predicted),
            "wape": wape(actual, predicted),
            "mean_forecast_bias": mean_forecast_bias(actual, predicted),
        })
    return pd.DataFrame(rows)


def evaluate_policies(
    frame: pd.DataFrame,
    train_days: int,
    cash_on_hand: float = 5000.0,
    unit_cost: float = 1.0,
    ablation: str = "full",
    risk_guard: bool = True,
) -> Dict[str, Dict[str, float]]:
    test = frame.iloc[train_days:].copy()
    forecasts = chronological_forecasts(frame, train_days)

    policies = {
        "fixed_50": forecasts["fixed_50"],
        "moving_average_7": forecasts["moving_average"],
        "seasonal_naive_7": forecasts["seasonal_naive"],
        "context_adjusted": forecasts["context_adjusted"],
    }

    if ablation == "without_calendar":
        policies["context_adjusted"] = forecasts["context_no_calendar"]
    elif ablation == "without_weather":
        policies["context_adjusted"] = forecasts["context_no_weather"]

    results = {}
    for name, quantities in policies.items():
        stock = 0
        surplus = shortage = 0.0
        expenditure = 0.0
        liquidity_violations = 0
        previous = None
        stability_total = stability_count = 0

        for demand, quantity in zip(test["demand"].to_numpy(), quantities):
            quantity = float(max(0.0, quantity))
            use_risk = risk_guard
            if use_risk:
                quantity, violation = apply_risk_guard(quantity, cash_on_hand, unit_cost)
                liquidity_violations += int(violation)

            if previous is not None:
                stability_total += abs(quantity - previous)
                stability_count += 1
            previous = quantity

            supply = stock + quantity
            sales = min(supply, demand)
            stock = supply - sales
            surplus += max(stock, 0.0)
            shortage += max(demand - supply, 0.0)
            expenditure += quantity * unit_cost

        total_demand = float(test["demand"].sum())
        shortage_total = float(shortage)
        supply_total = float(total_demand - shortage_total)
        results[name] = {
            "total_surplus": float(surplus),
            "total_shortage": shortage_total,
            "mean_daily_surplus": float(surplus / len(test)),
            "mean_daily_shortage": float(shortage_total / len(test)),
            "service_level": float(supply_total / total_demand) if total_demand > 0 else 0.0,
            "procurement_expenditure": float(expenditure),
            "liquidity_constraint_violations": float(liquidity_violations),
            "recommendation_stability_mae": (
                float(stability_total / stability_count) if stability_count else 0.0
            ),
        }
    return results
