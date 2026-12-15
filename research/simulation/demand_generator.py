"""Independent synthetic demand generation for reproducible research."""

from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class DemandConfig:
    base_demand: float = 50.0
    weekly_amplitude: float = 0.12
    calendar_effect: float = 0.25
    holiday_effect: float = -0.55
    weather_effect: float = -0.012
    rain_effect: float = -0.18
    noise_sigma: float = 0.10
    shock_probability: float = 0.02
    shock_magnitude: float = 0.45
    seed: int = 2026
    distribution_shift_day: int = -1
    shifted_weekly_amplitude: float = 0.12
    shifted_weather_effect: float = -0.012
    shifted_rain_effect: float = -0.18


def generate_demand(config: DemandConfig, horizon: int) -> pd.DataFrame:
    """Generate demand from observed context and an independent disturbance process."""
    rng = np.random.default_rng(config.seed)
    rows = []
    for day in range(horizon):
        weekday = day % 7
        weekly_amplitude = config.weekly_amplitude
        weather_effect = config.weather_effect
        rain_effect = config.rain_effect
        if config.distribution_shift_day >= 0 and day >= config.distribution_shift_day:
            weekly_amplitude = config.shifted_weekly_amplitude
            weather_effect = config.shifted_weather_effect
            rain_effect = config.shifted_rain_effect

        weekly = 1.0 + weekly_amplitude * (
            1.0 if weekday in (4, 5) else (-0.65 if weekday in (6,) else 0.0)
        )

        event = "none"
        event_effect = 0.0
        roll = rng.random()
        if roll < 0.055:
            event = "holiday"
            event_effect = config.holiday_effect
        elif roll < 0.09:
            event = "exam"
            event_effect = config.calendar_effect
        elif roll < 0.12:
            event = "festival"
            event_effect = config.calendar_effect * 1.4

        rain = bool(rng.random() < (0.18 + 0.08 * np.sin(2 * np.pi * day / 365)))
        temperature = 26.0 + 5.0 * np.sin(2 * np.pi * (day - 100) / 365) + rng.normal(0, 1.8)
        weather = rain * rain_effect + (temperature - 25.0) * weather_effect

        shock = 0.0
        if rng.random() < config.shock_probability:
            shock = rng.choice((-1.0, 1.0)) * config.shock_magnitude

        multiplier = weekly * (1.0 + event_effect) * (1.0 + weather)
        noise = rng.normal(0.0, config.noise_sigma)
        mean_demand = max(1.0, config.base_demand * multiplier * (1.0 + noise + shock))
        demand = int(round(rng.poisson(mean_demand)))
        rows.append({
            "day": day,
            "weekday": weekday,
            "event": event,
            "event_effect": event_effect,
            "temperature": round(float(temperature), 3),
            "rain": int(rain),
            "shock": shock,
            "demand": max(0, demand),
        })
    return pd.DataFrame(rows)
