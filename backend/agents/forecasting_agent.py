"""
Canteen-MAS — Forecasting Agent (Refined for V2 Model)
"""

import math
import datetime
import os
import json
import logging
from pathlib import Path
import numpy as np
import pandas as pd
import xgboost as xgb
import lightgbm as lgb
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# V2 fusion model artifacts (XGBoost + LightGBM).
# For deployment, the backend bundles these under `backend/models/`.
# You can override with `FORECAST_MODELS_DIR`.
V2_MODEL_FILES = {
    "xgb": "canteen_v2_xgboost.json",
    "lgb": "canteen_v2_lightgbm.txt",
    "schema": "canteen_v2_schema.json",
}

FEATURE_NAMES = (
    "CategoryEncoded",
    "DayOfWeek",
    "IsWeekend",
    "Year",
    "Month",
    "Day",
    "Lag_1",
    "Lag_7",
    "Rolling_Mean_7",
)

ML_CATEGORY_MAP = {
    "other": 0,
    "Hot Beverage": 1,
    "Cold Beverage": 2,
    "Quick Snack": 3,
    "Main Meal": 4,
    "Instant": 5,
    "Dessert": 6,
}

xgb_model = None
lgb_model = None
model_schema = None
model_load_error = "No compatible model schema is installed."


def _has_v2_models(models_dir: Path) -> bool:
    return all((models_dir / filename).exists() for filename in V2_MODEL_FILES.values())


def _resolve_models_dir() -> Path:
    env_dir = os.getenv("FORECAST_MODELS_DIR")
    if env_dir:
        p = Path(env_dir).expanduser()
        if not p.is_absolute():
            # Treat relative paths as relative to the backend package directory
            p = (Path(__file__).resolve().parents[1] / p).resolve()
        if _has_v2_models(p):
            return p

    # Prefer bundled runtime artifacts: backend/models
    bundled = Path(__file__).resolve().parents[1] / "models"
    if _has_v2_models(bundled):
        return bundled

    # Fallback for local dev / research runs: repo-root/ml_research/.../models
    repo_root = Path(__file__).resolve().parents[2]
    research_dir = repo_root / "ml_research" / "canteen_model_research" / "models"
    if _has_v2_models(research_dir):
        return research_dir

    return bundled


def _load_models(models_dir: Path):
    schema_path = models_dir / V2_MODEL_FILES["schema"]
    if not schema_path.is_file():
        raise FileNotFoundError(
            f"Model schema not found at {schema_path}; the bundled models have not "
            "been verified against the request-time feature contract."
        )

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    if schema.get("schema_version") != 1:
        raise ValueError("Unsupported forecasting model schema version.")
    if tuple(schema.get("feature_names", ())) != FEATURE_NAMES:
        raise ValueError("Forecasting model features do not match request-time features.")
    if schema.get("category_to_id") != ML_CATEGORY_MAP:
        raise ValueError("Forecasting model category mapping does not match the application.")

    candidate_xgb = xgb.XGBRegressor()
    candidate_xgb.load_model(str(models_dir / V2_MODEL_FILES["xgb"]))
    candidate_lgb = lgb.Booster(model_file=str(models_dir / V2_MODEL_FILES["lgb"]))
    if candidate_xgb.n_features_in_ != len(FEATURE_NAMES):
        raise ValueError("XGBoost feature count does not match the model schema.")
    if candidate_lgb.num_feature() != len(FEATURE_NAMES):
        raise ValueError("LightGBM feature count does not match the model schema.")

    return candidate_xgb, candidate_lgb, schema


V2_MODELS_DIR = _resolve_models_dir()
try:
    xgb_model, lgb_model, model_schema = _load_models(V2_MODELS_DIR)
    model_load_error = ""
    logger.info("Loaded compatible forecasting models from %s", V2_MODELS_DIR)
except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
    model_load_error = str(exc)
    logger.warning("Forecasting models unavailable: %s", model_load_error)
except Exception:
    model_load_error = "Forecasting model initialization failed; see server logs."
    logger.exception("Forecasting model initialization failed.")


def _build_model_features(
    state: Dict[str, Any],
    forecast_date: datetime.date,
    schema: Dict[str, Any],
) -> tuple[Optional[pd.DataFrame], Optional[str]]:
    recent_sales = state.get("recent_sales")
    if not isinstance(recent_sales, list) or len(recent_sales) < 7:
        return None, "At least seven prior daily sales observations are required."
    if any(
        not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        or value < 0
        for value in recent_sales
    ):
        return None, "Recent sales must contain finite, non-negative quantities."

    semantic_category = state.get("item_category_semantic", "other")
    category_to_id = schema["category_to_id"]
    if semantic_category not in category_to_id:
        return None, f"Category '{semantic_category}' is not present in the model schema."

    values = {
        "CategoryEncoded": category_to_id[semantic_category],
        "DayOfWeek": forecast_date.weekday() + 1,
        "IsWeekend": int(forecast_date.weekday() >= 5),
        "Year": forecast_date.year,
        "Month": forecast_date.month,
        "Day": forecast_date.day,
        "Lag_1": float(recent_sales[-1]),
        "Lag_7": float(recent_sales[-7]),
        "Rolling_Mean_7": float(np.mean(recent_sales[-7:])),
    }
    return pd.DataFrame([[values[name] for name in FEATURE_NAMES]], columns=FEATURE_NAMES), None

def forecasting_agent(state: Dict[str, Any]) -> Dict[str, Any]:
    item = state.get("item_name", "item")
    
    usual = state.get("usual_order_qty", 50)
    is_perishable = state.get("is_perishable", False)
    
    # Costs for optimization
    if is_perishable:
        H, S = 5.0, 1.0
    else:
        H, S = 0.5, 2.0

    current_date_str = state.get("current_date", datetime.date.today().isoformat())
    try:
        dt = datetime.date.fromisoformat(current_date_str)
    except (TypeError, ValueError):
        dt = datetime.date.today()
        
    ml_base_prediction = usual
    confidence = 0.0
    forecast_source = "usual_order_fallback"
    fallback_reason = model_load_error or ""

    if xgb_model is not None and lgb_model is not None and model_schema is not None:
        features, feature_error = _build_model_features(state, dt, model_schema)
        if feature_error:
            fallback_reason = feature_error
        else:
            try:
                xgb_pred = float(xgb_model.predict(features)[0])
                lgb_pred = float(lgb_model.predict(features)[0])
                if not math.isfinite(xgb_pred) or not math.isfinite(lgb_pred):
                    raise ValueError("Model returned a non-finite prediction.")

                model_prediction = (xgb_pred + lgb_pred) / 2.0
                ml_base_prediction = max(0.0, min(model_prediction, usual * 3))
                disagreement = abs(xgb_pred - lgb_pred)
                confidence = max(
                    0.0,
                    min(1.0, 1.0 - disagreement / max(abs(model_prediction), 1.0)),
                )
                forecast_source = "xgboost_lightgbm_ensemble"
                fallback_reason = ""
            except Exception:
                logger.exception("Forecast inference failed for item %s.", item)
                ml_base_prediction = usual
                confidence = 0.0
                fallback_reason = "Model inference failed; usual-order fallback used."

    # ── SETTINGS-AWARE WORKING DAY ADJUSTMENT ──
    # Load canteen operational settings to determine if the forecast date is a working day
    from services.settings_service import fetch_settings
    admin_id = state.get("admin_id") or state.get("user_id", "unknown")
    _settings = fetch_settings(admin_id)
    _settings_working_days = _settings.get("calendar", {}).get("working_days", []) or _settings.get("working_days", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])

    _day_name_full = dt.strftime("%A").lower()
    _day_name_short = dt.strftime("%a").lower()
    _normalized_wd = [d.strip().lower() for d in _settings_working_days]
    is_settings_working_day = (_day_name_full in _normalized_wd or _day_name_short in _normalized_wd)

    # Reduce the expected base demand on configured non-working days; this does
    # not change the ensemble agreement score.
    if not is_settings_working_day:
        ml_base_prediction = ml_base_prediction * 0.1

    # ── BAYESIAN NEWSVENDOR LOGIC (Q*) ──
    # We use 'usual_order_qty' as the Bayesian Prior (mu_n), driven by the ML prediction
    mu_p = ml_base_prediction 
    horizon = state.get("horizon_days", 1)
    
    # Calculate Critical Ratio (z) mapping Service Level
    # Cu: Underage cost (profit loss), Co: Overage cost (waste)
    Cu = S 
    Co = H
    critical_ratio = Cu / (Cu + Co)
    
    # Simple Z-score approximation for Normal Distribution
    if critical_ratio > 0.5:
        z = 0.84 # ~80th percentile
    elif critical_ratio < 0.3:
        z = -0.52 # ~30th percentile
    else:
        z = 0.0 # Neutral

    # ── ADAPTIVE SIGMA LOGIC ──
    # Sigma represents our uncertainty. 
    # High confidence (0.95+) -> Sigma = 5% of mu
    # Low confidence (0.85)   -> Sigma = 15% of mu
    # This ensures we add more "safety buffer" when we are less sure.
    uncertainty_factor = 1.0 - min(0.5, max(0.0, confidence - 0.8))
    sigma_base = 0.05 + (uncertainty_factor * 0.1) # 0.05 to 0.15 range
    
    # Q_base = mu + z * sigma
    # Scale mu and sigma for the requested horizon
    h_scale = max(1, horizon)
    mu_horizon = mu_p * h_scale
    sigma_horizon = (mu_p * sigma_base) * math.sqrt(h_scale)
    predicted_demand = mu_horizon + (z * sigma_horizon)
    
    # Keep daily perishable orders conservative, while allowing a one-week planning view.
    if is_perishable:
        perishable_cap = (
            usual * 1.5
            if horizon <= 1
            else usual * min(7, horizon)
        )
        predicted_demand = min(predicted_demand, perishable_cap)
    
    predicted_demand = round(predicted_demand)
    
    # Audit log follows the paper's Bayesian terminology
    log_entry = {
        "agent": "ForecastingAgent",
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "thought": (
            f"[Forecasting] Item={item}. Horizon={horizon} days. μ_daily={mu_p:.1f}. "
            f"WorkingDay={is_settings_working_day}. Source={forecast_source}. "
            f"Total Prediction for {horizon} days = {predicted_demand} units."
        ),
        "output": {
            "forecast_demand": predicted_demand,
            "confidence": confidence,
            "confidence_type": "uncalibrated_ensemble_agreement" if forecast_source != "usual_order_fallback" else "unavailable",
            "forecast_source": forecast_source,
            "fallback_reason": fallback_reason,
            "horizon": horizon,
            "is_working_day": is_settings_working_day,
        }
    }

    return {
        "forecast_qty_base": predicted_demand,
        "holding_cost": round(H * max(predicted_demand - mu_horizon, 0), 2),
        "stockout_penalty": round(S * max(mu_horizon - predicted_demand, 0), 2),
        "forecast_confidence": round(confidence, 4),
        "forecast_source": forecast_source,
        "forecast_fallback_reason": fallback_reason,
        "is_working_day_settings": is_settings_working_day,
        "agent_thought_log": state.get("agent_thought_log", []) + [log_entry],
    }
