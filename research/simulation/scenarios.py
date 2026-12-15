"""Stored scenario assumptions for the isolated research benchmark."""

import json
from pathlib import Path
from typing import Dict

from .demand_generator import DemandConfig


def scenario_configs() -> Dict[str, DemandConfig]:
    return {
        "normal": DemandConfig(seed=2026),
        "high_variability": DemandConfig(
            seed=2026, noise_sigma=0.22, shock_probability=0.04, shock_magnitude=0.65
        ),
        "adverse_weather_calendar": DemandConfig(
            seed=2026, weather_effect=-0.020, rain_effect=-0.28,
            holiday_effect=-0.70, calendar_effect=0.38
        ),
        "distribution_shift": DemandConfig(
            seed=2026, weekly_amplitude=0.12, weather_effect=-0.012,
            rain_effect=-0.18, calendar_effect=0.25,
            distribution_shift_day=90, shifted_weekly_amplitude=0.30,
            shifted_weather_effect=-0.030, shifted_rain_effect=-0.35
        ),
        "unpredictable_shocks": DemandConfig(
            seed=2026, noise_sigma=0.18, shock_probability=0.12, shock_magnitude=0.80
        ),
    }


def save_configuration(path: Path) -> None:
    configs = {}
    for name, config in scenario_configs().items():
        configs[name] = config.__dict__
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(configs, indent=2), encoding="utf-8")
