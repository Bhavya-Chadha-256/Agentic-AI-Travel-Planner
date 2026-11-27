"""Pydantic models shared by every agent and both orchestration modes."""

from __future__ import annotations

from datetime import date, datetime, time
from enum import Enum
from typing import Annotated, Literal

from annotated_types import Ge, Gt, Le
from pydantic import BaseModel, computed_field


class Provenance(str, Enum):
    VERIFIED = "verified"
    API = "api"
    ESTIMATED = "estimated"


class Interest(str, Enum):
    culture = "culture"
    food = "food"
    beach = "beach"
    shopping = "shopping"
    adventure = "adventure"
    nature = "nature"
    nightlife = "nightlife"
    family = "family"


HotelTier = Literal["budget", "mid", "luxury"]
TravelMode = Literal["walk", "metro", "taxi"]
MealKind = Literal["attraction", "lunch", "dinner"]


class TripRequest(BaseModel):
    raw_text: str
    days: Annotated[int, Ge(1), Le(7)]
    budget_aed: Annotated[float, Gt(0)] | None = None
    interests: list[Interest] = []
    hotel_tier: HotelTier = "mid"
    avoid_crowds: bool = False
    travelers: Annotated[int, Ge(1)] = 1
    start_date: date | None = None
    assumptions: list[str] = []


class Place(BaseModel):
    id: str
    name: str
    area: str
    lat: float
    lon: float
    tags: list[Interest] = []
    cost_aed: float = 0
    duration_min: int = 60
    crowd_level: Annotated[int, Ge(1), Le(5)] = 3
    rating: Annotated[float, Ge(0), Le(5)] = 4.0
    opens: time = time(9, 0)
    closes: time = time(22, 0)
    near_metro: bool = False
    indoor: bool = False
    provenance: Provenance = Provenance.ESTIMATED
    source_url: str | None = None


class Hotel(BaseModel):
    id: str
    name: str
    area: str
    lat: float
    lon: float
    tier: HotelTier
    nightly_aed: float
    near_metro: bool
    good_for: list[Interest] = []
    provenance: Provenance = Provenance.ESTIMATED


class Leg(BaseModel):
    from_name: str
    to_name: str
    mode: TravelMode
    distance_km: float
    duration_min: int
    cost_aed: float
    provenance: Provenance = Provenance.ESTIMATED


class ScheduledItem(BaseModel):
    place: Place
    kind: MealKind
    start: time
    end: time
    leg_in: Leg | None = None


class DayPlan(BaseModel):
    day: int
    area_focus: str
    items: list[ScheduledItem]
    notes: list[str] = []


class BudgetLine(BaseModel):
    category: Literal["accommodation", "food", "transport", "activities"]
    amount_aed: float
    provenance: Provenance
    detail: str


class Budget(BaseModel):
    lines: list[BudgetLine]
    budget_aed: float | None
    alternatives: list[str] = []

    @computed_field
    @property
    def total_aed(self) -> float:
        return round(sum(line.amount_aed for line in self.lines), 2)

    @computed_field
    @property
    def within_budget(self) -> bool:
        return self.budget_aed is None or self.total_aed <= self.budget_aed


ViolationCode = Literal[
    "OVER_BUDGET", "SCHEDULE_OVERRUN", "DUPLICATE_ACTIVITY",
    "PREFERENCE_MISMATCH", "CROWDED_PLACE", "MISSING_INFO",
]


class Violation(BaseModel):
    code: ViolationCode
    message: str
    item_id: str | None = None


class ReviewResult(BaseModel):
    passed: bool
    violations: list[Violation]
    revision: int


class Directives(BaseModel):
    """What the Review agent asks the upstream agents to change on the next pass."""

    exclude_ids: set[str] = set()
    prefer_free: bool = False
    max_hotel_nightly_aed: float | None = None
    max_meal_aed: float | None = None
    max_attractions_per_day: int = 3
    applied: list[str] = []


class Snapshot(BaseModel):
    revision: int
    hotel: str
    total_aed: float
    violations: list[str]
    applied: list[str]


class AgentEvent(BaseModel):
    ts: datetime
    agent: str
    kind: Literal["start", "output", "revision", "error"]
    summary: str


class Itinerary(BaseModel):
    framework: Literal["langgraph", "crewai"]
    request: TripRequest
    hotel: Hotel
    days: list[DayPlan]
    budget: Budget
    review: ReviewResult
    snapshots: list[Snapshot]
    events: list[AgentEvent]
    narrative: str | None = None
