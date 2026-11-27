"""Mode A — LangGraph.

Agents are nodes in a StateGraph with shared state. Research and Logistics run in
parallel after parsing, join at scheduling, and a conditional edge after Review
either finalises or loops back through Revise for another pass.
"""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from planner import llm
from planner.agents import (
    MAX_REVISIONS, Draft, PlanContext, build_schedule, choose_hotel, estimate_budget,
    parse_request, research, review, revise,
)
from planner.data import Dataset, load_data
from planner.events import BUDGET, LOGISTICS, ORCHESTRATOR, RESEARCH, REVIEW, EventLog, Listener
from planner.schemas import (
    Budget, DayPlan, Directives, Hotel, Itinerary, Place, ReviewResult, Snapshot, TripRequest,
)


class PlanState(TypedDict, total=False):
    request_text: str
    request: TripRequest
    directives: Directives
    found: dict[str, list[Place]]
    hotel: Hotel
    days: list[DayPlan]
    budget: Budget
    review: ReviewResult
    revision: int
    snapshots: Annotated[list[Snapshot], operator.add]
    narrative: str | None


class _Nodes:
    """Node functions as methods so they share the dataset and event log."""

    def __init__(self, data: Dataset, log: EventLog) -> None:
        self.data, self.log = data, log

    def _context(self, state: PlanState) -> PlanContext:
        return PlanContext(request=state["request"], data=self.data, directives=state.get("directives", Directives()))

    def parse(self, state: PlanState) -> PlanState:
        self.log.emit(ORCHESTRATOR, "start", "Parsing the travel request")
        request = parse_request(state["request_text"])
        budget_text = f"AED {request.budget_aed:.0f}" if request.budget_aed else "none"
        self.log.emit(ORCHESTRATOR, "output", f"{request.days} days · budget {budget_text} · interests "
                      f"{[i.value for i in request.interests]} · {request.hotel_tier} hotel"
                      + (" · avoid crowds" if request.avoid_crowds else ""))
        return {"request": request, "directives": Directives(), "revision": 0}

    def research(self, state: PlanState) -> PlanState:
        self.log.emit(RESEARCH, "start", "Scoring attractions and restaurants against interests")
        found = research(self._context(state))
        top = found["attractions"][0].name if found["attractions"] else "none"
        self.log.emit(RESEARCH, "output", f"{len(found['attractions'])} attractions, {len(found['restaurants'])} "
                      f"restaurants shortlisted; top pick {top}")
        return {"found": found}

    def hotel(self, state: PlanState) -> PlanState:
        self.log.emit(LOGISTICS, "start", "Choosing an accommodation area")
        hotel = choose_hotel(self._context(state))
        self.log.emit(LOGISTICS, "output", f"{hotel.name} in {hotel.area} at AED {hotel.nightly_aed:.0f}/night")
        return {"hotel": hotel}

    def schedule(self, state: PlanState) -> PlanState:
        self.log.emit(LOGISTICS, "start", "Sequencing days geographically with travel legs")
        days = build_schedule(self._context(state), state["found"], state["hotel"])
        stops = sum(1 for day in days for item in day.items if item.kind == "attraction")
        areas = ", ".join(dict.fromkeys(day.area_focus for day in days))
        self.log.emit(LOGISTICS, "output", f"{len(days)} day plans, {stops} attraction stops, areas: {areas}")
        return {"days": days}

    def budget(self, state: PlanState) -> PlanState:
        self.log.emit(BUDGET, "start", "Estimating costs by category")
        budget = estimate_budget(self._context(state), state["hotel"], state["days"])
        status = "within budget" if budget.within_budget else f"over budget by AED {budget.total_aed - budget.budget_aed:.0f}"
        self.log.emit(BUDGET, "output", f"Total AED {budget.total_aed:.0f} ({status})")
        return {"budget": budget}

    def review(self, state: PlanState) -> PlanState:
        self.log.emit(REVIEW, "start", f"Validating plan (revision {state['revision']})")
        draft = Draft(hotel=state["hotel"], days=state["days"], budget=state["budget"])
        result = review(self._context(state), draft, state["revision"])
        codes = sorted({violation.code for violation in result.violations})
        self.log.emit(REVIEW, "output", "Approved" if result.passed else f"Rejected: {', '.join(codes)}")
        snapshot = Snapshot(revision=state["revision"], hotel=state["hotel"].name, total_aed=state["budget"].total_aed,
                            violations=codes, applied=list(state["directives"].applied))
        return {"review": result, "snapshots": [snapshot]}

    def revise(self, state: PlanState) -> PlanState:
        directives = revise(self._context(state), state["review"], state["hotel"])
        new_levers = directives.applied[len(state["directives"].applied):]
        self.log.emit(ORCHESTRATOR, "revision", "Revision requested: " + "; ".join(new_levers))
        return {"directives": directives, "revision": state["revision"] + 1}

    def finalize(self, state: PlanState) -> PlanState:
        self.log.emit(ORCHESTRATOR, "start", "Assembling the final itinerary")
        narrative = llm.complete(_narrative_prompt(state))
        self.log.emit(ORCHESTRATOR, "output", "Final itinerary ready" + (" with narrative summary" if narrative else ""))
        return {"narrative": narrative}


def route_after_review(state: PlanState) -> Literal["revise", "finalize"]:
    """Conditional edge: finish on approval or at the revision cap, otherwise loop back."""
    if state["review"].passed or state["revision"] >= MAX_REVISIONS:
        return "finalize"
    return "revise"


def build_graph(data: Dataset, log: EventLog) -> CompiledStateGraph:
    """Wire the five agents into a graph with parallel research, a conditional edge and a feedback loop."""
    nodes = _Nodes(data, log)
    graph = StateGraph(PlanState)
    for name in ("parse", "research", "hotel", "schedule", "budget", "review", "revise", "finalize"):
        graph.add_node(name, getattr(nodes, name))
    graph.add_edge(START, "parse")
    graph.add_edge("parse", "research")                # parallel fan-out
    graph.add_edge("parse", "hotel")
    graph.add_edge(["research", "hotel"], "schedule")  # join
    graph.add_edge("schedule", "budget")
    graph.add_edge("budget", "review")
    graph.add_conditional_edges("review", route_after_review, {"revise": "revise", "finalize": "finalize"})
    graph.add_edge("revise", "research")               # feedback loop
    graph.add_edge("revise", "hotel")
    graph.add_edge("finalize", END)
    return graph.compile()


def _narrative_prompt(state: PlanState) -> str:
    request, budget, result = state["request"], state["budget"], state["review"]
    highlights = [item.place.name for day in state["days"] for item in day.items if item.kind == "attraction"][:6]
    against = f" against a budget of AED {budget.budget_aed:.0f}" if budget.budget_aed else ""
    return (
        "Write 4-6 friendly sentences summarising this Dubai itinerary for the traveller. "
        f"Request: {request.raw_text!r}. Hotel: {state['hotel'].name} ({state['hotel'].area}). "
        f"Highlights: {', '.join(highlights)}. Total cost AED {budget.total_aed:.0f}{against}. "
        f"Review passed: {result.passed}. Unresolved issues: {[violation.message for violation in result.violations]}. "
        "Do not invent places or prices."
    )


def run_langgraph(text: str, listener: Listener | None = None) -> Itinerary:
    """Plan a trip with the LangGraph orchestration and return the shared Itinerary format."""
    data = load_data()
    log = EventLog(listener)
    final = build_graph(data, log).invoke({"request_text": text, "snapshots": []})
    return Itinerary(framework="langgraph", request=final["request"], hotel=final["hotel"], days=final["days"],
                     budget=final["budget"], review=final["review"], snapshots=final["snapshots"],
                     events=log.events, narrative=final.get("narrative"))
