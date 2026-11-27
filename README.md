# Dubai AI Travel Planner — Multi-Agent Systems

**Live app:** https://agentic-ai-development-travel-planner.streamlit.app/

Turns a natural-language travel request into a personalised, budget-checked, day-by-day Dubai itinerary, produced by five specialised AI agents working together. The same planning workflow runs under two multi-agent frameworks, **LangGraph** and **CrewAI**, and both return the same structured itinerary so their orchestration styles can be compared side by side.

> *"Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places."*

→ A 4-day plan based in Deira (budget tier, metro-connected), 10 attraction stops across Al Fahidi, Al Seef, Jumeirah and the Marina, every crowded venue filtered out, lunch and dinner each day, metro/taxi legs with RTA fares, and a category-wise budget of **AED 1,290** — approved by the Review agent on the first pass.

## What it does

| Capability | How |
|---|---|
| Understands free-text requests | Orchestrator extracts days, budget (AED or USD), interests, hotel tier, crowd preference and group size; missing details become visible assumptions |
| Researches the destination | Destination Research agent scores a curated dataset of Dubai attractions and restaurants against the traveller's interests, ratings and crowd levels |
| Plans logistics | Logistics agent picks an accommodation area, groups stops by neighbourhood, sequences each day by nearest neighbour, respects opening hours, and attaches walk / metro / taxi legs with durations and fares |
| Budgets in AED | Budget agent prices accommodation, food, transport and activities, marks each line as *verified* or *estimated*, and proposes concrete cheaper alternatives when the plan overshoots |
| Validates and revises | Review agent checks budget compliance, schedule feasibility, preference alignment, duplicates and missing information, then sends revision directives (cheaper hotel, prefer free attractions, cap meals, fewer stops) back upstream — up to three rounds |
| Shows its work | The UI streams which agent is running and what it produced, and a revisions table shows how the plan changed after each review |

## Agents

```
          ┌──────────────┐
          │  Orchestrator│  parse request → constraints
          └──────┬───────┘
         ┌───────┴────────┐            parallel
         ▼                ▼
 ┌──────────────┐  ┌──────────────┐
 │  Research    │  │  Logistics   │
 └──────┬───────┘  └──────┬───────┘
        └────────┬────────┘            join
                 ▼
          Schedule → Budget → Review ──pass──▶ Final itinerary
                                 │
                              revise (≤3) ──▶ back to Research + Logistics
```

| Agent | Responsibility |
|---|---|
| **Orchestrator** | Understands the request, extracts constraints, coordinates the specialists, assembles the final itinerary and narrative |
| **Destination Research** | Recommends attractions, restaurants and neighbourhoods for the traveller's interests and preferences |
| **Logistics** | Suggests accommodation areas, estimates distances, travel times and fares, and orders activities geographically |
| **Budget** | Estimates costs by category, totals them, and recommends alternatives when over budget |
| **Review** | Validates the complete itinerary and requests revisions when it fails a check |

## Two frameworks, one itinerary

| | **LangGraph** (`planner/langgraph_mode.py`) | **CrewAI** (`planner/crewai_mode.py`) |
|---|---|---|
| Model | Agents as nodes in a `StateGraph` with shared `PlanState` | Role-based `Agent`s with goals, backstories and tools |
| Parallelism | `parse → research` and `parse → hotel` fan out and join at `schedule` | Research and hotel tasks run with `async_execution=True` |
| Decisions | Conditional edge after `review`: finalise or revise | The Quality Reviewer can delegate; the runner re-briefs the crew with feedback |
| Feedback loop | `revise → research/hotel` edges form an explicit cycle | Crew is re-kicked with the reviewer's directives until it passes |
| LLM | Optional (used for the narrative summary) | Required (drives the agents' tool use) |
| Output | `Itinerary` | `Itinerary` — identical schema |

Both modes call the same agent functions in `planner/agents.py`; the frameworks differ only in *how* they coordinate them. That is the point of the comparison: with identical specialists and data, LangGraph gives explicit, inspectable control flow, while CrewAI gives autonomous role-driven collaboration.

## Run it

```bash
# Python 3.11
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Then set your days, budget, interests and hotel style (or describe the trip in your own words) and click **Plan my trip**. You'll get a route map, a day-by-day timeline with travel legs and fares, a budget breakdown, the checks the plan passed, travel tips and a downloadable itinerary.

The traveller-facing page runs on the LangGraph orchestration. To run the same request through the CrewAI crew instead, open the app with `?engine=crew` in the URL (an LLM key must be configured).

### Configure an LLM (optional for LangGraph, required for CrewAI)

Set two environment variables, or add them under *Settings → Secrets* on Streamlit Cloud:

```
LLM_MODEL=anthropic/claude-sonnet-4-5      # provider/model; also openai/..., groq/..., gemini/...
ANTHROPIC_API_KEY=sk-ant-...                # key for the chosen provider
```

### Tests

```bash
pytest -q        # 18 tests: parsing, scheduling, budgeting, review loop, graph topology, crew structure
```

## Example requests to try

| Request | What you'll see |
|---|---|
| The spec example above | Approved on the first review, AED 1,290 of AED 5,000 |
| *3 days, AED 1,200, culture and beaches* | Review rejects (over budget) → hotel capped → **approved at AED 937** |
| *5 days, AED 300, culture* | Three revisions bring AED 2,882 down to AED 1,486; still over, so the plan ships with three priced alternatives |
| *7 days for 4 people, AED 12,000, beaches, nature, adventure* | Group pricing (2 rooms, ×4 food and tickets), AED 11,559 approved |
| *10-day trip* or *Abu Dhabi* | Friendly scope message, no crash |

## Data

A curated dataset in `data/dubai.json`: 21 attractions across 8 neighbourhoods, 12 restaurants, 6 hotels in three tiers, DXB airport, and RTA metro and taxi fares. Every priced item carries a provenance tag (`verified` with a source URL, or `estimated`), and the budget table shows that tag per category so the traveller can see what is confirmed and what is an estimate. External sources (Google Places, Google Routes, Amadeus, Open-Meteo) attach at the extension points listed in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#extension-points); the planner always completes from the local dataset.

## Project layout

```
app.py                      Streamlit UI: request box, framework switch, live agent trace, result tabs
planner/
  schemas.py                Pydantic models shared by all agents and both modes
  data.py                   Dataset loader and validation
  agents.py                 The five agents as plain functions (parse, research, logistics, budget, review, revise)
  langgraph_mode.py         Mode A: StateGraph with parallel fan-out, conditional routing, feedback loop
  crewai_mode.py            Mode B: role agents, tools, async tasks, delegation, feedback re-briefing
  events.py                 Agent execution trace
  llm.py                    Configurable LLM provider
data/dubai.json             Curated Dubai dataset and RTA fares
tests/                      Unit tests for agents and both orchestration modes
docs/                       Architecture, implementation plan, edge cases, evaluation
Project Context/            Problem statement
```

## Documentation

- [Problem statement](Project%20Context/Problem%20Statement.md)
- [Architecture](docs/ARCHITECTURE.md) — layers, shared state, framework comparison, extension points
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Edge cases](docs/EDGE_CASES.md) — inputs the spec implies and how each is handled
- [Evaluation](docs/EVALUATION.md) — success criteria and measured results

## Tech stack

Python 3.11 · LangGraph · CrewAI · Pydantic v2 · Streamlit · pytest · configurable LLM provider (Anthropic by default)
