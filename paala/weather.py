"""Open-Meteo access (free, no key) and the saved frost replay used by demo mode."""

from __future__ import annotations

import json
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

IST = ZoneInfo("Asia/Kolkata")
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
PLACE_URL = "https://geocoding-api.open-meteo.com/v1/get"
HOURLY = (
    "temperature_2m",
    "dew_point_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "cloud_cover",
)
FIXTURE = Path(__file__).parent / "data" / "frost_hisar_jan2023.json"
CACHE_SECONDS = 900

_cache: dict[tuple[float, float], tuple[float, dict]] = {}


class WeatherError(RuntimeError):
    """The forecast or place lookup could not be completed."""


def now_ist() -> datetime:
    return datetime.now(IST).replace(tzinfo=None)


def _get(url: str, params: dict) -> dict:
    try:
        response = httpx.get(url, params=params, timeout=12)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise WeatherError(f"Open-Meteo request failed: {exc}") from exc


def _plain(name: str) -> str:
    """Drop map-style accents (Sīkar -> Sikar); Devanagari passes through unchanged."""
    if any("\u0900" <= c <= "\u097f" for c in name):
        return name
    return "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))


def geocode(place: str) -> dict | None:
    """Best match for a place in India, or None."""
    place = place.strip()
    if len(place) < 2:
        return None
    # English results carry the state name used for display; Hindi input needs language=hi to match.
    language = "en" if place.isascii() else "hi"
    data = _get(
        GEOCODE_URL,
        {"name": place, "count": 10, "language": language, "countryCode": "IN"},
    )
    places = [
        r for r in data.get("results", [])
        if r.get("country_code") == "IN" and r.get("feature_code", "").startswith("PPL")
    ]
    if not places:
        return None
    best = max(places, key=lambda r: r.get("population") or 0)
    try:
        hindi = _get(PLACE_URL, {"id": best["id"], "language": "hi"})
    except WeatherError:
        hindi = best  # a Latin-script name is better than no answer
    return {
        "name": _plain(hindi.get("name") or best["name"]),
        "state": _plain(hindi.get("admin1") or best.get("admin1", "")),
        "latitude": best["latitude"],
        "longitude": best["longitude"],
    }


def forecast(latitude: float, longitude: float) -> dict:
    """Hourly data from yesterday to four days ahead, local Indian time."""
    key = (round(latitude, 3), round(longitude, 3))
    cached = _cache.get(key)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    data = _get(
        FORECAST_URL,
        {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": ",".join(HOURLY),
            "timezone": "Asia/Kolkata",
            "past_days": 1,
            "forecast_days": 5,
        },
    )
    hourly = data.get("hourly")
    if not hourly or not all(hourly.get(name) for name in ("time", *HOURLY)):
        raise WeatherError("Open-Meteo returned no hourly data")
    _cache[key] = (time.monotonic(), hourly)
    return hourly


def replay_forecast(now: datetime | None = None) -> dict:
    """The real January 2023 Hisar frost, with its dates moved so night one is tonight."""
    saved = json.loads(FIXTURE.read_text(encoding="utf-8"))
    first_night = datetime.fromisoformat(saved["first_night"])
    shift = current_night(now or now_ist()) - first_night.date()
    hourly = dict(saved["hourly"])
    hourly["time"] = [
        (datetime.fromisoformat(t) + shift).strftime("%Y-%m-%dT%H:%M") for t in hourly["time"]
    ]
    return hourly


def current_night(now: datetime):
    """The date on which 'tonight' began. Before 8 am we are still in last evening's night."""
    return (now - timedelta(days=1)).date() if now.hour < 8 else now.date()
