"""The five agents as framework-agnostic functions.

Orchestrator  -> parse_request
Research      -> research
Logistics     -> choose_hotel, build_schedule, travel_leg
Budget        -> estimate_budget, suggest_alternatives
Review        -> review, revise

Both orchestration modes (LangGraph, CrewAI) call exactly these functions.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime, time, timedelta

from pydantic import BaseModel

from planner.config import get_settings
from planner.data import Dataset
from planner.tools import places as places_tool
from planner.tools import routes as routes_tool
from planner.tools import weather as weather_tool
from planner.schemas import (
    Budget, BudgetLine, DayPlan, Directives, Hotel, Interest, Leg, Place,
    Provenance, ReviewResult, ScheduledItem, TripRequest, Violation,
)

MAX_REVISIONS = 3
DAY_START, DAY_END = time(9, 30), time(22, 0)
LUNCH_AT, DINNER_AT = time(13, 0), time(19, 30)
LUNCH_EARLIEST, LUNCH_MUST_END, DINNER_LATEST_START = time(12, 0), time(14, 0), time(20, 30)
CROWD_THRESHOLD = 4
BREAKFAST_AED = 25.0
USD_TO_AED = 3.6725
WALK_MAX_KM, METRO_MIN_KM, ROAD_FACTOR = 1.0, 3.0, 1.3
SPEED_KMH = {"walk": 4.5, "metro": 35.0, "taxi": 30.0}
ACCESS_MIN = {"walk": 0, "metro": 12, "taxi": 5}

INTEREST_WORDS = {
    Interest.culture: ["cultur", "heritage", "museum", "histor", "souk", "mosque", "art"],
    Interest.food: ["food", "cuisine", "eat", "restaurant", "dining", "street food"],
    Interest.beach: ["beach", "sea", "swim", "coast"],
    Interest.shopping: ["shop", "mall", "market"],
    Interest.adventure: ["adventure", "safari", "desert", "thrill", "skydiv"],
    Interest.nature: ["nature", "garden", "park", "outdoor"],
    Interest.nightlife: ["nightlife", "bar", "club", "party"],
    Interest.family: ["family", "kids", "children"],
}
WORD_NUMBERS = {word: index for index, word in enumerate(
    ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"])}
OTHER_CITIES = ["abu dhabi", "sharjah", "ajman", "ras al khaimah", "fujairah", "doha",
                "paris", "london", "singapore", "bangkok", "istanbul", "new york"]
MONTHS = {name: number for number, name in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


class UnsupportedRequestError(ValueError):
    """The request is outside the supported scope (Dubai, 1–7 days)."""


class PlanContext(BaseModel):
    """Everything the upstream agents need: the parsed request, the dataset, and review directives."""

    request: TripRequest
    data: Dataset
    directives: Directives = Directives()


class Draft(BaseModel):
    """A candidate plan on its way through budget and review."""

    hotel: Hotel
    days: list[DayPlan]
    budget: Budget


# ----------------------------------------------------------------- Orchestrator

def _parse_days(text: str, assumptions: list[str]) -> int:
    match = re.search(r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten)[\s-]*(day|night)", text)
    if not match:
        assumptions.append("Trip length not given; assumed 3 days")
        return 3
    number = int(match.group(1)) if match.group(1).isdigit() else WORD_NUMBERS[match.group(1)]
    return number + 1 if match.group(2) == "night" else number


def _parse_budget(text: str, assumptions: list[str]) -> float | None:
    aed = re.search(r"(aed|dirhams?|dhs\.?)\s*([\d,]+)|([\d,]+)\s*(aed|dirhams?|dhs)", text)
    if aed:
        return float((aed.group(2) or aed.group(3)).replace(",", ""))
    usd = re.search(r"(\$|usd)\s*([\d,]+)|([\d,]+)\s*(usd|dollars)", text)
    if usd:
        assumptions.append(f"Converted USD to AED at {USD_TO_AED}")
        return round(float((usd.group(2) or usd.group(3)).replace(",", "")) * USD_TO_AED, 2)
    assumptions.append("No budget given; budget check skipped")
    return None


def _parse_start_date(text: str, today: date | None = None) -> date | None:
    """ISO dates ("2026-12-20") or "20 December", "Dec 20 2026"; a missing year means the next occurrence."""
    today = today or date.today()
    iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text)
    if iso:
        return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
    match = (re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*\.?(?:\s+(\d{4}))?\b", text)
             or re.search(r"\b([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?\b", text))
    if not match or not (match.group(1).isdigit() or match.group(2).isdigit()):
        return None
    day_text, month_text = (match.group(1), match.group(2)) if match.group(1).isdigit() else (match.group(2), match.group(1))
    if month_text not in MONTHS or not 1 <= int(day_text) <= 31:
        return None
    year = int(match.group(3)) if match.group(3) else today.year
    try:
        candidate = date(year, MONTHS[month_text], int(day_text))
    except ValueError:
        return None
    return candidate if match.group(3) or candidate >= today else candidate.replace(year=year + 1)


def _parse_travelers(text: str) -> int:
    match = re.search(r"(\d+)\s*(people|persons|travellers|travelers|adults|of us)", text)
    if match:
        return int(match.group(1))
    return 2 if re.search(r"\b(couple|my wife|my husband|partner)\b", text) else 1


def parse_request(text: str) -> TripRequest:
    """Extract days, budget, interests, hotel tier and crowd preference from free text."""
    low = text.lower()
    assumptions: list[str] = []
    if "dubai" not in low and any(city in low for city in OTHER_CITIES):
        raise UnsupportedRequestError("Only Dubai is supported in this planner.")
    days = _parse_days(low, assumptions)
    if not 1 <= days <= 7:
        raise UnsupportedRequestError("Dubai trips of 1–7 days only.")
    budget = _parse_budget(low, assumptions)
    interests = [interest for interest, words in INTEREST_WORDS.items() if any(word in low for word in words)]
    if re.search(r"afford|cheap|budget hotel|low-cost|hostel|economical", low):
        tier = "budget"
    elif re.search(r"luxur|5-star|five-star|resort", low):
        tier = "luxury"
    else:
        tier = "mid"
    avoid_crowds = bool(re.search(r"avoid crowd|crowded|quiet|less busy|off the beaten", low))
    return TripRequest(raw_text=text, days=days, budget_aed=budget, interests=interests, hotel_tier=tier,
                       avoid_crowds=avoid_crowds, travelers=_parse_travelers(low), start_date=_parse_start_date(low),
                       assumptions=assumptions)


# --------------------------------------------------------------------- Research

def _score(place: Place, context: PlanContext) -> float:
    score = 3 * len(set(place.tags) & set(context.request.interests)) + place.rating
    if context.directives.prefer_free:
        score -= place.cost_aed / 50
    return score


def _allowed(place: Place, context: PlanContext) -> bool:
    if place.id in context.directives.exclude_ids:
        return False
    return not (context.request.avoid_crowds and place.crowd_level >= CROWD_THRESHOLD)


def research(context: PlanContext) -> dict[str, list[Place]]:
    """Rank attractions and restaurants against the traveller's interests and the review directives."""
    request, data, directives = context.request, context.data, context.directives
    wanted = set(request.interests)
    attractions = [place for place in data.attractions
                   if _allowed(place, context) and (not wanted or set(place.tags) & wanted)]
    meal_cap = directives.max_meal_aed or (80 if request.hotel_tier == "budget" else None)
    restaurants = [place for place in data.restaurants + _live_restaurants(attractions, data)
                   if _allowed(place, context) and (meal_cap is None or place.cost_aed <= meal_cap)]

    def ranking(place: Place) -> tuple[float, str]:
        return (-_score(place, context), place.id)

    return {"attractions": sorted(attractions, key=ranking), "restaurants": sorted(restaurants, key=ranking)}


def _live_restaurants(attractions: list[Place], data: Dataset) -> list[Place]:
    """Restaurants discovered near the centre of the shortlisted attractions, when live APIs are on."""
    settings = get_settings()
    if not settings.use_live_apis or not attractions:
        return []
    top = attractions[:5]
    lat, lon = sum(place.lat for place in top) / len(top), sum(place.lon for place in top) / len(top)
    known = {place.name.lower() for place in data.restaurants}
    return [place for place in places_tool.discover_restaurants(lat, lon, settings) if place.name.lower() not in known]


# -------------------------------------------------------------------- Logistics

def haversine_km(origin: tuple[float, float], dest: tuple[float, float]) -> float:
    earth_radius = 6371.0
    dlat, dlon = math.radians(dest[0] - origin[0]), math.radians(dest[1] - origin[1])
    term = (math.sin(dlat / 2) ** 2
            + math.cos(math.radians(origin[0])) * math.cos(math.radians(dest[0])) * math.sin(dlon / 2) ** 2)
    return 2 * earth_radius * math.asin(math.sqrt(term))


def _distance(origin: Place | Hotel, dest: Place | Hotel) -> float:
    return haversine_km((origin.lat, origin.lon), (dest.lat, dest.lon))


def _choose_mode(origin: Place | Hotel, dest: Place | Hotel, straight_km: float) -> str:
    if straight_km <= WALK_MAX_KM:
        return "walk"
    if origin.near_metro and dest.near_metro and straight_km >= METRO_MIN_KM:
        return "metro"
    return "taxi"


def _fare(mode: str, straight_km: float, road_km: float, airport: bool, data: Dataset) -> float:  # craftsman-ignore: WARN-PY001
    fares = data.fares
    if mode == "walk":
        return 0.0
    if mode == "metro":
        zone = 1 if straight_km <= 5 else 2 if straight_km <= 15 else 3
        return fares.metro_zone_fares_aed[zone]
    base = fares.airport_taxi_base_aed if airport else fares.taxi_base_aed
    return max(fares.taxi_min_aed, base + fares.taxi_per_km_aed * road_km)


def travel_leg(origin: Place | Hotel, dest: Place | Hotel, data: Dataset) -> Leg:
    """Mode, duration and RTA fare between two stops. Google Routes refines distance and time when configured."""
    straight_km = _distance(origin, dest)
    mode = _choose_mode(origin, dest, straight_km)
    live = routes_tool.live_route((origin.lat, origin.lon), (dest.lat, dest.lon), mode, get_settings())
    if live:
        road_km, duration, provenance = live[0], live[1] + ACCESS_MIN[mode], Provenance.API
    else:
        road_km = straight_km * ROAD_FACTOR
        duration, provenance = math.ceil(road_km / SPEED_KMH[mode] * 60) + ACCESS_MIN[mode], Provenance.ESTIMATED
    cost = _fare(mode, straight_km, road_km, "DXB" in (origin.id, dest.id), data)
    return Leg(from_name=origin.name, to_name=dest.name, mode=mode, distance_km=round(straight_km, 1),
               duration_min=duration, cost_aed=round(cost, 2), provenance=provenance)


def choose_hotel(context: PlanContext) -> Hotel:
    """Pick the best hotel in the requested tier under any price cap; fall back to the cheapest overall."""
    request, data, cap = context.request, context.data, context.directives.max_hotel_nightly_aed
    candidates = [hotel for hotel in data.hotels
                  if hotel.tier == request.hotel_tier and (cap is None or hotel.nightly_aed <= cap)]
    if not candidates:
        return min(data.hotels, key=lambda hotel: hotel.nightly_aed)
    wanted = set(request.interests)
    return max(candidates, key=lambda hotel: 10 * len(set(hotel.good_for) & wanted) - hotel.nightly_aed / 100)


def _add_minutes(clock: time, minutes: int) -> time:
    return (datetime.combine(datetime.today(), clock) + timedelta(minutes=minutes)).time()


class _DayBuilder:
    """Walks one day's clock, placing attractions and meals with travel legs in between."""

    def __init__(self, context: PlanContext, found: dict[str, list[Place]], hotel: Hotel) -> None:
        self.data = context.data
        self.restaurants = found["restaurants"]
        self.hotel = hotel
        self.used_restaurants: list[str] = []
        self.items: list[ScheduledItem] = []
        self.clock = DAY_START
        self.previous: Place | Hotel = hotel

    def reset(self, start_from: Place | Hotel) -> None:
        self.items, self.clock, self.previous = [], DAY_START, start_from

    def _projection(self, place: Place, earliest: time) -> tuple[Leg, time, time]:
        leg = travel_leg(self.previous, place, self.data)
        start = max(_add_minutes(earliest, leg.duration_min), place.opens)
        return leg, start, _add_minutes(start, place.duration_min)

    def _has(self, kind: str) -> bool:
        return any(item.kind == kind for item in self.items)

    def _place(self, place: Place, kind: str, earliest: time) -> bool:
        leg, start, end = self._projection(place, earliest)
        if end > place.closes or end > DAY_END:
            return False
        self.items.append(ScheduledItem(place=place, kind=kind, start=start, end=end, leg_in=leg))
        self.clock, self.previous = end, place
        return True

    def meal(self, kind: str, earliest: time) -> None:
        """Nearest restaurant that fits the slot; tries the closest few so one that is closed does not cost the meal."""
        options = [rest for rest in self.restaurants if rest.id not in self.used_restaurants] or self.restaurants
        for candidate in sorted(options, key=lambda rest: _distance(self.previous, rest))[:6]:
            if self._place(candidate, kind, max(self.clock, earliest)):
                self.used_restaurants.append(candidate.id)
                return

    def attraction(self, place: Place) -> bool:
        """Place a stop, keeping lunch and dinner slots free around it. False when it does not fit today."""
        _, start, end = self._projection(place, self.clock)
        if not self._has("lunch") and (start >= LUNCH_AT or end > LUNCH_MUST_END):
            self.meal("lunch", LUNCH_EARLIEST)
            _, start, end = self._projection(place, self.clock)
        if not self._has("dinner") and end > DINNER_LATEST_START:
            return False  # would leave no room for dinner; the stop can go on another day
        return self._place(place, "attraction", self.clock)

    def finish(self) -> None:
        if not self._has("lunch"):
            self.meal("lunch", LUNCH_AT)
        self.meal("dinner", DINNER_AT)


def _pick_for_day(pool: list[Place], start: Place | Hotel, limit: int) -> list[Place]:
    picks: list[Place] = []
    current = start
    while pool and len(picks) < limit:
        nearest = min(pool, key=lambda place: _distance(current, place))
        pool.remove(nearest)
        picks.append(nearest)
        current = nearest
    return picks


def build_schedule(context: PlanContext, found: dict[str, list[Place]], hotel: Hotel) -> list[DayPlan]:
    """Group attractions by area, sequence each day by nearest neighbour, insert meals and legs."""
    by_area: dict[str, list[Place]] = {}
    for place in found["attractions"]:
        by_area.setdefault(place.area, []).append(place)
    areas = sorted(by_area, key=lambda area: _distance(hotel, by_area[area][0]))
    pool = [place for area in areas for place in by_area[area]]
    limit = context.directives.max_attractions_per_day
    builder = _DayBuilder(context, found, hotel)
    weather_notes = weather_tool.advisories(weather_tool.forecast(context.request.start_date, context.request.days, get_settings()))
    days: list[DayPlan] = []
    retried: set[str] = set()
    for day in range(1, context.request.days + 1):
        builder.reset(context.data.airport if day == 1 else hotel)
        for place in _pick_for_day(pool, hotel, limit):
            if not builder.attraction(place) and place.id not in retried:
                retried.add(place.id)
                pool.append(place)  # one more chance on a later day
        builder.finish()
        attractions_today = [item for item in builder.items if item.kind == "attraction"]
        notes = weather_notes.get(day, []) + ([] if len(attractions_today) >= limit else [f"Free time: relax near {hotel.area}"])
        focus = Counter(item.place.area for item in attractions_today).most_common(1)
        days.append(DayPlan(day=day, area_focus=focus[0][0] if focus else hotel.area, items=builder.items, notes=notes))
    return days


# ----------------------------------------------------------------------- Budget

def _activity_provenance(activities: list[Place]) -> Provenance:
    priced = [place for place in activities if place.cost_aed]
    if priced and all(place.provenance == Provenance.VERIFIED for place in priced):
        return Provenance.VERIFIED
    return Provenance.ESTIMATED


def estimate_budget(context: PlanContext, hotel: Hotel, days: list[DayPlan]) -> Budget:  # craftsman-ignore: PY002
    """Price the plan by category in AED, scaled by travellers, with alternatives when over budget."""
    request, data = context.request, context.data
    travelers = request.travelers
    rooms, nights = math.ceil(travelers / 2), max(request.days - 1, 1)
    items = [item for day in days for item in day.items]
    meals = [item.place for item in items if item.kind != "attraction"]
    activities = [item.place for item in items if item.kind == "attraction"]
    legs = [item.leg_in for item in items if item.leg_in] + [travel_leg(hotel, data.airport, data)]
    free_count = sum(1 for place in activities if not place.cost_aed)
    lines = [
        BudgetLine(category="accommodation", amount_aed=hotel.nightly_aed * nights * rooms, provenance=hotel.provenance,
                   detail=f"{hotel.name}: {nights} night(s) × {rooms} room(s) × AED {hotel.nightly_aed:.0f}"),
        BudgetLine(category="food", provenance=Provenance.ESTIMATED,
                   amount_aed=(sum(place.cost_aed for place in meals) + BREAKFAST_AED * request.days) * travelers,
                   detail=f"{len(meals)} meals + breakfast AED {BREAKFAST_AED:.0f}/day, × {travelers} traveller(s)"),
        BudgetLine(category="transport", amount_aed=round(sum(leg.cost_aed for leg in legs) * travelers, 2),
                   provenance=Provenance.ESTIMATED, detail=f"{len(legs)} legs incl. airport transfers (RTA fares), × {travelers}"),
        BudgetLine(category="activities", amount_aed=sum(place.cost_aed for place in activities) * travelers,
                   provenance=_activity_provenance(activities),
                   detail=f"{len(activities)} attractions, {free_count} free, × {travelers}"),
    ]
    budget = Budget(lines=lines, budget_aed=request.budget_aed)
    if not budget.within_budget:
        budget.alternatives = suggest_alternatives(context, Draft(hotel=hotel, days=days, budget=budget))
    return budget


def suggest_alternatives(context: PlanContext, draft: Draft) -> list[str]:
    """Concrete, priced ways to bring the plan under budget."""
    request, data, hotel = context.request, context.data, draft.hotel
    activities = [item.place for day in draft.days for item in day.items if item.kind == "attraction"]
    nights = max(request.days - 1, 1)
    out: list[str] = []
    cheaper = [other for other in data.hotels if other.nightly_aed < hotel.nightly_aed]
    if cheaper:
        best = min(cheaper, key=lambda other: other.nightly_aed)
        saving = (hotel.nightly_aed - best.nightly_aed) * nights
        out.append(f"Switch to {best.name} ({best.tier}, AED {best.nightly_aed:.0f}/night): saves AED {saving:.0f}")
    chosen_ids = {place.id for place in activities}
    for place in sorted(activities, key=lambda place: -place.cost_aed)[:2]:
        if place.cost_aed == 0:
            break
        free = [alt for alt in data.attractions
                if alt.cost_aed == 0 and set(alt.tags) & set(place.tags) and alt.id not in chosen_ids]
        swap = f" for {free[0].name}" if free else ""
        out.append(f"Swap {place.name}{swap}: saves AED {place.cost_aed * request.travelers:.0f}")
    if request.days > 1:
        out.append(f"Shorten to {request.days - 1} days: saves about AED {draft.budget.total_aed / request.days:.0f}")
    return out


# ----------------------------------------------------------------------- Review

def _review_day(day: DayPlan, request: TripRequest) -> list[Violation]:
    found: list[Violation] = []
    for earlier, later in zip(day.items, day.items[1:]):
        if later.start < earlier.end:
            found.append(Violation(code="SCHEDULE_OVERRUN", message=f"Day {day.day}: {earlier.place.name} overlaps {later.place.name}"))
    if any(item.end > DAY_END for item in day.items):
        found.append(Violation(code="SCHEDULE_OVERRUN", message=f"Day {day.day} ends after {DAY_END:%H:%M}"))
    if request.avoid_crowds:
        found += [Violation(code="CROWDED_PLACE", item_id=item.place.id,
                            message=f"{item.place.name} is crowded (level {item.place.crowd_level})")
                  for item in day.items if item.place.crowd_level >= CROWD_THRESHOLD]
    kinds = {item.kind for item in day.items}
    if not day.items or not {"lunch", "dinner"} <= kinds:
        found.append(Violation(code="MISSING_INFO", message=f"Day {day.day} is missing a meal or has no activities"))
    attractions = [item.place for item in day.items if item.kind == "attraction"]
    wanted = set(request.interests)
    if wanted and attractions and not any(set(place.tags) & wanted for place in attractions):
        found.append(Violation(code="PREFERENCE_MISMATCH", message=f"Day {day.day} has nothing matching {sorted(i.value for i in wanted)}"))
    return found


def review(context: PlanContext, draft: Draft, revision: int) -> ReviewResult:
    """Rule-based validation of budget, schedule, preferences, duplicates and completeness."""
    violations: list[Violation] = []
    budget = draft.budget
    if not budget.within_budget:
        overage = budget.total_aed - budget.budget_aed
        violations.append(Violation(code="OVER_BUDGET",
                                    message=f"Total AED {budget.total_aed:.0f} exceeds budget AED {budget.budget_aed:.0f} by AED {overage:.0f}"))
    counts = Counter(item.place.id for day in draft.days for item in day.items if item.kind == "attraction")
    violations += [Violation(code="DUPLICATE_ACTIVITY", message=f"{place_id} appears {count} times", item_id=place_id)
                   for place_id, count in counts.items() if count > 1]
    for day in draft.days:
        violations += _review_day(day, context.request)
    return ReviewResult(passed=not violations, violations=violations, revision=revision)


BUDGET_LEVERS = ("hotel_cap", "prefer_free", "meal_cap", "fewer_stops")


def _next_budget_lever(directives: Directives, hotel: Hotel, data: Dataset) -> str | None:
    cheaper = [other.nightly_aed for other in data.hotels if other.nightly_aed < hotel.nightly_aed]
    if cheaper and directives.max_hotel_nightly_aed != max(cheaper):
        return "hotel_cap"
    if not directives.prefer_free:
        return "prefer_free"
    if directives.max_meal_aed is None:
        return "meal_cap"
    if directives.max_attractions_per_day > 1:
        return "fewer_stops"
    return None


def _apply_budget_lever(lever: str, directives: Directives, hotel: Hotel, data: Dataset) -> None:  # craftsman-ignore: WARN-PY001
    if lever == "hotel_cap":
        directives.max_hotel_nightly_aed = max(other.nightly_aed for other in data.hotels if other.nightly_aed < hotel.nightly_aed)
        directives.applied.append(f"Cap hotel at AED {directives.max_hotel_nightly_aed:.0f}/night")
    elif lever == "prefer_free":
        directives.prefer_free = True
        directives.applied.append("Prefer free attractions")
    elif lever == "meal_cap":
        directives.max_meal_aed = 60
        directives.applied.append("Cap meals at AED 60")
    elif lever == "fewer_stops":
        directives.max_attractions_per_day -= 1
        directives.applied.append(f"Reduce to {directives.max_attractions_per_day} attractions/day")


def _apply_violation(violation: Violation, directives: Directives) -> None:
    if violation.code in ("CROWDED_PLACE", "DUPLICATE_ACTIVITY") and violation.item_id:
        directives.exclude_ids.add(violation.item_id)
        directives.applied.append(f"Exclude {violation.item_id}")
    elif violation.code in ("PREFERENCE_MISMATCH", "MISSING_INFO"):
        directives.applied.append(f"Unresolved: {violation.message}")


def revise(context: PlanContext, result: ReviewResult, hotel: Hotel) -> Directives:
    """Turn violations into directives for the next pass. Returns a new object; never mutates the input."""
    directives = context.directives.model_copy(deep=True)
    codes = {violation.code for violation in result.violations}
    lever = _next_budget_lever(directives, hotel, context.data) if "OVER_BUDGET" in codes else None
    if lever:
        _apply_budget_lever(lever, directives, hotel, context.data)
    for violation in result.violations:
        _apply_violation(violation, directives)
    if "SCHEDULE_OVERRUN" in codes and directives.max_attractions_per_day > 1:
        directives.max_attractions_per_day -= 1
        directives.applied.append(f"Reduce to {directives.max_attractions_per_day} attractions/day (schedule)")
    return directives
