"""Live-data tools: every one must degrade gracefully, and none may be called when disabled."""

from datetime import date, timedelta

import httpx
import pytest

from planner.agents import _parse_start_date, parse_request
from planner.config import Settings
from planner.tools import places, routes, weather


class FakeClient:
    """Stands in for httpx.Client: returns a canned response or raises."""

    def __init__(self, status: int = 200, payload: dict | None = None, raise_exc: Exception | None = None) -> None:
        self.status, self.payload, self.raise_exc, self.calls = status, payload or {}, raise_exc, 0

    def _respond(self) -> httpx.Response:
        self.calls += 1
        if self.raise_exc:
            raise self.raise_exc
        return httpx.Response(self.status, json=self.payload)

    def get(self, *_args, **_kwargs) -> httpx.Response:
        return self._respond()

    def post(self, *_args, **_kwargs) -> httpx.Response:
        return self._respond()


LIVE = Settings(use_live_apis=True, use_weather=True, google_maps_api_key="test-key")
OFF = Settings(use_live_apis=False, use_weather=False)


def test_routes_disabled_without_key_or_flag() -> None:
    client = FakeClient()
    assert routes.live_route((25.2, 55.3), (25.1, 55.2), "taxi", OFF, client) is None
    assert routes.live_route((25.2, 55.3), (25.1, 55.2), "taxi", Settings(use_live_apis=True), client) is None
    assert client.calls == 0


def test_routes_parses_google_response() -> None:
    client = FakeClient(payload={"routes": [{"distanceMeters": 12345, "duration": "1500s"}]})
    assert routes.live_route((25.2, 55.3), (25.1, 55.2), "taxi", LIVE, client) == (12.3, 25)


@pytest.mark.parametrize("client", [FakeClient(status=500), FakeClient(raise_exc=httpx.ConnectTimeout("slow")),
                                    FakeClient(payload={"routes": []})])
def test_routes_failures_return_none(client: FakeClient) -> None:
    assert routes.live_route((25.2, 55.3), (25.1, 55.2), "taxi", LIVE, client) is None


def test_places_disabled_returns_empty_without_calling() -> None:
    client = FakeClient()
    assert places.discover_restaurants(25.2, 55.3, OFF, client=client) == []
    assert client.calls == 0


def test_places_parses_overpass_elements() -> None:
    payload = {"elements": [{"id": 1, "lat": 25.21, "lon": 55.31, "tags": {"name": "Creek Cafe", "cuisine": "arab"}},
                            {"id": 2, "lat": 25.22, "lon": 55.32, "tags": {}}]}
    found = places.discover_restaurants(25.2, 55.3, LIVE, client=FakeClient(payload=payload))
    assert [place.name for place in found] == ["Creek Cafe"] and found[0].provenance.value == "api"


def test_places_failure_returns_empty() -> None:
    assert places.discover_restaurants(25.2, 55.3, LIVE, client=FakeClient(raise_exc=RuntimeError("down"))) == []


def test_weather_without_dates_is_empty() -> None:
    assert weather.forecast(None, 3, LIVE, FakeClient()) == []


def test_weather_uses_live_forecast_when_near() -> None:
    start = date.today() + timedelta(days=2)
    payload = {"daily": {"time": [start.isoformat(), (start + timedelta(days=1)).isoformat()],
                         "temperature_2m_max": [39.5, 31.0], "precipitation_sum": [0.0, 3.2]}}
    days = weather.forecast(start, 2, LIVE, FakeClient(payload=payload))
    assert [day.source for day in days] == ["forecast", "forecast"]
    notes = weather.advisories(days)
    assert "very hot" in notes[1][0] and "rain" in notes[2][0]


def test_weather_falls_back_to_seasonal_far_ahead_or_on_failure() -> None:
    far = date.today() + timedelta(days=90)
    assert all(day.source == "seasonal" for day in weather.forecast(far, 3, LIVE, FakeClient()))
    near = date.today() + timedelta(days=1)
    assert all(day.source == "seasonal" for day in weather.forecast(near, 2, LIVE, FakeClient(status=503)))


@pytest.mark.parametrize("text, expected", [
    ("starting 2026-12-20", date(2026, 12, 20)),
    ("from 20 december 2026", date(2026, 12, 20)),
    ("on dec 5, 2027", date(2027, 12, 5)),
    ("no date here", None),
])
def test_parse_start_date_forms(text: str, expected: date | None) -> None:
    assert _parse_start_date(text, today=date(2026, 11, 27)) == expected


def test_parse_start_date_without_year_rolls_forward() -> None:
    assert _parse_start_date("from 3 march", today=date(2026, 11, 27)) == date(2027, 3, 3)
    assert parse_request("Plan a 3-day trip to Dubai starting 2026-12-20").start_date == date(2026, 12, 20)
