"""Train the CanteenIQ demand ensemble from daily canteen sales history.

Input CSV columns: date, category, quantity. Category values must use the
canonical names produced by the Trend Agent. Rows are aggregated by date and
category before lag features are constructed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Tuple

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error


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

CATEGORY_TO_ID = {
    "other": 0,
    "Hot Beverage": 1,
    "Cold Beverage": 2,
    "Quick Snack": 3,
    "Main Meal": 4,
    "Instant": 5,
    "Dessert": 6,
}


def build_training_frame(sales: pd.DataFrame) -> pd.DataFrame:
    required = {"date", "category", "quantity"}
    missing = required.difference(sales.columns)
    if missing:
        raise ValueError(f"Training data is missing columns: {', '.join(sorted(missing))}")

    frame = sales.loc[:, ["date", "category", "quantity"]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="raise").dt.normalize()
    frame["category"] = frame["category"].astype(str).str.strip()
    frame["quantity"] = pd.to_numeric(frame["quantity"], errors="raise")
    if (
        frame["quantity"].isna().any()
        or not np.isfinite(frame["quantity"].to_numpy()).all()
        or (frame["quantity"] < 0).any()
    ):
        raise ValueError("Sales quantities must be finite, non-negative numeric values.")

    unknown_categories = sorted(set(frame["category"]) - set(CATEGORY_TO_ID))
    if unknown_categories:
        raise ValueError(
            "Map sales categories to the Trend Agent's canonical category names "
            f"before training: {', '.join(unknown_categories)}"
        )

    frame = (
        frame.groupby(["date", "category"], as_index=False, sort=True)["quantity"]
        .sum()
        .sort_values(["category", "date"])
        .reset_index(drop=True)
    )
    date_range = pd.date_range(frame["date"].min(), frame["date"].max(), freq="D")
    categories = sorted(frame["category"].unique())
    full_index = pd.MultiIndex.from_product(
        [categories, date_range], names=["category", "date"]
    )
    frame = (
        frame.set_index(["category", "date"])
        .reindex(full_index, fill_value=0)
        .reset_index()
        .loc[:, ["date", "category", "quantity"]]
        .sort_values(["category", "date"])
        .reset_index(drop=True)
    )
    grouped = frame.groupby("category", sort=False)["quantity"]
    frame["CategoryEncoded"] = frame["category"].map(CATEGORY_TO_ID)
    frame["DayOfWeek"] = frame["date"].dt.weekday + 1
    frame["IsWeekend"] = (frame["date"].dt.weekday >= 5).astype(int)
    frame["Year"] = frame["date"].dt.year
    frame["Month"] = frame["date"].dt.month
    frame["Day"] = frame["date"].dt.day
    frame["Lag_1"] = grouped.shift(1)
    frame["Lag_7"] = grouped.shift(7)
    frame["Rolling_Mean_7"] = grouped.transform(
        lambda values: values.shift(1).rolling(window=7, min_periods=7).mean()
    )
    return frame.dropna(subset=["Lag_1", "Lag_7", "Rolling_Mean_7"]).reset_index(drop=True)


def split_by_date(frame: pd.DataFrame, test_fraction: float = 0.2) -> Tuple[pd.DataFrame, pd.DataFrame]:
    dates = np.array(sorted(frame["date"].unique()))
    if len(dates) < 2:
        raise ValueError("At least two distinct dates with complete lag history are required.")
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be between zero and one.")

    split_index = max(1, min(len(dates) - 1, int(np.floor(len(dates) * (1 - test_fraction)))))
    validation_start = dates[split_index]
    train = frame.loc[frame["date"] < validation_start].copy()
    validation = frame.loc[frame["date"] >= validation_start].copy()
    if train.empty or validation.empty or train["date"].max() >= validation["date"].min():
        raise ValueError("Chronological split did not produce strictly separated dates.")
    return train, validation


def train(data_path: Path, models_dir: Path) -> Dict[str, float]:
    sales = pd.read_csv(data_path)
    frame = build_training_frame(sales)
    train_frame, validation_frame = split_by_date(frame)
    x_train = train_frame.loc[:, FEATURE_NAMES]
    y_train = train_frame["quantity"]
    x_validation = validation_frame.loc[:, FEATURE_NAMES]
    y_validation = validation_frame["quantity"]

    xgb_model = xgb.XGBRegressor(
        n_estimators=150,
        learning_rate=0.05,
        max_depth=7,
        random_state=42,
        n_jobs=1,
    )
    lgb_model = lgb.LGBMRegressor(
        n_estimators=150,
        learning_rate=0.05,
        max_depth=7,
        random_state=42,
        n_jobs=1,
        verbosity=-1,
    )
    xgb_model.fit(x_train, y_train)
    lgb_model.fit(x_train, y_train)

    validation_prediction = (
        xgb_model.predict(x_validation) + lgb_model.predict(x_validation)
    ) / 2.0
    metrics = {
        "validation_mae": float(mean_absolute_error(y_validation, validation_prediction)),
        "validation_rmse": float(
            np.sqrt(mean_squared_error(y_validation, validation_prediction))
        ),
        "seasonal_naive_mae": float(
            mean_absolute_error(y_validation, validation_frame["Lag_7"])
        ),
        "training_rows": int(len(train_frame)),
        "validation_rows": int(len(validation_frame)),
        "validation_start": validation_frame["date"].min().date().isoformat(),
        "validation_end": validation_frame["date"].max().date().isoformat(),
    }

    models_dir.mkdir(parents=True, exist_ok=True)
    xgb_model.save_model(str(models_dir / "canteen_v2_xgboost.json"))
    lgb_model.booster_.save_model(str(models_dir / "canteen_v2_lightgbm.txt"))
    schema = {
        "schema_version": 1,
        "feature_names": list(FEATURE_NAMES),
        "category_to_id": CATEGORY_TO_ID,
        "training_data": data_path.name,
        "training_max_date": frame["date"].max().date().isoformat(),
        "validation": metrics,
        "confidence_note": "Runtime ensemble agreement is uncalibrated; validation MAE is reported separately.",
    }
    (models_dir / "canteen_v2_schema.json").write_text(
        json.dumps(schema, indent=2), encoding="utf-8"
    )
    (models_dir / "canteen_v2_metrics.json").write_text(
        json.dumps(metrics, indent=2), encoding="utf-8"
    )
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="CSV with date, category, quantity.")
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "models",
    )
    args = parser.parse_args()
    print(json.dumps(train(args.data, args.models_dir), indent=2))


if __name__ == "__main__":
    main()
