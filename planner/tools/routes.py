"""Travel distance and duration from Google Routes, when configured. Fares always come from the RTA table."""

from __future__ import annotations

import logging

import httpx

from planner.config import Settings

ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
TRAVEL_MODE = {"walk": "WALK", "metro": "TRANSIT", "taxi": "DRIVE"}


def live_route(origin: tuple[float, float], dest: tuple[float, float], mode: str, settings: Settings,
               client: httpx.Client | None = None) -> tuple[float, int] | None:
    """(distance_km, duration_min) from Google Routes, or None when disabled or on any failure."""
    if not settings.routes_enabled:
        return None
    body = {"origin": _waypoint(origin), "destination": _waypoint(dest), "travelMode": TRAVEL_MODE.get(mode, "DRIVE")}
    headers = {"X-Goog-Api-Key": settings.google_maps_api_key or "",
               "X-Goog-FieldMask": "routes.distanceMeters,routes.duration"}
    try:
        http = client or httpx.Client(timeout=settings.http_timeout_s)
        response = http.post(ROUTES_URL, json=body, headers=headers, timeout=settings.http_timeout_s)
        if response.status_code != 200:
            return None
        route = response.json()["routes"][0]
        seconds = int(str(route["duration"]).rstrip("s"))
        return round(route["distanceMeters"] / 1000, 1), max(1, round(seconds / 60))
    except Exception as exc:
        logging.warning("Google Routes unavailable: %s", exc)
        return None


def _waypoint(point: tuple[float, float]) -> dict:
    return {"location": {"latLng": {"latitude": point[0], "longitude": point[1]}}}
