# Dubai AI Travel Planner — Multi-Agent Systems

**Live app:** https://agentic-ai-development-travel-planner.streamlit.app/

Turns a natural-language travel request into a personalised, budget-checked, day-by-day Dubai itinerary, produced by five specialised AI agents working together. The same planning workflow runs under two multi-agent frameworks, **LangGraph** and **CrewAI**, and both return the same structured itinerary so their orchestration styles can be compared side by side.

> *"Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places."*

→ A 4-day plan based in Deira (budget tier, metro-connected), 12 stops across Al Fahidi, Bur Dubai and Jumeirah, every crowded venue filtered out, lunch and dinner each day, metro/taxi legs with RTA fares, and a category-wise budget of **AED 1,198** — approved by the Review agent on the first pass.

## What it does

| Capability | How |
|---|---|
| Understands free-text requests | Orchestrator extracts days, budget (AED or USD), interests, hotel tier, crowd preference and group size; missing details become visible assumptions |
| Researches the destination | Destination Research agent scores a curated dataset of Dubai attractions and restaurants against the traveller's interests, ratings and crowd levels |
| Plans logistics | Logistics agent picks an accommodation area, groups stops by neighbourhood, sequences each day by nearest neighbour, respects opening hours, and attaches walk / metro / taxi legs with durations and fares |
| Budgets in AED | Budget agent prices accommodation, food, transport and activities, marks each line as *verified* or *estimated*, and proposes concrete cheaper alternatives when the plan overshoots |
| Validates and revises | Review agent checks budget compliance, schedule feasibility, preference alignment, duplicates and missing information, then sends revision directives (cheaper hotel, prefer free attractions, cap meals, fewer stops) back upstream — up to three rounds |
| Knows the weather | Give a start date and each day carries the Open-Meteo forecast (or the month's typical highs further out), with hot-day and rain advice |
| Uses live data when available | Google Routes travel times and OpenStreetMap restaurants plug in behind a switch; every source falls back to the curated dataset |
| Shows its work | The app narrates what it is doing as it plans, lists the checks the plan passed, and tells the story of how the plan changed when it had to be tuned |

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

### Command line

```bash
python cli.py "Plan a 4-day trip to Dubai with AED 5,000, I love culture and beaches"
python cli.py "..." --engine both --format json     # run both engines and compare
python cli.py "..." --format markdown > trip.md
python scripts/evaluate.py                          # reproduce the evaluation table
```

### Live data (optional)

Weather is on by default and needs no key. Set `USE_LIVE_APIS=true` (plus `GOOGLE_MAPS_API_KEY` for routes) to pull Google Routes travel times and OpenStreetMap restaurants; see [`.env.example`](.env.example). Everything falls back to the curated dataset.

### Tests

```bash
pytest           # parsing, scheduling, budgeting, review loop, graph topology, crew structure, live-data fallbacks, CLI
```

CI runs the suite and a headless run of the app on every push.

## Example requests to try

| Request | What you'll see |
|---|---|
| The spec example above | Approved on the first review, AED 1,198 of AED 5,000 |
| *3 days, AED 1,200, culture and beaches* | Review rejects (over budget) → hotel capped → **approved at AED 903** |
| *5 days, AED 300, culture* | Three revisions bring AED 2,602 down to AED 1,794; still over, so the plan ships with three priced alternatives |
| *7 days for 4 people, AED 12,000, beaches, nature, adventure* | Group pricing (2 rooms, ×4 food and tickets); AED 15,343 first draft tuned to **AED 9,890** and approved |
| *Dubai trip, I like beaches* (no days, no budget) | Assumes 3 days, skips the budget check and says so |
| *10-day trip* or *Abu Dhabi* | Friendly scope message, no crash |

## Data

A curated dataset in `data/dubai.json`: attractions across eight neighbourhoods, restaurants, hotels in three tiers, DXB airport, and RTA metro and taxi fares. Every priced item carries a provenance tag (`verified` with a source URL, `api` from a live service, or `estimated`), and the budget shows that tag per category so the traveller can see what is confirmed and what is an estimate. Live sources — Open-Meteo weather, Google Routes, OpenStreetMap — are described in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md); the planner always completes from the local dataset.

## Project layout

```
app.py                      Traveller-facing Streamlit app
cli.py                      Command-line planner (text / JSON / Markdown, engine comparison)
planner/
  schemas.py                Pydantic models shared by all agents and both modes
  data.py                   Dataset loader and validation
  config.py                 Runtime settings (live data switches, keys, timeouts)
  agents.py                 The five agents as plain functions (parse, research, logistics, budget, review, revise)
  langgraph_mode.py         Mode A: StateGraph with parallel fan-out, conditional routing, feedback loop
  crewai_mode.py            Mode B: role agents, tools, async tasks, delegation, feedback re-briefing
  tools/                    Live data: weather (Open-Meteo), routes (Google), places (OpenStreetMap)
  ui.py                     Theme, map, timeline, charts, checks, tips, export
  events.py                 Agent execution trace
  llm.py                    Configurable LLM provider
  compare.py                Run both engines, collect metrics
data/dubai.json             Curated Dubai dataset and RTA fares
scripts/evaluate.py         Reproduces the evaluation table
tests/                      Agents, both engines, live-data fallbacks, CLI
docs/                       Architecture, data sources, user guide, deployment, framework comparison, plan, edge cases, evaluation
.github/workflows/ci.yml    Tests + headless app run on every push
```

## Documentation

- [Problem statement](Project%20Context/Problem%20Statement.md)
- [User guide](docs/USER_GUIDE.md) — how to use the app and read a plan
- [Architecture](docs/ARCHITECTURE.md) — layers, shared state, live data, entry points
- [Framework comparison](docs/FRAMEWORK_COMPARISON.md) — LangGraph and CrewAI side by side
- [Data sources](docs/DATA_SOURCES.md) — dataset, live sources, provenance, estimation rules
- [Deployment](docs/DEPLOYMENT.md) — Streamlit Cloud, secrets, local and Docker
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Edge cases](docs/EDGE_CASES.md) — inputs the spec implies and how each is handled
- [Evaluation](docs/EVALUATION.md) — success criteria and measured results
- [Changelog](CHANGELOG.md)

## Tech stack

Python 3.11 · LangGraph · CrewAI · Pydantic v2 · Streamlit · pytest · configurable LLM provider (Anthropic by default)
