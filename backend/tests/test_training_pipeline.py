import pandas as pd
import pytest

from ml_training.train_canteen_v2 import (
    CATEGORY_TO_ID,
    FEATURE_NAMES,
    build_training_frame,
    split_by_date,
    train,
)
from agents.forecasting_agent import _load_models


def _sales(days=24):
    dates = pd.date_range("2026-01-01", periods=days, freq="D")
    return pd.DataFrame(
        {
            "date": dates,
            "category": ["Hot Beverage"] * days,
            "quantity": list(range(10, 10 + days)),
        }
    )


def test_training_lags_and_rolling_mean_use_prior_days_only():
    frame = build_training_frame(_sales())
    first = frame.iloc[0]

    assert tuple(name for name in FEATURE_NAMES if name not in frame.columns) == ()
    assert first["date"] == pd.Timestamp("2026-01-08")
    assert first["Lag_1"] == 16
    assert first["Lag_7"] == 10
    assert first["Rolling_Mean_7"] == 13
    assert first["CategoryEncoded"] == CATEGORY_TO_ID["Hot Beverage"]


def test_training_data_rejects_unknown_categories():
    sales = _sales()
    sales.loc[0, "category"] = "Unmapped Category"

    with pytest.raises(ValueError, match="canonical category names"):
        build_training_frame(sales)


def test_missing_calendar_dates_are_filled_as_zero_sales():
    sales = _sales()
    sales = sales.loc[sales["date"] != pd.Timestamp("2026-01-08")]
    frame = build_training_frame(sales)
    row = frame.loc[frame["date"] == pd.Timestamp("2026-01-09")].iloc[0]

    assert row["Lag_1"] == 0
    assert row["Lag_7"] == 11


def test_validation_split_is_strictly_chronological():
    frame = build_training_frame(_sales(40))
    train, validation = split_by_date(frame, test_fraction=0.25)

    assert train["date"].max() < validation["date"].min()
    assert set(train["date"]).isdisjoint(set(validation["date"]))


def test_training_writes_runtime_compatible_model_artifacts(tmp_path):
    data_path = tmp_path / "daily_sales.csv"
    models_dir = tmp_path / "models"
    _sales(40).to_csv(data_path, index=False)

    metrics = train(data_path, models_dir)
    xgb_model, lgb_model, schema = _load_models(models_dir)

    assert metrics["training_rows"] > 0
    assert metrics["validation_rows"] > 0
    assert schema["feature_names"] == list(FEATURE_NAMES)
    assert xgb_model.n_features_in_ == len(FEATURE_NAMES)
    assert lgb_model.num_feature() == len(FEATURE_NAMES)
