import pytest

from planner.agents import MAX_REVISIONS
from planner.crewai_mode import LLMNotConfiguredError, PlanningSession, build_crew, make_tools, run_crewai
from planner.data import load_data
from planner.events import BUDGET, LOGISTICS, ORCHESTRATOR, RESEARCH, REVIEW, EventLog
from planner.langgraph_mode import build_graph, run_langgraph

SPEC_EXAMPLE = ("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural "
                "attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places.")


def test_graph_has_parallel_fanout_and_feedback_loop():
    graph = build_graph(load_data(), EventLog()).get_graph()
    edges = {(edge.source, edge.target) for edge in graph.edges}
    assert {("parse", "research"), ("parse", "hotel"), ("revise", "research"), ("revise", "hotel")} <= edges
    assert ("review", "revise") in edges and ("review", "finalize") in edges


def test_langgraph_spec_example_passes_first_review():
    itinerary = run_langgraph(SPEC_EXAMPLE)
    assert itinerary.framework == "langgraph" and len(itinerary.days) == 4
    assert itinerary.review.passed and len(itinerary.snapshots) == 1
    assert {event.agent for event in itinerary.events} >= {ORCHESTRATOR, RESEARCH, LOGISTICS, BUDGET, REVIEW}


def test_langgraph_tight_budget_revises_then_passes():
    itinerary = run_langgraph("Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.")
    assert len(itinerary.snapshots) >= 2
    assert "OVER_BUDGET" in itinerary.snapshots[0].violations
    assert itinerary.review.passed and itinerary.budget.within_budget


def test_langgraph_impossible_budget_stops_at_cap():
    itinerary = run_langgraph("Plan a 5-day trip to Dubai with a budget of AED 300. I like culture.")
    assert itinerary.review.passed is False and itinerary.review.revision == MAX_REVISIONS
    assert itinerary.budget.alternatives


def test_crewai_tools_write_to_session_in_order():
    session = PlanningSession(data=load_data(), log=EventLog())
    tools = make_tools(session)
    assert tools["research"].run() .startswith("ERROR")
    tools["parse"].run(SPEC_EXAMPLE)
    for name in ("research", "hotel", "schedule", "budget", "review"):
        tools[name].run()
    assert session.review is not None and session.budget.total_aed > 0


def test_crew_has_five_agents_and_async_research(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    crew = build_crew(PlanningSession(data=load_data(), log=EventLog()))
    assert len(crew.agents) == 5 and len(crew.tasks) == 7
    assert crew.tasks[1].async_execution and crew.tasks[2].async_execution
    assert sum(agent.allow_delegation for agent in crew.agents) == 1


def test_crewai_without_key_raises(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(LLMNotConfiguredError):
        run_crewai(SPEC_EXAMPLE)
