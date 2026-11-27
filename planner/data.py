"""Loads and validates the curated Dubai dataset."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

from planner.schemas import Hotel, Place

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "dubai.json"


class Fares(BaseModel):
    metro_zone_fares_aed: dict[int, float]
    taxi_base_aed: float
    taxi_per_km_aed: float
    taxi_min_aed: float
    airport_taxi_base_aed: float
    source_url: str


class Dataset(BaseModel):
    attractions: list[Place]
    restaurants: list[Place]
    hotels: list[Hotel]
    fares: Fares
    airport: Place

    def place(self, place_id: str) -> Place:
        for candidate in self.attractions + self.restaurants:
            if candidate.id == place_id:
                return candidate
        raise KeyError(place_id)


@lru_cache(maxsize=1)
def load_data(path: Path = DATA_PATH) -> Dataset:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Dataset(**raw)
