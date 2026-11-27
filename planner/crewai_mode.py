"""Mode B — CrewAI.

Five role-based agents with goals, backstories and tools. Each tool wraps the same
agent function LangGraph uses and stores its result on a shared PlanningSession, so
the crew's collaboration produces the identical Itinerary structure. Research and
hotel-selection tasks run asynchronously; the Review agent may delegate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from crewai import LLM, Agent, Crew, Process, Task
from crewai.tools import tool

from planner import llm
from planner.agents import (
    MAX_REVISIONS, Draft, PlanContext, build_schedule, choose_hotel, estimate_budget,
    parse_request, research, review, revise,
)
from planner.data import Dataset, load_data
from planner.events import BUDGET, LOGISTICS, ORCHESTRATOR, RESEARCH, REVIEW, EventLog, Listener
from planner.schemas import Budget, DayPlan, Directives, Hotel, Itinerary, Place, ReviewResult, Snapshot, TripRequest


class LLMNotConfiguredError(RuntimeError):
    """CrewAI mode needs an LLM provider key."""


@dataclass
class PlanningSession:
    """Shared working memory for the crew. Tools write here; the runner reads it."""

    data: Dataset
    log: EventLog
    request: TripRequest | None = None
    directives: Directives = field(default_factory=Directives)
    found: dict[str, list[Place]] | None = None
    hotel: Hotel | None = None
    days: list[DayPlan] | None = None
    budget: Budget | None = None
    review: ReviewResult | None = None
    snapshots: list[Snapshot] = field(default_factory=list)

    def context(self) -> PlanContext:
        return PlanContext(request=self.request, data=self.data, directives=self.directives)


def _parse_tool(session: PlanningSession) -> object:
    @tool("parse_travel_request")
    def parse_travel_request(text: str) -> str:
        """Extract days, budget (AED), interests, hotel tier and crowd preference from the traveller's request."""
        session.log.emit(ORCHESTRATOR, "start", "Parsing the travel request")
        session.request = parse_request(text)
        session.log.emit(ORCHESTRATOR, "output", f"{session.request.days} days, budget {session.request.budget_aed}, "
                         f"interests {[i.value for i in session.request.interests]}")
        return session.request.model_dump_json(exclude={"raw_text"})

    return parse_travel_request


def _research_and_hotel_tools(session: PlanningSession) -> dict[str, object]:
    @tool("research_places")
    def research_places() -> str:
        """Shortlist Dubai attractions and restaurants matching the parsed interests. Run after parse_travel_request."""
        if not session.request:
            return "ERROR: run parse_travel_request first"
        session.log.emit(RESEARCH, "start", "Scoring attractions and restaurants")
        session.found = research(session.context())
        names = [place.name for place in session.found["attractions"][:8]]
        session.log.emit(RESEARCH, "output", f"{len(session.found['attractions'])} attractions shortlisted")
        return json.dumps({"top_attractions": names, "restaurants": len(session.found["restaurants"])})

    @tool("choose_hotel_area")
    def choose_hotel_area() -> str:
        """Pick the best accommodation for the traveller's tier and interests. Run after parse_travel_request."""
        if not session.request:
            return "ERROR: run parse_travel_request first"
        session.log.emit(LOGISTICS, "start", "Choosing an accommodation area")
        session.hotel = choose_hotel(session.context())
        session.log.emit(LOGISTICS, "output", f"{session.hotel.name} at AED {session.hotel.nightly_aed:.0f}/night")
        return session.hotel.model_dump_json(include={"name", "area", "tier", "nightly_aed"})

    return {"research": research_places, "hotel": choose_hotel_area}


def _downstream_tools(session: PlanningSession) -> dict[str, object]:  # craftsman-ignore: PY002
    @tool("build_day_schedule")
    def build_day_schedule() -> str:
        """Sequence the shortlisted places into day plans with meals and travel legs. Needs research and hotel first."""
        if not (session.found and session.hotel):
            return "ERROR: run research_places and choose_hotel_area first"
        session.log.emit(LOGISTICS, "start", "Sequencing days geographically")
        session.days = build_schedule(session.context(), session.found, session.hotel)
        summary = {f"day {day.day}": [item.place.name for item in day.items] for day in session.days}
        session.log.emit(LOGISTICS, "output", f"{len(session.days)} day plans built")
        return json.dumps(summary)

    @tool("estimate_trip_budget")
    def estimate_trip_budget() -> str:
        """Price the schedule by category in AED and propose alternatives if over budget. Needs the schedule first."""
        if not session.days:
            return "ERROR: run build_day_schedule first"
        session.log.emit(BUDGET, "start", "Estimating costs by category")
        session.budget = estimate_budget(session.context(), session.hotel, session.days)
        session.log.emit(BUDGET, "output", f"Total AED {session.budget.total_aed:.0f}, within budget: {session.budget.within_budget}")
        return session.budget.model_dump_json()

    @tool("review_itinerary")
    def review_itinerary() -> str:
        """Validate budget, schedule, preferences, duplicates and completeness. Needs the budget first."""
        if not session.budget:
            return "ERROR: run estimate_trip_budget first"
        session.log.emit(REVIEW, "start", "Validating the plan")
        draft = Draft(hotel=session.hotel, days=session.days, budget=session.budget)
        session.review = review(session.context(), draft, len(session.snapshots))
        codes = sorted({violation.code for violation in session.review.violations})
        session.log.emit(REVIEW, "output", "Approved" if session.review.passed else f"Rejected: {codes}")
        return session.review.model_dump_json()

    return {"schedule": build_day_schedule, "budget": estimate_trip_budget, "review": review_itinerary}


def make_tools(session: PlanningSession) -> dict[str, object]:
    """Six tools, each bound to the session by closure and returning a compact JSON summary."""
    return {"parse": _parse_tool(session), **_research_and_hotel_tools(session), **_downstream_tools(session)}


def _agents(tools: dict[str, object], model: LLM) -> dict[str, Agent]:  # craftsman-ignore: WARN-PY001
    common = {"llm": model, "verbose": False, "max_iter": 4}
    return {
        "orchestrator": Agent(role="Trip Orchestrator", tools=[tools["parse"]], allow_delegation=False,
                              goal="Understand the traveller's request, coordinate the specialists and assemble the final itinerary",
                              backstory="A seasoned Dubai travel coordinator who turns vague wishes into precise constraints.", **common),
        "researcher": Agent(role="Destination Research Specialist", tools=[tools["research"]], allow_delegation=False,
                            goal="Find the attractions, food and neighbourhoods that best fit the traveller's interests",
                            backstory="Knows every souk, beach and museum in Dubai and which ones get crowded.", **common),
        "logistics": Agent(role="Logistics Planner", tools=[tools["hotel"], tools["schedule"]], allow_delegation=False,
                           goal="Choose where to stay and sequence each day so travel time is minimal and realistic",
                           backstory="Thinks in metro zones, taxi fares and opening hours.", **common),
        "budgeter": Agent(role="Budget Analyst", tools=[tools["budget"]], allow_delegation=False,
                          goal="Price the plan in AED by category and suggest cheaper alternatives when it overshoots",
                          backstory="Has priced hundreds of Dubai trips against RTA fares and published ticket prices.", **common),
        "reviewer": Agent(role="Quality Reviewer", tools=[tools["review"]], allow_delegation=True,
                          goal="Reject any plan that breaks the budget, the schedule or the traveller's preferences",
                          backstory="The last line of defence before the itinerary reaches the traveller.", **common),
    }


def _tasks(agents: dict[str, Agent]) -> list[Task]:  # craftsman-ignore: WARN-PY001
    parse_task = Task(description="Parse this travel request with your tool: {request_text}. Feedback from the previous review: {feedback}",
                      expected_output="The parsed constraints as JSON", agent=agents["orchestrator"])
    research_task = Task(description="Shortlist attractions and restaurants with your tool.", expected_output="Top attractions as JSON",
                         agent=agents["researcher"], context=[parse_task], async_execution=True)
    hotel_task = Task(description="Choose the hotel with your tool.", expected_output="The chosen hotel as JSON",
                      agent=agents["logistics"], context=[parse_task], async_execution=True)
    schedule_task = Task(description="Build the day-by-day schedule with your tool.", expected_output="Day plans as JSON",
                         agent=agents["logistics"], context=[research_task, hotel_task])
    budget_task = Task(description="Estimate the budget with your tool.", expected_output="Budget breakdown as JSON",
                       agent=agents["budgeter"], context=[schedule_task])
    review_task = Task(description="Review the itinerary with your tool and state whether it passes.",
                       expected_output="Review result as JSON", agent=agents["reviewer"], context=[budget_task])
    synthesis_task = Task(description="Write a 4-6 sentence friendly summary of the final itinerary for the traveller, "
                          "mentioning the hotel, highlights, total cost in AED and any unresolved issues. Do not invent places.",
                          expected_output="A short narrative paragraph", agent=agents["orchestrator"],
                          context=[schedule_task, budget_task, review_task])
    return [parse_task, research_task, hotel_task, schedule_task, budget_task, review_task, synthesis_task]


def build_crew(session: PlanningSession, model: LLM | None = None) -> Crew:
    """Five role agents and seven tasks; research and hotel selection execute asynchronously."""
    agents = _agents(make_tools(session), model or LLM(model=llm.model_name()))
    return Crew(agents=list(agents.values()), tasks=_tasks(agents), process=Process.sequential, verbose=False,
                step_callback=lambda step: session.log.emit("Crew", "output", _describe_step(step)))


def _describe_step(step: object) -> str:
    tool_name = getattr(step, "tool", None)
    if tool_name:
        return f"agent used tool {tool_name}"
    text = getattr(step, "text", None) or getattr(step, "output", None) or ""
    return str(text)[:120] or "agent step"


def describe_crew() -> list[dict[str, str]]:
    """Static blueprint of the crew for display when no LLM key is configured."""
    return [
        {"agent": "Trip Orchestrator", "tools": "parse_travel_request", "tasks": "parse, synthesis"},
        {"agent": "Destination Research Specialist", "tools": "research_places", "tasks": "research (async)"},
        {"agent": "Logistics Planner", "tools": "choose_hotel_area, build_day_schedule", "tasks": "hotel (async), schedule"},
        {"agent": "Budget Analyst", "tools": "estimate_trip_budget", "tasks": "budget"},
        {"agent": "Quality Reviewer (can delegate)", "tools": "review_itinerary", "tasks": "review"},
    ]


def _fill_gaps(session: PlanningSession) -> None:
    """If an agent skipped a tool, run the corresponding function so the result is still complete."""
    if session.found is None:
        session.log.emit(ORCHESTRATOR, "error", "research tool not called by the crew; computed deterministically")
        session.found = research(session.context())
    if session.hotel is None:
        session.log.emit(ORCHESTRATOR, "error", "hotel tool not called by the crew; computed deterministically")
        session.hotel = choose_hotel(session.context())
    if session.days is None:
        session.log.emit(ORCHESTRATOR, "error", "schedule tool not called by the crew; computed deterministically")
        session.days = build_schedule(session.context(), session.found, session.hotel)
    if session.budget is None:
        session.log.emit(ORCHESTRATOR, "error", "budget tool not called by the crew; computed deterministically")
        session.budget = estimate_budget(session.context(), session.hotel, session.days)


def _feedback(session: PlanningSession) -> str:
    issues = "; ".join(violation.message for violation in session.review.violations)
    return "; ".join(session.directives.applied) + ". Violations: " + issues


def run_crewai(text: str, listener: Listener | None = None) -> Itinerary:
    """Plan a trip with the CrewAI orchestration. Re-kicks the crew with feedback until review passes."""
    if not llm.is_configured():
        raise LLMNotConfiguredError("CrewAI mode needs an LLM key (set LLM_MODEL and the provider's API key).")
    session = PlanningSession(data=load_data(), log=EventLog(listener))
    session.request = parse_request(text)  # scope errors surface before any LLM call
    feedback, output = "none", ""
    for revision in range(MAX_REVISIONS + 1):
        session.found = session.hotel = session.days = session.budget = session.review = None
        output = build_crew(session).kickoff(inputs={"request_text": text, "feedback": feedback})
        _fill_gaps(session)
        draft = Draft(hotel=session.hotel, days=session.days, budget=session.budget)
        session.review = review(session.context(), draft, revision)
        codes = sorted({violation.code for violation in session.review.violations})
        session.snapshots.append(Snapshot(revision=revision, hotel=session.hotel.name, total_aed=session.budget.total_aed,
                                          violations=codes, applied=list(session.directives.applied)))
        if session.review.passed or revision == MAX_REVISIONS:
            break
        session.directives = revise(session.context(), session.review, session.hotel)
        feedback = _feedback(session)
        session.log.emit(ORCHESTRATOR, "revision", f"Re-running crew with feedback: {feedback[:140]}")
    return Itinerary(framework="crewai", request=session.request, hotel=session.hotel, days=session.days,
                     budget=session.budget, review=session.review, snapshots=session.snapshots,
                     events=session.log.events, narrative=str(getattr(output, "raw", output))[:2000])
