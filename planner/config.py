"""Runtime settings, read from the environment (or Streamlit secrets mirrored into it)."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _flag(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    """What the planner may reach out to at runtime. Everything degrades to the curated dataset."""

    use_live_apis: bool = False          # Google Routes + Overpass (need network; Routes needs a key)
    use_weather: bool = True             # Open-Meteo needs no key, so it is on by default
    google_maps_api_key: str | None = None
    http_timeout_s: float = 5.0

    @property
    def routes_enabled(self) -> bool:
        return self.use_live_apis and bool(self.google_maps_api_key)


def get_settings() -> Settings:
    return Settings(
        use_live_apis=_flag("USE_LIVE_APIS"),
        use_weather=_flag("USE_WEATHER", True),
        google_maps_api_key=os.environ.get("GOOGLE_MAPS_API_KEY") or None,
        http_timeout_s=float(os.environ.get("HTTP_TIMEOUT_S", "5")),
    )
