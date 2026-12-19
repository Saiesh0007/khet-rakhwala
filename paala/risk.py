"""Deterministic frost risk. No language model takes part in anything in this file.

What is published, and what is our judgement:

* Rajasthan's agriculture department says frost is likely when the temperature falls below
  4-5 C, the wind drops in the afternoon and the sky is clear (source: raj_bharatpur).
* FAO describes radiation frost the same way: clear sky, calm or very little wind, low dew
  point, and says it is rare under cloud or fog (source: fao_frost).
* Ice forms at 0 C, so frost at a 4 C forecast means the crop is up to about 4 C colder than
  the air at 2 m. MAX_GROUND_GAP encodes that. Wind, cloud and fog shrink the gap.
* The shapes of those three reductions, and the crop margins, are our own simple choices.
  The wind limits were set against the Hisar frost of 14-18 January 2023, when Open-Meteo's
  10 m wind was still 7-10 km/h at the coldest hour. Wind at crop height is much lower.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from .weather import current_night

MAX_GROUND_GAP = 4.0
CALM_WIND, WINDY = 10.0, 20.0        # km/h at 10 m
CLEAR_CLOUD, OVERCAST = 25.0, 90.0   # percent
FOG_HUMIDITY, FOG_FACTOR = 97.0, 0.5
NIGHT_START, NIGHT_HOURS = 18, 14    # 18:00 to 08:00
LOW_BAND = 2.0                       # degrees above the high-risk limit that still warn

# Estimated crop-level temperature at or below which risk is high.
HIGH_LIMIT = {"very_high": 1.0, "high": 0.5, "medium": 0.0, "low": -2.0}

VULNERABILITY = {
    "mustard": {"seedling": "medium", "vegetative": "medium", "flowering": "very_high", "podding": "very_high", "mature": "low"},
    "potato": {"seedling": "high", "vegetative": "high", "flowering": "very_high", "podding": "very_high", "mature": "medium"},
    "chickpea": {"seedling": "medium", "vegetative": "medium", "flowering": "high", "podding": "high", "mature": "low"},
    "pea": {"seedling": "medium", "vegetative": "medium", "flowering": "high", "podding": "high", "mature": "medium"},
    "tomato": {"seedling": "very_high", "vegetative": "high", "flowering": "very_high", "podding": "very_high", "mature": "high"},
    "vegetables": {"seedling": "very_high", "vegetative": "high", "flowering": "very_high", "podding": "very_high", "mature": "high"},
    "wheat": {"seedling": "low", "vegetative": "low", "flowering": "medium", "podding": "medium", "mature": "low"},
}
CROPS = tuple(VULNERABILITY)
STAGES = ("seedling", "vegetative", "flowering", "podding", "mature")


def _fade(value: float, full: float, none: float) -> float:
    """1 up to `full`, 0 from `none`, straight line between."""
    return min(1.0, max(0.0, (none - value) / (none - full)))


def crop_level_temperature(air: float, wind: float, cloud: float, humidity: float) -> float:
    gap = MAX_GROUND_GAP * _fade(wind, CALM_WIND, WINDY) * _fade(cloud, CLEAR_CLOUD, OVERCAST)
    if humidity >= FOG_HUMIDITY:
        gap *= FOG_FACTOR
    return air - gap


def assess_night(hourly: dict, night: date, crop: str, stage: str) -> dict:
    """Risk for the night that begins on the evening of `night`."""
    start = datetime.combine(night, time(NIGHT_START))
    end = start + timedelta(hours=NIGHT_HOURS)
    hours = []
    for i, stamp in enumerate(hourly["time"]):
        when = datetime.fromisoformat(stamp)
        if not start <= when <= end:
            continue
        air, dew, humidity, wind, cloud = (
            hourly[k][i]
            for k in ("temperature_2m", "dew_point_2m", "relative_humidity_2m", "wind_speed_10m", "cloud_cover")
        )
        if None in (air, dew, humidity, wind, cloud):
            continue
        hours.append((crop_level_temperature(air, wind, cloud, humidity), when, air, dew, humidity, wind, cloud))
    # A night with a hole in it could hide the coldest hour, so never call it safe.
    if len(hours) < NIGHT_HOURS + 1:
        raise ValueError(f"Forecast is incomplete for the night of {night}")

    ground, when, _, dew, humidity, wind, cloud = min(hours)
    vulnerability = VULNERABILITY[crop][stage]
    limit = HIGH_LIMIT[vulnerability]
    level = "high" if ground <= limit else "low" if ground <= limit + LOW_BAND else "none"
    risky = [h[1] for h in hours if h[0] <= limit + LOW_BAND]
    return {
        "date": night.isoformat(),
        "level": level,
        "min_air_c": round(min(h[2] for h in hours), 1),
        "min_crop_c": round(ground, 1),
        "coldest_hour": when.strftime("%H:%M"),
        "risk_from": risky[0].strftime("%H:%M") if risky else None,
        "wind_kmh": round(wind),
        "cloud_pct": round(cloud),
        "humidity_pct": round(humidity),
        "dew_point_c": round(dew, 1),
        "vulnerability": vulnerability,
    }


def outlook(hourly: dict, crop: str, stage: str, now: datetime, nights: int = 3) -> list[dict]:
    first = current_night(now)
    return [assess_night(hourly, first + timedelta(days=i), crop, stage) for i in range(nights)]
