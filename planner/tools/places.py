"""Restaurant discovery from OpenStreetMap (Overpass), when live APIs are enabled."""

from __future__ import annotations

import logging
from datetime import time

import httpx

from planner.config import Settings
from planner.schemas import Interest, Place, Provenance

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
DEFAULT_MEAL_AED = 60.0


def discover_restaurants(lat: float, lon: float, settings: Settings, radius_m: int = 1500,
                         client: httpx.Client | None = None) -> list[Place]:
    """Restaurants near a point as Place records tagged `api`. Empty when disabled or on any failure."""
    if not settings.use_live_apis:
        return []
    query = f'[out:json][timeout:10];node["amenity"="restaurant"]["name"](around:{radius_m},{lat},{lon});out 20;'
    try:
        http = client or httpx.Client(timeout=settings.http_timeout_s)
        response = http.post(OVERPASS_URL, data={"data": query}, timeout=settings.http_timeout_s)
        if response.status_code != 200:
            return []
        return [_to_place(element) for element in response.json().get("elements", []) if element.get("tags", {}).get("name")]
    except Exception as exc:
        logging.warning("Overpass unavailable: %s", exc)
        return []


def _to_place(element: dict) -> Place:
    tags = element.get("tags", {})
    cuisine = tags.get("cuisine", "").replace("_", " ")
    return Place(id=f"osm_{element['id']}", name=tags["name"], area=tags.get("addr:suburb") or tags.get("addr:city") or "Dubai",
                 lat=element["lat"], lon=element["lon"], tags=[Interest.food], cost_aed=DEFAULT_MEAL_AED, duration_min=60,
                 crowd_level=3, rating=3.8, opens=time(11, 0), closes=time(23, 0), provenance=Provenance.API,
                 source_url=f"https://www.openstreetmap.org/node/{element['id']}" + (f" ({cuisine})" if cuisine else ""))
