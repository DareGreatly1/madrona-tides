"""Madrona Beach actual-tide estimate.

Coefficients live in config.json. This module only applies them.

Westerly component
------------------
Wind direction is meteorological: the direction the wind comes FROM,
degrees clockwise from north. The eastward component of the wind
(positive when the air is moving toward the east, which is a westerly
wind) is

    u_east = -speed_mph * sin(direction)

The adjustment uses only the from-the-west part, max(0, u_east).
Wind from the south, east, or southeast adds nothing and is not
subtracted. Madrona Beach faces west onto Saratoga Passage, so a
westerly wind is the one that piles water onto the beach.

Sustained speed is used. Gusts are recorded and shown, not added.
A due-west wind counts in full: 10 mph from the west adds
``inches_per_10_mph`` inches (4 inches with the original coefficients).
A southwest wind counts only its west-east component.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]


def load_config(path: Path | None = None) -> dict:
    with (path or CONFIG_PATH).open(encoding="utf-8") as fh:
        return json.load(fh)


def compass(direction_deg: float | None) -> str:
    if direction_deg is None:
        return ""
    index = int((direction_deg % 360.0) / 22.5 + 0.5) % 16
    return COMPASS_16[index]


def degrees_from_compass(label: str | None) -> float | None:
    """Meteorological degrees for a 16-point compass label such as WNW."""
    if not label:
        return None
    key = label.strip().upper()
    if key not in COMPASS_16:
        return None
    return COMPASS_16.index(key) * 22.5


def westerly_component_mph(speed_mph: float, direction_from_deg: float) -> float:
    """How many mph of the wind is coming from the west."""
    radians = math.radians(direction_from_deg % 360.0)
    eastward = -speed_mph * math.sin(radians)
    return max(0.0, eastward)


def pressure_adjustment_inches(pressure_mb: float, cfg: dict) -> float:
    """Inches of water added when sea-level pressure is below the reference.

    Equivalent to the owner's ((mb - 1013.21) * -0.3937). High pressure
    returns a negative number and lowers the estimate.
    """
    reference = cfg["pressure"]["reference_mb"]
    per_mb = cfg["pressure"]["inches_per_mb"]
    return (reference - pressure_mb) * per_mb


def wind_adjustment_inches(speed_mph: float, direction_from_deg: float, cfg: dict) -> tuple[float, float]:
    """Return (westerly_mph, inches of water)."""
    westerly = westerly_component_mph(speed_mph, direction_from_deg)
    inches = (westerly / 10.0) * cfg["wind"]["inches_per_10_mph"]
    return westerly, inches


def river_adjustment_inches(gauge_ft: float, cfg: dict) -> tuple[float, float]:
    """Return (feet above the baseline, inches of water). Below the baseline, both are 0."""
    baseline = cfg["river"]["baseline_ft"]
    per_foot = cfg["river"]["inches_per_foot_above_baseline"]
    above = max(0.0, gauge_ft - baseline)
    return above, above * per_foot


def inverse_barometer_ft(pressure_mb: float, reference_mb: float = 1013.21, ft_per_mb: float = 0.0328) -> float:
    """Feet of water from low pressure. Positive when pressure is below the reference."""
    return (reference_mb - pressure_mb) * ft_per_mb


def blend_surge(
    when: datetime,
    observed_time: datetime | None,
    observed_non_ib_ft: float | None,
    forecast_non_ib_ft: float | None,
    decay_hours: float = 24,
) -> float:
    """Move from the measured non-IB surge to the forecast non-IB surge.

    The change is linear over ``decay_hours`` after ``observed_time``.
    A tide at or before that time keeps the measured surge. A tide
    ``decay_hours`` later uses only the forecast. A missing piece is 0,
    except when there is no measurement at all: then the forecast is
    used for every hour.
    """
    forecast = 0.0 if forecast_non_ib_ft is None else forecast_non_ib_ft
    if observed_non_ib_ft is None or observed_time is None:
        return forecast
    if decay_hours <= 0:
        return forecast
    elapsed_hours = (when - observed_time).total_seconds() / 3600.0
    if elapsed_hours <= 0:
        return observed_non_ib_ft
    if elapsed_hours >= decay_hours:
        return forecast
    weight = elapsed_hours / decay_hours
    return observed_non_ib_ft * (1.0 - weight) + forecast * weight


def lagoon_high_time(open_water_high: datetime, cfg: dict) -> datetime:
    """Lagoon peak: the Coupeville high plus lagoon_lag_minutes."""
    minutes = int(cfg.get("lagoon_lag_minutes") or 0)
    return open_water_high + timedelta(minutes=minutes)


def input_evaluation_time(open_water_high: datetime, cfg: dict) -> datetime:
    """Clock used for pressure, wind, river, and ETSS surge.

    The astronomical NOAA tide stays the Coupeville high. When
    evaluate_inputs_at is lagoon_high_time, those other inputs are read
    at the lagoon peak instead of the open-water high.
    """
    mode = str(cfg.get("evaluate_inputs_at") or "open_water_high")
    if mode == "lagoon_high_time":
        return lagoon_high_time(open_water_high, cfg)
    return open_water_high


def height_offset_ft(cfg: dict) -> float:
    """Calibration added to the live predicted actual height."""
    raw = cfg.get("height_offset_ft", 0.0)
    if raw in (None, ""):
        return 0.0
    return float(raw)


def predicted_actual_ft(
    tide_ft: float,
    pressure_in: float,
    wind_in: float,
    river_in: float,
    surge_ft: float = 0.0,
    offset_ft: float = 0.0,
) -> float:
    return tide_ft + (pressure_in + wind_in + river_in) / 12.0 + surge_ft + offset_ft


def feet_per_step(cfg: dict) -> float:
    return cfg["pilings"]["inches_between_steps"] / 12.0


def steps_showing(height_ft: float, cfg: dict) -> float:
    """Estimated piling steps still above the water.

    The lowest of 10 steps is about a 10.4 ft tide, and the steps are about
    a foot apart, so an 11.4 ft tide leaves 9 steps showing and a 15.4 ft tide
    leaves 5. Values above the step count mean the water is still below
    the lowest step. Negative values mean the water is above the top step.
    """
    lowest = cfg["pilings"]["feet_at_lowest_step"]
    count = cfg["pilings"]["step_count"]
    return count - (height_ft - lowest) / feet_per_step(cfg)


def height_from_steps(steps: float, cfg: dict) -> float:
    lowest = cfg["pilings"]["feet_at_lowest_step"]
    count = cfg["pilings"]["step_count"]
    return lowest + (count - steps) * feet_per_step(cfg)


def berm_crest_ft(cfg: dict) -> float | None:
    """Configured beachfront berm crest, in feet MLLW."""
    berm = cfg.get("berm") or {}
    crest = berm.get("crest_ft")
    if crest is None or crest == "":
        return None
    return float(crest)


def inches_below_berm(height_ft: float | None, cfg: dict) -> float | None:
    """Inches from the predicted high to the berm crest.

    Positive means the water is still below the crest. Zero is at the
    crest. Negative means the predicted high is above the crest.
    """
    crest = berm_crest_ft(cfg)
    if height_ft is None or crest is None:
        return None
    return (crest - float(height_ft)) * 12.0


def nearest_inch(inches: float) -> int:
    """Round half away from zero so 11.5 in becomes 12 in."""
    if inches >= 0:
        return int(inches + 0.5)
    return -int(-inches + 0.5)


def berm_phrase(inches: float | None) -> str:
    if inches is None:
        return "—"
    rounded = nearest_inch(inches)
    if rounded > 0:
        return f"{rounded} in below berm"
    if rounded < 0:
        return f"{abs(rounded)} in above berm"
    return "0 in below berm (at berm)"


def apply_formula(
    tide_ft: float,
    pressure_mb: float,
    wind_mph: float,
    wind_dir_deg: float,
    river_ft: float,
    cfg: dict,
    surge_ft: float = 0.0,
    apply_height_offset: bool = True,
) -> dict:
    pressure_in = pressure_adjustment_inches(pressure_mb, cfg)
    westerly, wind_in = wind_adjustment_inches(wind_mph, wind_dir_deg, cfg)
    above, river_in = river_adjustment_inches(river_ft, cfg)
    offset = height_offset_ft(cfg) if apply_height_offset else 0.0
    actual = predicted_actual_ft(tide_ft, pressure_in, wind_in, river_in, surge_ft, offset)
    return {
        "predicted_tide_ft": tide_ft,
        "pressure_mb": pressure_mb,
        "pressure_adjust_in": pressure_in,
        "wind_mph": wind_mph,
        "wind_dir_deg": wind_dir_deg,
        "wind_compass": compass(wind_dir_deg),
        "westerly_mph": westerly,
        "wind_adjust_in": wind_in,
        "river_ft": river_ft,
        "river_above_baseline_ft": above,
        "river_adjust_in": river_in,
        "surge_ft": surge_ft,
        "height_offset_ft": offset,
        "predicted_actual_ft": actual,
        "steps_showing_est": steps_showing(actual, cfg),
        "inches_below_berm": inches_below_berm(actual, cfg),
        "likely_flood": actual >= cfg["flood"]["likely_flood_ft"],
    }
