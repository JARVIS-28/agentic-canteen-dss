import datetime
import sys
from types import ModuleType
from unittest.mock import patch

import numpy as np

from agents import forecasting_agent as forecasting_module


WORKING_SETTINGS = {
    "open_time": "08:00",
    "close_time": "17:00",
    "calendar": {"working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]},
}


def _settings_module():
    module = ModuleType("services.settings_service")
    module.fetch_settings = lambda _admin_id: WORKING_SETTINGS
    return module


def test_model_features_use_only_supplied_prior_sales():
    state = {
        "item_category_semantic": "Hot Beverage",
        "recent_sales": [10, 11, 12, 13, 14, 15, 16],
    }

    features, error = forecasting_module._build_model_features(
        state,
        datetime.date(2026, 12, 8),
        {
            "feature_names": list(forecasting_module.FEATURE_NAMES),
            "category_to_id": forecasting_module.ML_CATEGORY_MAP,
        },
    )

    assert error is None
    assert features is not None
    assert list(features.columns) == list(forecasting_module.FEATURE_NAMES)
    assert features.iloc[0]["Lag_1"] == 16
    assert features.iloc[0]["Lag_7"] == 10
    assert features.iloc[0]["Rolling_Mean_7"] == 13
    assert features.iloc[0]["DayOfWeek"] == 2
    assert features.iloc[0]["CategoryEncoded"] == 1


def test_model_features_require_seven_prior_observations():
    features, error = forecasting_module._build_model_features(
        {"recent_sales": [10] * 6, "item_category_semantic": "other"},
        datetime.date(2026, 12, 8),
        {
            "feature_names": list(forecasting_module.FEATURE_NAMES),
            "category_to_id": forecasting_module.ML_CATEGORY_MAP,
        },
    )

    assert features is None
    assert error == "At least seven prior daily sales observations are required."


def test_legacy_model_without_schema_is_not_loaded(tmp_path):
    try:
        forecasting_module._load_models(tmp_path)
    except FileNotFoundError as exc:
        assert "Model schema not found" in str(exc)
    else:
        raise AssertionError("A model without a feature schema must not be loaded.")


def test_forecast_uses_explicit_fallback_without_history():
    with (
        patch.object(forecasting_module, "xgb_model", None),
        patch.object(forecasting_module, "lgb_model", None),
        patch.object(forecasting_module, "model_schema", None),
        patch.object(forecasting_module, "model_load_error", "No compatible model schema is installed."),
        patch.dict(sys.modules, {"services.settings_service": _settings_module()}),
    ):
        result = forecasting_module.forecasting_agent(
            {
                "item_name": "Coffee",
                "item_category_semantic": "Hot Beverage",
                "usual_order_qty": 50,
                "is_perishable": False,
                "current_date": "2026-12-06",
                "horizon_days": 1,
                "trend_modifier": 1.2,
                "signal_confidence": 0.95,
            }
        )

    assert result["forecast_source"] == "usual_order_fallback"
    assert result["forecast_confidence"] == 0.0
    assert result["forecast_fallback_reason"] == "No compatible model schema is installed."


def test_forecast_model_inference_receives_contract_features():
    class FakeXGBoost:
        def predict(self, features):
            assert list(features.columns) == list(forecasting_module.FEATURE_NAMES)
            assert features.iloc[0]["Lag_1"] == 16
            return np.array([20.0])

    class FakeLightGBM:
        def predict(self, features):
            assert list(features.columns) == list(forecasting_module.FEATURE_NAMES)
            return np.array([24.0])

    schema = {
        "feature_names": list(forecasting_module.FEATURE_NAMES),
        "category_to_id": forecasting_module.ML_CATEGORY_MAP,
    }
    with (
        patch.object(forecasting_module, "xgb_model", FakeXGBoost()),
        patch.object(forecasting_module, "lgb_model", FakeLightGBM()),
        patch.object(forecasting_module, "model_schema", schema),
        patch.object(forecasting_module, "model_load_error", ""),
        patch.dict(sys.modules, {"services.settings_service": _settings_module()}),
    ):
        result = forecasting_module.forecasting_agent(
            {
                "item_name": "Coffee",
                "item_category_semantic": "Hot Beverage",
                "recent_sales": [10, 11, 12, 13, 14, 15, 16],
                "usual_order_qty": 50,
                "is_perishable": False,
                "current_date": "2026-12-08",
                "horizon_days": 1,
                "trend_modifier": 1.0,
            }
        )

    assert result["forecast_source"] == "xgboost_lightgbm_ensemble"
    assert result["forecast_confidence"] == 0.8182
    assert result["forecast_fallback_reason"] == ""
