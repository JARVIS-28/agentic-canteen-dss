"""Minimal chronological demand forecast baselines."""

from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge


def moving_average(history: pd.Series, window: int = 7) -> float:
    values = history.tail(window)
    return float(values.mean()) if len(values) else 0.0


def seasonal_naive(history: pd.Series, day: int | None = None) -> float:
    if len(history) >= 7:
        return float(history.iloc[-7])
    return float(history.mean()) if len(history) else 0.0


def context_ridge_fit(train: pd.DataFrame, ablation: str = "full") -> Ridge:
    features = context_features(train, ablation)
    model = Ridge(alpha=1.0)
    model.fit(features, train["demand"].to_numpy())
    return model


def context_features(frame: pd.DataFrame, ablation: str = "full") -> np.ndarray:
    event = pd.get_dummies(frame["event"], dtype=float)
    event_names = ["exam", "festival", "holiday", "none"]
    event_values = np.column_stack([
        event[name].to_numpy() if name in event else np.zeros(len(frame))
        for name in event_names
    ])
    columns = [np.ones(len(frame)), frame["weekday"].to_numpy()]
    if ablation != "no_weather":
        columns.extend([frame["temperature"].to_numpy(), frame["rain"].to_numpy()])
    if ablation != "no_calendar":
        columns.append(event_values)
    return np.column_stack(columns)


def context_ridge_predict(model: Ridge, frame: pd.DataFrame) -> np.ndarray:
    return np.maximum(0.0, model.predict(context_features(frame)))
