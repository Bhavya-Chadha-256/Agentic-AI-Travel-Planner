# Implementation Plan

**Goal:** a Streamlit application that turns a natural-language Dubai trip request into a validated, budgeted day-by-day itinerary, produced by five specialised agents, runnable in two modes: LangGraph and CrewAI.

**Spec:** [Problem Statement](../Project%20Context/Problem%20Statement.md)
**Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md) · **Edge cases:** [EDGE_CASES.md](EDGE_CASES.md) · **Evaluation:** [EVALUATION.md](EVALUATION.md)

## Guiding decisions

| Decision | Why |
|---|---|
| All agent logic is plain Python in `planner/agents.py`; both frameworks wrap the *same* functions | Lets the two modes be compared fairly, keeps the demo deterministic and testable without an LLM |
| Curated JSON dataset (`data/dubai.json`) is the only data source at runtime | Reliable demos; external APIs are documented as the extension path, not a dependency |
| LLM is optional and used only for the narrative summary (LangGraph) and for driving the crew (CrewAI) | Spec asks for a configurable provider; the planning itself must not depend on it |
| Rule-based review with a hard cap of 3 revisions | Guarantees the demo shows at least one detected and fixed violation, and never loops forever |

## Build order

| # | Task | Deliverable | Done when | Status |
|---|---|---|---|---|
| 1 | Data + schemas | `data/dubai.json`, `planner/schemas.py`, `planner/data.py` | `load_data()` returns validated `Place`/`Hotel` objects | ✅ |
| 2 | Agents | `planner/agents.py`: `parse_request`, `research`, `logistics`, `budget`, `review`, `revise` | `tests/test_agents.py` passes | ✅ |
| 3 | LangGraph mode | `planner/langgraph_mode.py`: StateGraph with parallel fan-out, conditional edge, revision loop | Tight-budget request produces ≥2 snapshots then passes | ✅ |
| 4 | CrewAI mode | `planner/crewai_mode.py`: 5 role agents, 6 tools, sequential tasks with async research | Crew builds without a key; runs end-to-end with one | ✅ |
| 5 | Streamlit UI | `app.py`: request box, mode switch, live agent trace, itinerary / budget / review tabs | Spec example runs in the browser | ✅ |
| 6 | Docs + evaluation | `README.md`, `docs/EVALUATION.md` with real run output | Evaluation table filled from actual runs | ✅ |
| 7 | Traveller-facing dashboard | `planner/ui.py`, `app.py`, `.streamlit/config.toml`: composer, route map, timelines, budget, checks, tips, download | Verified in a real browser; no engine names on the page | ✅ |
| 8 | Live data with fallbacks | `planner/config.py`, `planner/tools/{weather,routes,places}.py`, start-date parsing, weather notes | Each source has disabled / success / failure tests; plan always completes | ✅ |
| 9 | Tooling and docs | `cli.py`, `planner/compare.py`, `scripts/evaluate.py`, CI, `pyproject.toml`, `.env.example`, user guide, data sources, deployment, framework comparison | CI green; `python scripts/evaluate.py` reproduces the evaluation table | ✅ |

## Roadmap

Live hotel/ticket booking, real-time prices, Google Places/Routes and weather integrations. Each has a named hook in [ARCHITECTURE.md](ARCHITECTURE.md#extension-points) so it can be added without restructuring.
