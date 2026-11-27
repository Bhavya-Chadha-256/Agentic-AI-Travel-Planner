"""Weather for the travel dates: Open-Meteo forecast when the trip is near, seasonal averages otherwise."""

from __future__ import annotations

import logging
from datetime import date, timedelta

import httpx
from pydantic import BaseModel

from planner.config import Settings

DUBAI_LAT, DUBAI_LON = 25.2048, 55.2708
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HORIZON_DAYS = 16
HOT_C, RAIN_MM = 38.0, 2.0

# Typical daytime highs (°C) by month, used when the trip is beyond the forecast horizon.
SEASONAL_HIGH_C = {1: 24, 2: 26, 3: 29, 4: 34, 5: 38, 6: 40, 7: 41, 8: 41, 9: 39, 10: 36, 11: 31, 12: 26}


class DayWeather(BaseModel):
    day: date
    max_c: float
    precip_mm: float = 0.0
    source: str  # "forecast" or "seasonal"


def _seasonal(start: date, days: int) -> list[DayWeather]:
    return [DayWeather(day=start + timedelta(days=offset), max_c=SEASONAL_HIGH_C[(start + timedelta(days=offset)).month],
                       source="seasonal") for offset in range(days)]


def _fetch_forecast(start: date, days: int, settings: Settings, client: httpx.Client | None) -> list[DayWeather] | None:
    params = {"latitude": DUBAI_LAT, "longitude": DUBAI_LON, "daily": "temperature_2m_max,precipitation_sum",
              "timezone": "Asia/Dubai", "start_date": start.isoformat(), "end_date": (start + timedelta(days=days - 1)).isoformat()}
    try:
        http = client or httpx.Client(timeout=settings.http_timeout_s)
        response = http.get(FORECAST_URL, params=params, timeout=settings.http_timeout_s)
        if response.status_code != 200:
            return None
        daily = response.json()["daily"]
        return [DayWeather(day=date.fromisoformat(day), max_c=max_c, precip_mm=rain or 0.0, source="forecast")
                for day, max_c, rain in zip(daily["time"], daily["temperature_2m_max"], daily["precipitation_sum"])]
    except Exception as exc:
        logging.warning("weather forecast unavailable: %s", exc)
        return None


def forecast(start: date | None, days: int, settings: Settings, client: httpx.Client | None = None) -> list[DayWeather]:
    """Per-day weather for the trip. Live forecast within 16 days, seasonal averages beyond that or on failure."""
    if start is None:
        return []
    within_horizon = date.today() <= start <= date.today() + timedelta(days=FORECAST_HORIZON_DAYS - days)
    if settings.use_weather and within_horizon:
        live = _fetch_forecast(start, days, settings, client)
        if live:
            return live
    return _seasonal(start, days)


def advisories(weather: list[DayWeather]) -> dict[int, list[str]]:
    """Day number -> notes a traveller would want to see."""
    notes: dict[int, list[str]] = {}
    for index, day in enumerate(weather, start=1):
        label = "Forecast" if day.source == "forecast" else "Typically"
        line = f"{label} {day.max_c:.0f}°C on {day.day:%a %d %b}"
        if day.max_c >= HOT_C:
            line += " — very hot: keep the middle of the day indoors or by the water"
        if day.precip_mm >= RAIN_MM:
            line += " — some rain expected, keep indoor options handy"
        notes[index] = [line]
    return notes
