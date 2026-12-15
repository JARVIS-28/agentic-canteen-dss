import numpy as np
import pandas as pd

from research.simulation.demand_generator import DemandConfig, generate_demand
from research.simulation.evaluation import chronological_forecasts, evaluate_policies
from research.simulation.metrics import mae, rmse, wape, mean_forecast_bias
from research.simulation.policies import apply_risk_guard
from research.simulation.forecasting import context_ridge_fit


def test_same_seed_is_deterministic_and_different_seeds_differ():
    first = generate_demand(DemandConfig(seed=7), 150)
    second = generate_demand(DemandConfig(seed=7), 150)
    other = generate_demand(DemandConfig(seed=8), 150)
    assert first.equals(second)
    assert not first["demand"].equals(other["demand"])


def test_train_test_split_is_chronological():
    frame = generate_demand(DemandConfig(seed=11), 150)
    forecasts = chronological_forecasts(frame, 90)
    assert len(forecasts["moving_average"]) == 60
    assert frame.iloc[:90]["day"].max() == 89
    assert frame.iloc[90]["day"] == 90


def test_future_demand_change_does_not_change_earlier_forecasts():
    first = generate_demand(DemandConfig(seed=12), 150)
    changed = first.copy()
    changed.loc[120:, "demand"] *= 10
    assert np.array_equal(
        chronological_forecasts(first, 90)["moving_average"][:30],
        chronological_forecasts(changed, 90)["moving_average"][:30],
    )


def test_forecasting_metric_definitions():
    actual = np.array([10.0, 20.0, 0.0])
    predicted = np.array([8.0, 24.0, 2.0])
    assert mae(actual, predicted) == 8 / 3
    assert abs(rmse(actual, predicted) - np.sqrt(8)) < 1e-12
    assert wape(actual, predicted) == 8 / 30
    assert mean_forecast_bias(actual, predicted) == 4 / 3


def test_surplus_and_shortage_are_calculated():
    frame = pd.DataFrame({
        "day": range(3),
        "weekday": [0, 1, 2],
        "event": ["none", "none", "none"],
        "event_effect": [0.0, 0.0, 0.0],
        "temperature": [25.0, 25.0, 25.0],
        "rain": [0, 0, 0],
        "shock": [0.0, 0.0, 0.0],
        "demand": [10, 10, 10],
    })
    result = evaluate_policies(frame, 1)["fixed_50"]
    assert result["total_surplus"] >= 0
    assert result["total_shortage"] >= 0
    assert result["service_level"] <= 1.0


def test_policy_quantities_are_nonnegative():
    frame = generate_demand(DemandConfig(seed=15), 150)
    for metrics in evaluate_policies(frame, 90).values():
        assert metrics["mean_daily_surplus"] >= 0
        assert metrics["mean_daily_shortage"] >= 0


def test_liquidity_guard_enforces_threshold():
    quantity, violation = apply_risk_guard(100.0, 500.0, 10.0)
    assert quantity == 40.0
    assert violation


def test_wape_is_undefined_for_zero_actual_demand():
    assert wape(np.array([0.0, 0.0]), np.array([0.0, 0.0])) is None
    assert wape(np.array([0.0, 0.0]), np.array([1.0, 2.0])) is None


def test_wape_handles_mixed_zero_and_nonzero_demand():
    actual = np.array([0.0, 10.0, 0.0])
    predicted = np.array([2.0, 8.0, 1.0])
    assert wape(actual, predicted) == 5 / 10


def test_context_model_fit_does_not_change_with_modified_test_observations():
    frame = generate_demand(DemandConfig(seed=21), 150)
    train = frame.iloc[:90].copy()
    test = frame.iloc[90:].copy()
    model = context_ridge_fit(train)
    baseline = chronological_forecasts(frame, 90)["context_adjusted"]

    changed = frame.copy()
    changed.loc[90:, "demand"] *= 100
    changed_predictions = chronological_forecasts(changed, 90)["context_adjusted"]

    assert np.array_equal(baseline, changed_predictions)


def test_context_model_fit_does_not_change_with_modified_train_observations():
    frame = generate_demand(DemandConfig(seed=22), 150)
    train = frame.iloc[:90].copy()
    changed_train = train.copy()
    changed_train["demand"] *= 100

    model = context_ridge_fit(train)
    changed_model = context_ridge_fit(frame.iloc[:90].assign(demand=changed_train["demand"]))

    assert not np.array_equal(model.coef_, changed_model.coef_)
    assert not np.array_equal(model.intercept_, changed_model.intercept_)
