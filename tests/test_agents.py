import pytest

from planner.agents import (
    Draft, PlanContext, UnsupportedRequestError, build_schedule, choose_hotel,
    estimate_budget, parse_request, research, review, revise,
)
from planner.data import load_data
from planner.schemas import Interest

SPEC_EXAMPLE = ("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural "
                "attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places.")


def plan(text: str) -> tuple[PlanContext, Draft]:
    """Run the full agent chain once, no framework."""
    context = PlanContext(request=parse_request(text), data=load_data())
    found = research(context)
    hotel = choose_hotel(context)
    days = build_schedule(context, found, hotel)
    budget = estimate_budget(context, hotel, days)
    return context, Draft(hotel=hotel, days=days, budget=budget)


def test_parse_spec_example() -> None:
    request = parse_request(SPEC_EXAMPLE)
    assert request.days == 4 and request.budget_aed == 5000
    assert set(request.interests) == {Interest.culture, Interest.food, Interest.beach}
    assert request.hotel_tier == "budget" and request.avoid_crowds is True


def test_parse_word_numbers_nights_and_usd() -> None:
    request = parse_request("A three-night Dubai trip for $1,000, love museums")
    assert request.days == 4 and request.budget_aed == pytest.approx(3672.5)
    assert any("3.6725" in note for note in request.assumptions)


def test_missing_fields_become_assumptions() -> None:
    request = parse_request("Dubai trip, I like beaches")
    assert request.days == 3 and request.budget_aed is None and len(request.assumptions) == 2


@pytest.mark.parametrize("text", ["Plan a 10-day trip to Dubai", "Plan 3 days in Abu Dhabi"])
def test_out_of_scope_raises(text: str) -> None:
    with pytest.raises(UnsupportedRequestError):
        parse_request(text)


def test_avoid_crowds_filters_busy_places() -> None:
    _, draft = plan(SPEC_EXAMPLE)
    assert all(item.place.crowd_level < 4 for day in draft.days for item in day.items)


def test_schedule_is_chronological_with_meals_and_no_repeats() -> None:
    _, draft = plan(SPEC_EXAMPLE)
    assert len(draft.days) == 4
    seen = []
    for day in draft.days:
        kinds = [item.kind for item in day.items]
        assert "lunch" in kinds and "dinner" in kinds
        assert all(earlier.end <= later.start for earlier, later in zip(day.items, day.items[1:]))
        seen += [item.place.id for item in day.items if item.kind == "attraction"]
    assert len(seen) == len(set(seen))
    assert draft.days[0].items[0].leg_in.from_name == "Dubai International Airport"


def test_budget_has_four_categories_and_nights_not_days() -> None:
    _, draft = plan(SPEC_EXAMPLE)
    categories = {line.category for line in draft.budget.lines}
    assert categories == {"accommodation", "food", "transport", "activities"}
    accommodation = next(line for line in draft.budget.lines if line.category == "accommodation")
    assert accommodation.amount_aed == draft.hotel.nightly_aed * 3


def test_no_budget_never_flags_over_budget() -> None:
    context, draft = plan("Dubai trip, I like beaches")
    result = review(context, draft, 0)
    assert "OVER_BUDGET" not in {violation.code for violation in result.violations}


def test_tight_budget_is_detected_and_revised() -> None:
    context, draft = plan("Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.")
    first = review(context, draft, 0)
    assert "OVER_BUDGET" in {violation.code for violation in first.violations}
    directives = revise(context, first, draft.hotel)
    assert directives.max_hotel_nightly_aed is not None and context.directives.applied == []


def test_seven_day_niche_trip_completes_without_repeats() -> None:
    _, draft = plan("Plan a 7-day Dubai trip, I only like beaches, avoid crowds")
    ids = [item.place.id for day in draft.days for item in day.items if item.kind == "attraction"]
    assert len(draft.days) == 7 and len(ids) == len(set(ids))
    assert any("Free time" in note for day in draft.days for note in day.notes)
