# Architecture — Dubai AI Travel Planner

**Status:** Design baseline for the build · **Spec:** [Problem Statement](Project%20Context/Problem%20Statement.md) · **Frontend:** [FRONTEND_DESIGN.md](FRONTEND_DESIGN.md) · **Data sources:** [Research.md](Research.md)

---

## 1. Purpose and scope

The system turns a natural-language travel request into a personalised, budget-conscious, practical Dubai itinerary. Five specialised agents share the work: an Orchestrator, a Destination Research agent, a Logistics agent, a Budget agent and a Review agent. They run as nodes in a **LangGraph** state graph, with shared state, parallel research, conditional routing and a review-feedback loop that revises the plan.

### 1.1 Goals

| # | Goal | Source in spec |
|---|---|---|
| G1 | Accept a free-text request and produce a structured, day-by-day Dubai itinerary with timings | Success criterion 1 |
| G2 | Show meaningful collaboration between specialised agents through shared state | Success criterion 2 |
| G3 | Produce realistic schedules (travel times, opening hours) and estimated budgets in AED | Success criterion 3 |
| G4 | Detect at least one constraint violation and revise the plan to fix it | Success criterion 4 |
| G5 | Show which agent is running, what it produced, the shared state, and how the plan changed during review | Success criterion 5 |
| G6 | Distinguish verified information, API-derived results and estimates | Data integration approach |
| G7 | Keep working when external APIs are unavailable | Data integration approach |

### 1.2 Scope

- Dubai only; trips of 1–7 days; all amounts in AED; flights excluded from the budget.
- Recommendations for attractions, restaurants, accommodation areas, transport and costs.
- Out of scope: live hotel bookings, ticket purchases, guaranteed real-time prices.

### 1.3 Example

> *Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places.*

Output: four day plans with timed stops, a hotel area, transport legs with durations and fares, a category-wise budget, alternatives if the plan is over budget, and the list of checks the final plan passed.

---

## 2. Architectural principles

1. **Agents reason; tools calculate.** LLM agents interpret the request, weigh preferences and explain choices. Every number the traveller sees (distances, durations, fares, prices, totals) comes from deterministic, typed tools. Budgets and schedules stay correct and testable while the agents stay genuinely agentic.
2. **A framework-independent domain core.** Schemas, tools, prompts and validation rules live in a core that does not import LangGraph. The graph wires agents together; it holds no business rules. Agent logic can be unit-tested without running the graph.
3. **Typed contracts at every boundary.** Every agent input and output is a Pydantic model, validated before the next node reads it.
4. **Validation is rule-based and authoritative.** The Review agent's verdict comes from deterministic checks. The LLM may add a qualitative critique, but it cannot pass a plan that the rules fail.
5. **Bounded feedback loop.** The review–revise cycle has a hard cap (3 revisions) and a fixed escalation order for fixes, so it always ends with an approved plan or a best-effort plan with clear alternatives.
6. **Degrade, never fail.** Every external source has a local fallback, and every agent has a deterministic baseline policy. A missing LLM key or an API outage reduces richness, not availability.
7. **Provenance on every fact.** Each price, duration and place record carries `verified`, `api` or `estimated`.
8. **Observable by design.** Every node emits structured events; the UI and the logs read the same event stream.
9. **The traveller never sees the machinery.** The frontend speaks in plain words; framework and agent names stay in the code and docs (see `FRONTEND_DESIGN.md`).

---

## 3. System context

The system has two time horizons. A **build step** gathers Dubai data once from open sources into a local dataset, paced to each provider's limits. The **run time** answers traveller requests from that dataset and calls only two live services, both with offline fallbacks.

```mermaid
flowchart LR
    subgraph Build["Build time (scripts/build_dataset.py)"]
        osm[OpenStreetMap<br/>via Overpass mirror] --> builder[Dataset builder]
        nom[Nominatim] --> builder
        wiki[Wikidata + Wikipedia<br/>+ page views] --> builder
        osrm[OSRM table service] --> builder
        manual[Hand-checked facts<br/>RTA fares, tickets, hotel rates] --> builder
    end
    builder --> data[(data/dubai.json<br/>data/travel_times.json)]

    traveller([Traveller]) -->|request in plain words| ui[Streamlit app]
    ui -->|run_plan| core[Planner service]
    core --> graph[LangGraph state graph]
    graph --> agents[Five agents + tools]
    agents --> data
    agents -.live, cached.-> weather[Open-Meteo]
    agents -.live, cached.-> fx[Frankfurter]
    agents -.optional key.-> routes[Google Routes API]
    agents -.optional key.-> llm[Configurable LLM provider]
    graph -->|events| ui
```

| External system | When | Role | Required? | Fallback |
|---|---|---|---|---|
| OpenStreetMap (Overpass mirror) | Build | Attractions, restaurants, hotels, metro stations with coordinates and tags | Yes, at build | Previous dataset in the repo |
| Nominatim | Build | Coordinates for hand-added places | No | Coordinates entered by hand |
| Wikidata + Wikipedia | Build | Descriptions, official links, images, page-view popularity | No | Short description written by hand |
| OSRM table service | Build | Road distance and duration between every pair of places | No | Distance estimate (§5.4) |
| RTA website, official venue sites | Build (manual) | Metro and taxi fares, ticket prices, typical hotel rates | Yes (stored in dataset) | — |
| Open-Meteo | Run | Forecast (≤ 16 days ahead) or typical weather for the travel month | No | Monthly typical values stored at build |
| Frankfurter | Run | Convert non-AED budgets | No | Fixed USD peg 3.6725 |
| Google Routes | Run | Live traffic and public-transport legs | No (key) | Travel-time table, then estimate |
| LLM provider (default Anthropic `claude-opus-5-5`) | Run | Request understanding, recommendation reasoning, critique, narrative | No (key) | Rule-based parser and ranking; no narrative |

No hotel-rate API is used: the only candidate (Amadeus self-service) no longer offers a reachable free tier ([Research.md §4.1](Research.md)). Hotel rates are typical ranges marked `estimated`.

---

## 4. Logical architecture

```mermaid
flowchart TB
    subgraph Presentation
        app[app.py<br/>page flow]
        uikit[planner/ui.py<br/>theme, map, timeline, charts]
    end
    subgraph Application["Application — orchestration"]
        service[planner/service.py<br/>run_plan facade]
        graphmod[planner/graph.py<br/>StateGraph, nodes, router]
    end
    subgraph Domain["Domain — framework-independent core"]
        schemas[schemas.py]
        agentlogic[agents/*<br/>orchestrator, research,<br/>logistics, budget, review]
        rules[validation/rules.py]
        revise[validation/revision.py]
        prompts[prompts/*]
    end
    subgraph Tools["Tools — typed, deterministic"]
        placestool[tools/places.py]
        routestool[tools/routes.py]
        farestool[tools/fares.py]
        pricing[tools/pricing.py]
        weathertool[tools/weather.py]
        fxtool[tools/currency.py]
    end
    subgraph Data
        repo[data/repository.py]
        dataset[(data/dubai.json<br/>data/travel_times.json)]
        cache[(response cache)]
    end
    subgraph BuildStep["Build step (offline)"]
        build[scripts/build_dataset.py]
        curation[(data/curation.yaml<br/>hand-checked facts)]
    end
    build --> dataset
    curation --> build
    subgraph CrossCutting["Cross-cutting"]
        config[config.py]
        llmprov[llm.py]
        events[events.py]
        logging[logging]
    end

    app --> service
    app --> uikit
    service --> graphmod
    graphmod --> agentlogic
    agentlogic --> schemas
    agentlogic --> rules
    agentlogic --> revise
    agentlogic --> prompts
    agentlogic --> Tools
    Tools --> repo
    repo --> dataset
    Tools --> cache
    agentlogic --> llmprov
    graphmod --> events
```

| Layer | Responsibility | Depends on |
|---|---|---|
| Presentation | Collect the request, show live progress, render the itinerary | Application facade, schemas |
| Application | Build and run the LangGraph graph, return an `Itinerary` | Domain |
| Domain | Agent behaviour, schemas, validation, revision policy, prompts | Tools, cross-cutting |
| Tools | Deterministic calculations and data access, with provenance | Data, config |
| Data | Load and validate the dataset; cache API responses | — |
| Build step | Gather open data, merge hand-checked facts, write the dataset | Schemas only; never imported by the app |
| Cross-cutting | Configuration, LLM provider, event stream, logging | — |

Dependencies point downward only. Only `planner/graph.py` imports LangGraph.

---

## 5. Agents

Each agent is defined once in `planner/agents/` as: a role description and prompt, a typed input, a typed output, the tools it may call, a deterministic baseline policy, and an optional LLM step. The baseline policy guarantees a valid output without an LLM; the LLM step improves understanding, ranking and explanation. Graph nodes are thin wrappers that read state, call the agent, emit events and return a partial state update.

### 5.1 Summary

| Agent | Graph node(s) | Input | Output | Tools | LLM role |
|---|---|---|---|---|---|
| Orchestrator | `parse`, `revise`, `finalize` | Request text; review result; final state | `TripRequest`; `RevisionDirectives`; `Itinerary` | `parse_request`, `convert_currency` | Extract constraints from free text; write the trip summary |
| Destination Research | `research` | `TripRequest`, `RevisionDirectives` | `ResearchResult` | `search_places`, `get_place_details`, `get_weather` | Rank and justify places against interests and the crowd preference |
| Logistics | `accommodation`, `schedule` | `TripRequest`, `ResearchResult`, `RevisionDirectives` | `Hotel`, `list[DayPlan]` | `search_hotels`, `route_between`, `get_fare` | Choose an accommodation area; explain the day grouping |
| Budget | `budget` | `TripRequest`, `Hotel`, `list[DayPlan]` | `Budget` | `price_lookup`, `get_fare` | Phrase alternatives in plain words |
| Review | `review` | Full draft plan | `ReviewResult` | `validate_itinerary` | Add a qualitative critique (cannot override the rules) |

### 5.2 Orchestrator Agent

- **Understands the request** (`parse` node). Extracts days, budget, currency, interests, hotel preference, crowd preference, travellers and an optional start date into `TripRequest`.
  - LLM path: structured output against the `TripRequest` JSON schema.
  - Baseline path: rule-based parser (number words, "nights" → days + 1, currency detection, interest keyword map, "affordable" → budget tier, "avoid crowds" → flag).
  - Non-AED budgets are converted with `tools/currency.py` (Frankfurter, cached daily; fixed USD peg 3.6725 when offline). The conversion is listed in `assumptions`.
  - Missing values become defaults recorded in `assumptions` (3 days; no budget → budget check skipped).
  - Out-of-scope requests (another city, more than 7 days) raise `UnsupportedRequestError`.
- **Coordinates revisions** (`revise` node). Converts review violations into new `RevisionDirectives` and increments the revision counter; the graph then re-runs Research and Logistics.
- **Assembles** (`finalize` node). Builds the final `Itinerary`, including revision snapshots, the event log and an optional narrative.

### 5.3 Destination Research Agent

- Retrieves candidate attractions and restaurants from the local dataset.
- Scores each candidate: interest overlap, popularity, crowd level (hard filter when the traveller prefers quieter places), cost (penalised when directives say "prefer free"), and weather fit (indoor bias when the day's high is ≥ 38 °C or rain is forecast).
- Removes anything in `directives.exclude_ids`.
- Returns ranked attractions and restaurants, each with a short reason, so the UI can explain choices.

### 5.4 Logistics Agent

The Logistics agent is two nodes, because it runs **in parallel** with Research and sequencing needs Research's results:

1. **`accommodation`** (parallel with `research`). Filters hotels by tier and any price cap from the directives, then scores areas by fit with the traveller's interests and metro access.
2. **`schedule`** (after both join). Algorithm:
   1. Group ranked attractions by neighbourhood; order neighbourhoods by distance from the hotel.
   2. Fill each day with up to `max_attractions_per_day` stops (default 3), one neighbourhood cluster at a time; no attraction repeats.
   3. Within a day, order stops by nearest neighbour from the starting point (the airport on day 1, the hotel afterwards).
   4. Walk the clock from 09:30: add the travel leg, wait for opening time, reject a stop that would end after closing or after 22:00 and give it another day.
   5. Keep lunch (12:00–14:00) and dinner (19:30–20:30 start) slots free; fill each with the nearest suitable restaurant that is open.
   6. Attach a `Leg` to every stop: mode, distance, duration, fare, provenance.
   7. Add notes for free time and weather.

**Leg sources, in order** (`tools/routes.py`):

1. **Google Routes**, only when `GOOGLE_MAPS_API_KEY` is set: live traffic and public-transport legs, tagged `api`.
2. **Travel-time table** (`data/travel_times.json`), built from the OSRM table service: road distance and duration for taxi legs, tagged `api` with the build date.
3. **Distance estimate** (rules below), tagged `estimated`. Metro and walking legs always use these rules unless Google Routes is on, because OSRM has no public-transport profile.

Fares always come from the RTA table in the dataset, whatever the leg source.

**Mode and time rules** (estimate path):

| Rule | Value |
|---|---|
| Walk | straight-line distance ≤ 1 km |
| Metro | both ends near a station and ≥ 3 km apart |
| Taxi | otherwise |
| Road distance | straight-line × 1.3 |
| Speed | walk 4.5 km/h, metro 35 km/h, taxi 30 km/h |
| Access time | metro +12 min, taxi +5 min |

### 5.5 Budget Agent

| Category | Formula | Provenance |
|---|---|---|
| Accommodation | nightly rate × max(days − 1, 1) nights × ⌈travellers ÷ 2⌉ rooms | Hotel record |
| Food | (sum of chosen meals + breakfast allowance × days) × travellers | Estimated |
| Transport | (sum of leg fares + return airport transfer) × travellers | Verified fare table, estimated distance |
| Activities | sum of ticket prices × travellers | Verified when every priced ticket is verified |

- **Fares** come from the RTA table: Nol Silver metro fares by number of zones crossed (each metro station carries its zone in the dataset) and taxi flag-fall, per-km and minimum fare, with the airport flag-fall when a leg touches DXB. RTA publishes fares only on a JavaScript-rendered page, so the values are copied by hand into `data/curation.yaml` with the source URL and the date checked, and re-checked before a demo.
- **Alternatives** when over budget: the cheapest lower-tier hotel with the saving, free swaps for the two most expensive tickets, a shorter trip, metro instead of taxi where both ends are near a station. Each alternative states its saving in AED.

### 5.6 Review Agent

Deterministic checks, each producing a `Violation`:

| Code | Check |
|---|---|
| `OVER_BUDGET` | Total exceeds budget (skipped when no budget was given) |
| `SCHEDULE_OVERRUN` | Any stop ends after 22:00, overlaps the next stop, or falls outside opening hours |
| `DUPLICATE_ACTIVITY` | An attraction appears more than once in the trip |
| `PREFERENCE_MISMATCH` | A day has no stop matching any of the traveller's interests |
| `CROWDED_PLACE` | The traveller prefers quieter places and a stop has crowd level ≥ 4 |
| `MISSING_INFO` | A day lacks lunch or dinner, has no stops, or a stop lacks price or duration |

The plan passes when the list is empty. The LLM critique (optional) is attached to the review for display only.

---

## 6. Data model

All models live in `planner/schemas.py` (Pydantic v2). The frontend depends on these names; changing them is a breaking change to `FRONTEND_DESIGN.md`'s contract.

```mermaid
classDiagram
    class TripRequest {
        raw_text: str
        days: int [1..7]
        budget_aed: float | None
        interests: list~Interest~
        hotel_tier: budget | mid | luxury
        avoid_crowds: bool
        travelers: int
        start_date: date | None
        assumptions: list~str~
    }
    class Place {
        id, name, area, lat, lon
        kind: attraction | restaurant
        tags: list~Interest~
        cost_aed, duration_min
        crowd_level [1..5], popularity [0..1]
        opens, closes, near_metro, indoor
        description, wiki_url, osm_id
        provenance, source_url
    }
    class Hotel {
        id, name, area, lat, lon
        tier, nightly_aed, near_metro
        good_for: list~Interest~
        osm_id, provenance
    }
    class Leg {
        from_name, to_name
        mode: walk | metro | taxi
        distance_km, duration_min, cost_aed
        provenance
    }
    class ScheduledItem {
        place: Place
        kind: attraction | lunch | dinner
        start, end
        leg_in: Leg | None
    }
    class DayPlan {
        day, area_focus
        items: list~ScheduledItem~
        notes: list~str~
    }
    class Budget {
        lines: list~BudgetLine~
        budget_aed
        total_aed (computed)
        within_budget (computed)
        alternatives: list~str~
    }
    class ReviewResult {
        passed: bool
        violations: list~Violation~
        revision: int
        critique: str | None
    }
    class Itinerary {
        request, hotel, days, budget, review
        snapshots: list~Snapshot~
        events: list~AgentEvent~
        narrative: str | None
    }
    Itinerary --> TripRequest
    Itinerary --> Hotel
    Itinerary --> DayPlan
    Itinerary --> Budget
    Itinerary --> ReviewResult
    DayPlan --> ScheduledItem
    ScheduledItem --> Place
    ScheduledItem --> Leg
```

Supporting models:

| Model | Fields | Purpose |
|---|---|---|
| `Interest` | culture, food, beach, shopping, adventure, nature, nightlife, family | Controlled vocabulary shared by parser, data and UI |
| `Provenance` | verified, api, estimated | Source of a fact |
| `ResearchResult` | attractions, restaurants (each a ranked place with reasons) | Research output consumed by `schedule` |
| `BudgetLine` | category, amount_aed, provenance, detail | One budget category with how it was calculated |
| `Violation` | code, message, item_id | One failed check |
| `RevisionDirectives` | exclude_ids, prefer_free, max_hotel_nightly_aed, max_meal_aed, max_attractions_per_day, applied | What the next pass must change |
| `Snapshot` | revision, hotel, total_aed, violations, applied | Plan state after each review, for the "How we shaped your plan" panel |
| `AgentEvent` | ts, agent, kind (start / output / revision / error), summary, data | One step in the execution trace |

---

## 7. Shared state

The graph's state is a `TypedDict` (`PlanState`). Every node reads what it needs and returns only the keys it changes; LangGraph merges the update.

| Key | Written by node | Read by node(s) | Merge rule |
|---|---|---|---|
| `request_text` | (input) | `parse` | Replace |
| `request` | `parse` | all | Replace |
| `directives` | `parse` (initial), `revise` | `research`, `accommodation`, `schedule` | Replace |
| `research` | `research` | `schedule`, `budget` | Replace |
| `hotel` | `accommodation` | `schedule`, `budget`, `review` | Replace |
| `days` | `schedule` | `budget`, `review` | Replace |
| `budget` | `budget` | `review`, `finalize` | Replace |
| `review` | `review` | router, `revise`, `finalize` | Replace |
| `revision` | `parse` (0), `revise` (+1) | router, `review` | Replace |
| `snapshots` | `review` | `finalize`, UI | Append (`operator.add` reducer) |
| `events` | every node | UI | Append (`operator.add` reducer) |
| `narrative` | `finalize` | UI | Replace |

`research` and `accommodation` run in the same superstep and write disjoint keys, so their updates never conflict. The append reducers let parallel nodes add events safely.

---

## 8. The LangGraph workflow

### 8.1 Graph

```mermaid
flowchart LR
    START((start)) --> parse[parse<br/>Orchestrator]
    parse --> research[research<br/>Research]
    parse --> accommodation[accommodation<br/>Logistics]
    research --> schedule[schedule<br/>Logistics]
    accommodation --> schedule
    schedule --> budget[budget<br/>Budget]
    budget --> review[review<br/>Review]
    review -->|passed or revision = 3| finalize[finalize<br/>Orchestrator]
    review -->|violations| revise[revise<br/>Orchestrator]
    revise --> research
    revise --> accommodation
    finalize --> END((end))
```

```python
graph = StateGraph(PlanState)
for name, node in NODES.items():          # parse, research, accommodation, schedule,
    graph.add_node(name, node)             # budget, review, revise, finalize
graph.add_edge(START, "parse")
graph.add_edge("parse", "research")                      # parallel fan-out
graph.add_edge("parse", "accommodation")
graph.add_edge(["research", "accommodation"], "schedule")  # join
graph.add_edge("schedule", "budget")
graph.add_edge("budget", "review")
graph.add_conditional_edges("review", route_after_review,
                            {"revise": "revise", "finalize": "finalize"})
graph.add_edge("revise", "research")                     # feedback loop
graph.add_edge("revise", "accommodation")
graph.add_edge("finalize", END)
app = graph.compile()
```

### 8.2 How the spec's requirements appear

| Requirement | Implementation |
|---|---|
| Stateful graph | `StateGraph(PlanState)` with typed keys and reducers (§7) |
| Shared information | Every node reads and writes `PlanState` |
| Parallel execution | Two edges out of `parse`; LangGraph runs `research` and `accommodation` in the same superstep; `schedule` waits for both |
| Conditional routing | `add_conditional_edges("review", route_after_review)` → `finalize` or `revise` |
| Feedback loop | `revise → research` and `revise → accommodation` edges form an explicit cycle |
| Display of execution | Every node emits `start` and `output` events through the listener; `revise` emits a `revision` event |

### 8.3 Router

```python
def route_after_review(state: PlanState) -> Literal["revise", "finalize"]:
    if state["review"].passed or state["revision"] >= MAX_REVISIONS:
        return "finalize"
    return "revise"
```

`MAX_REVISIONS = 3`. LangGraph's `recursion_limit` is set above the worst case (4 passes × 6 nodes + 2) as a second safety net.

### 8.4 End-to-end sequence

```mermaid
sequenceDiagram
    participant UI as Streamlit app
    participant S as Service
    participant O as Orchestrator
    participant R as Research
    participant L as Logistics
    participant B as Budget
    participant V as Review

    UI->>S: run_plan(text, listener)
    S->>O: parse
    O-->>UI: event: understanding your trip
    par same superstep
        O->>R: research
        R-->>UI: event: places found
    and
        O->>L: accommodation
        L-->>UI: event: stay chosen
    end
    O->>L: schedule
    L-->>UI: event: days mapped
    O->>B: budget
    B-->>UI: event: total priced
    O->>V: review
    V-->>UI: event: checks
    alt violations and revision < 3
        O->>O: revise (violations → directives)
        O-->>UI: event: revising
        O->>R: research (with directives)
    else passed or cap reached
        O->>O: finalize (itinerary + narrative)
        O-->>S: Itinerary
        S-->>UI: Itinerary
    end
```

### 8.5 Without an LLM

Every node runs on its agent's baseline policy when no LLM key is configured. The graph, the parallel step, the loop and the full UI work the same way; only the written trip summary and the LLM-phrased reasons are absent. This keeps demos and tests independent of any provider.

---

## 9. Review and revision loop

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Review
    Review --> Approved: no violations
    Review --> Revise: violations, revision < 3
    Review --> BestEffort: violations, revision = 3
    Revise --> Draft: directives applied
    Approved --> [*]
    BestEffort --> [*]
```

**Violation → directive mapping**

| Violation | Directive |
|---|---|
| `OVER_BUDGET` | Next unused lever, in order: (1) cap hotel at the next cheaper nightly rate, (2) prefer free attractions, (3) cap meals at AED 60, (4) one fewer stop per day |
| `CROWDED_PLACE`, `DUPLICATE_ACTIVITY` | Add the place to `exclude_ids` |
| `SCHEDULE_OVERRUN` | One fewer stop per day |
| `PREFERENCE_MISMATCH`, `MISSING_INFO` | Recorded as unresolved; reported to the traveller |

Directives are immutable: each revision produces a new `RevisionDirectives` that includes everything applied before, so a fix is never undone by a later pass.

**Termination.** At most four passes (draft + 3 revisions). A best-effort plan is returned with `review.passed = false`, the remaining violations and priced alternatives. It is never presented as approved.

**Demonstration scenarios** (used in tests and the UI's quick starts):

| Scenario | Expected behaviour |
|---|---|
| Spec example (4 days, AED 5,000) | Approved on the first pass |
| Tight budget (3 days, AED 1,200) | `OVER_BUDGET` → hotel cap → approved (satisfies success criterion 4) |
| Impossible budget (5 days, AED 300) | Three revisions, best-effort plan with alternatives |

---

## 10. Data sources and integration

Every source below was called live and its terms read on 8 Dec 2026; the evidence is in [Research.md](Research.md).

### 10.1 Dataset

Two files, loaded and validated against the schemas at start-up by `data/repository.py`:

- `data/dubai.json`: places, hotels, metro stations, fares, airport, typical weather.
- `data/travel_times.json`: road distance and duration between every pair of places and hotels.

| Collection | Contents | Target size |
|---|---|---|
| `attractions` | Name, area, coordinates, interest tags, ticket price, visit duration, crowd level, popularity, opening hours, nearest metro, indoor flag, description, links, provenance | 40–60 across 10+ neighbourhoods, at least a third free |
| `restaurants` | Name, area, coordinates, cuisine, typical cost per person, opening hours, tags | 25–40 covering every area used by attractions, AED 20–350 |
| `hotels` | Name, area, coordinates, tier, nightly rate, nearest metro, good-for tags | 12–18 across three tiers |
| `metro_stations` | Name, line, coordinates, fare zone | All Red and Green Line stations |
| `fares` | Nol Silver fares by zones crossed; taxi flag-fall, per km, minimum, airport flag-fall; source URL and date | Complete |
| `typical_weather` | Mean daily high and rain days for each month | 12 months |
| `airport` | DXB Terminal 1 and 3 coordinates | — |

The dataset is deliberately a **curated selection**, not a dump of OpenStreetMap: OSM's Dubai bounding box holds about 270 named attractions, 3,400 restaurants and 880 hotels, of varying quality. The build step keeps the places a visitor would plan around and completes their fields.

### 10.2 Build step

`scripts/build_dataset.py` runs on a developer machine, never on the request path. Its output is committed, so the deployed app has no build-time dependencies.

```mermaid
flowchart LR
    seed[data/curation.yaml<br/>chosen places + hand-checked facts] --> s1
    s1[1 · Overpass<br/>fetch OSM records by id or name] --> s2
    s2[2 · Nominatim<br/>coordinates for places OSM lacks] --> s3
    s3[3 · Wikidata / Wikipedia<br/>description, link, page views] --> s4
    s4[4 · Merge<br/>curation overrides OSM] --> s5
    s5[5 · OSRM table<br/>N×N distances and durations] --> s6
    s6[6 · Open-Meteo archive<br/>monthly typical weather] --> s7
    s7[7 · Validate<br/>schemas + coverage checks] --> out[(dubai.json<br/>travel_times.json)]
```

**Where each field comes from**

| Field | Primary source | When missing | Provenance |
|---|---|---|---|
| Name, coordinates, OSM id | OpenStreetMap | Nominatim, then entered by hand | `verified` |
| Area (neighbourhood) | Nearest named area from OSM `place=suburb/quarter` | Entered by hand | `verified` |
| Interest tags | Mapped from OSM tags (`tourism=museum` → culture, `natural=beach` → beach, `amenity=restaurant` + `cuisine` → food) | Set in curation | `verified` |
| Opening hours | OSM `opening_hours` (present on ~18% of attractions and ~15% of restaurants) | Copied from the official site into curation | `verified` |
| Ticket price | Official venue site, copied into curation with URL and date | Free places marked `0` | `verified` |
| Visit duration | Curation, by place type (museum 90 min, mall 120 min, landmark 60 min, beach 120 min) | Type default | `estimated` |
| Popularity | Wikipedia page views over the last 12 months, scaled to 0–1 across the dataset | Median value | `api` (build date) |
| Crowd level | Derived from popularity (quintiles → 1–5), adjusted in curation for known exceptions | Derived value | `estimated` |
| Indoor flag | OSM `indoor` / building tags, then place type | Set in curation | `estimated` |
| Nearest metro | Computed against `metro_stations` (≤ 800 m counts as near) | — | `verified` |
| Description, links | Wikidata / Wikipedia summary | Written by hand | `verified` |
| Restaurant cost | Curation, by cuisine and price band | Band default | `estimated` |
| Hotel tier | OSM `stars` (present on ~14% of hotels), then curation | Set in curation | `verified` |
| Hotel nightly rate | Typical range per tier and area, from published rates, in curation | Tier default | `estimated` |
| Metro zone | Curation from the RTA zone map | — | `verified` |
| Road distance and duration | OSRM table service | Distance estimate at run time | `api` (build date) |
| Typical weather | Open-Meteo archive, last full year | — | `api` (build date) |

**Rate and courtesy rules** in the build script: a descriptive User-Agent on every call; one Nominatim and one OSRM request per second; Overpass queries sent to a public mirror with back-off and a fallback mirror (the main server was at capacity during research); responses cached on disk so a re-run only fetches what changed. The OSRM table service returns the full N×N grid for up to 100 points in one request, so the whole travel-time table takes a handful of calls.

**Validation** fails the build when: a record breaks its schema; an attraction lacks price, duration or opening hours; fewer than 10 neighbourhoods are covered; an area used by attractions has no restaurant; a tier has fewer than three hotels; or the travel-time table is missing a pair.

### 10.3 Run-time integrations

Each integration is a module in `planner/tools/` with a timeout (`HTTP_TIMEOUT_S`), an on-disk cache and a fallback:

| Tool | Switch | Behaviour on success | Behaviour on failure or when off |
|---|---|---|---|
| `weather.py` | `USE_WEATHER` (default on) | Open-Meteo forecast for trips starting within 16 days, tagged `api`; cached per date range | `typical_weather` for the travel month, tagged `estimated` |
| `currency.py` | `USE_FX` (default on) | Frankfurter v2 rate, tagged `api`; cached daily | Fixed USD peg 3.6725 (other currencies: the request is asked in AED or USD) |
| `routes.py` | `GOOGLE_MAPS_API_KEY` set | Google Routes leg with live traffic or transit, tagged `api` | Travel-time table, then estimate (§5.4) |
| `places.py` | — | Reads attractions and restaurants from the dataset | — |
| `fares.py`, `pricing.py` | — | RTA fares and price lookups from the dataset | — |

The live app depends only on Open-Meteo and Frankfurter, both free and keyless, both optional. Google Places is not used: its terms forbid storing names, addresses or ratings, so it cannot feed the dataset ([Research.md §3.1](Research.md)).

### 10.4 Licences and attribution

- The dataset contains OpenStreetMap data, so `data/dubai.json` is released under the **ODbL** with a `data/LICENSE` note; Wikipedia descriptions keep their CC BY-SA source link.
- The app footer shows: "© OpenStreetMap contributors" (linked to openstreetmap.org/copyright), "Weather data by Open-Meteo.com", and a source link on any description taken from Wikipedia.

### 10.5 Provenance rules

- `verified`: taken from an official or published source; the record stores the URL.
- `api`: returned by a live service, either during this run (weather, currency, Google Routes) or at build time (travel-time table, popularity); build-time values carry the build date.
- `estimated`: computed (distance-based durations, food totals) or a typical range.
- A budget line is `verified` only if every priced item in it is verified.
- The UI labels these as "Confirmed prices", "Live" and "Estimate".

---

## 11. LLM integration

| Concern | Decision |
|---|---|
| Provider configuration | `LLM_MODEL` in `provider:model` form plus the provider's key, read from environment or Streamlit secrets |
| Default model | Anthropic `claude-opus-5-5` |
| Binding | LangChain chat model via `init_chat_model`, created once in `planner/llm.py` and passed to agents |
| Structured output | JSON-schema structured output against the Pydantic model. Forced tool calls are not used: current Claude models reject forced `tool_choice`, and the schema path is more robust across providers |
| Reasoning depth | Controlled with the provider's effort setting (on `claude-opus-5-5` thinking is always on and effort is the control) |
| Failure handling | Any LLM error or invalid output falls back to the agent's baseline policy and logs an `error` event |
| Cost control | At most one structured call per agent per pass; prompt caching of stable system prompts; narrative written once in `finalize` |
| Prompt location | `planner/prompts/`, one file per agent |

---

## 12. Frontend integration

The frontend is already designed and kept in the repo (`app.py`, `planner/ui.py`, `.streamlit/config.toml`; specification in `FRONTEND_DESIGN.md`). The backend provides this contract:

```python
def run_plan(text: str, listener: Callable[[AgentEvent], None] | None = None) -> Itinerary: ...

class UnsupportedRequestError(ValueError): ...   # shown as a plain-words warning
def llm_is_configured() -> bool: ...             # decides whether a written summary is expected
```

| UI section | Backed by |
|---|---|
| Planning status ("Finding places you'll love"…) | `AgentEvent` stream, mapped to friendly names |
| Summary tiles | `request`, `budget.total_aed`, `budget.budget_aed`, `hotel` |
| Route map | `days[].items[].place.lat/lon`, `hotel.lat/lon` |
| Day-by-day timeline | `days[].items[]` with `leg_in`, `notes` |
| Where the money goes | `budget.lines[]` with provenance |
| Ways to save | `budget.alternatives` |
| We checked | `review.violations` mapped to traveller-facing checks |
| How we shaped your plan | `snapshots[]` |
| Good to know | Tips derived from the plan's places and modes |
| Download | `Itinerary` rendered to Markdown |
| Footer | Data attribution (§10.4) |

**Threading rule.** LangGraph runs parallel nodes on worker threads. The listener only collects events; the page draws them from the main thread, because Streamlit elements created from worker threads corrupt the render order.

**Kept-code changes.** `app.py` currently calls an old `run(...)` and reads an `engine` query parameter. When the backend is built, it calls `run_plan(text, listener)` and the engine parameter is removed.

---

## 13. Observability

- **Event stream.** `EventLog.emit(agent, kind, summary, data)` records every node start, output, revision request and error. The listener forwards events to the UI; listener failures are caught so the UI can never break a run.
- **Snapshots.** One per review pass: hotel, total, violation codes, levers applied.
- **Graph view.** `app.get_graph()` exports the compiled graph (Mermaid or PNG) for documentation and a developer view.
- **Logs.** Standard `logging`; external API failures and LLM fallbacks are logged at `WARNING` with the source and reason.
- **Optional tracing.** Setting the LangSmith environment variables sends every graph run, node and LLM call to LangSmith; nothing in the core depends on it.

---

## 14. Error handling and resilience

| Situation | Behaviour |
|---|---|
| Request outside scope | `UnsupportedRequestError` with a plain-words message; UI shows a warning |
| Missing days or budget | Defaults applied and listed as assumptions |
| LLM key missing | Graph runs on baseline policies; no written summary |
| LLM error or invalid structured output | Baseline policy for that step; `error` event |
| External API timeout, error or bad payload | Fallback source; `WARNING` log; never shown as a failure to the traveller |
| Too few matching places | Fewer stops with a "free time" note; no repeats, no crash |
| Budget impossible | Loop stops at the cap; best-effort plan with alternatives |
| Runaway loop | Router cap plus LangGraph `recursion_limit` |
| Unexpected exception | Caught in the service; UI shows a short error, details go to the log |

---

## 15. Configuration and secrets

| Variable | Default | Purpose |
|---|---|---|
| `LLM_MODEL` | `anthropic:claude-opus-5-5` | Provider and model |
| `ANTHROPIC_API_KEY` (or other provider key) | — | LLM access |
| `USE_WEATHER` | `true` | Open-Meteo forecasts |
| `USE_FX` | `true` | Frankfurter currency conversion |
| `GOOGLE_MAPS_API_KEY` | — | Enables Google Routes legs when set |
| `HTTP_TIMEOUT_S` | `5` | Timeout for every external call |
| `CACHE_DIR` | `.cache/` | On-disk response cache |
| `OVERPASS_URLS` | two public mirrors | Build step only; tried in order |
| `OSRM_URL` | `https://router.project-osrm.org` | Build step only |
| `BUILD_USER_AGENT` | `dubai-travel-planner/1.0` | Build step only; sent on every call |
| `MAX_REVISIONS` | `3` | Review loop cap |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY` | off | Optional tracing |

Locally these come from `.env` (gitignored; `.env.example` lists them). On Streamlit Cloud they come from the app's Secrets settings, which the app mirrors into the environment at start-up.

---

## 16. Repository layout

```
app.py                          Streamlit page flow (kept)
planner/
  ui.py                         Theme, map, timeline, charts, copy helpers (kept)
  service.py                    run_plan facade
  graph.py                      PlanState, nodes, router, compiled graph
  schemas.py                    Pydantic models
  config.py                     Settings from environment
  llm.py                        Chat model factory
  events.py                     EventLog and agent names
  agents/
    orchestrator.py
    research.py
    logistics.py
    budget.py
    review.py
  validation/
    rules.py                    The six checks
    revision.py                 Violation → directive policy
  tools/
    places.py  routes.py  fares.py  pricing.py  weather.py  currency.py
  prompts/
    orchestrator.md  research.md  logistics.md  budget.md  review.md
data/
  dubai.json                    Dataset (built, committed)
  travel_times.json             Pairwise road distances and durations (built, committed)
  curation.yaml                 Chosen places and hand-checked facts with source URLs
  repository.py                 Load and validate
  LICENSE                       ODbL notice for the OpenStreetMap-derived data
scripts/
  build_dataset.py              Build step (§10.2)
tests/
  unit/                         Parser, scoring, scheduling, budget, rules, revision
  tools/                        Each tool: disabled, success, failure
  graph/                        Topology and end-to-end scenarios
  ui/                           Headless Streamlit run
.streamlit/config.toml          Theme (kept)
requirements.txt
.env.example
```

---

## 17. Testing strategy

| Level | What is tested | How |
|---|---|---|
| Unit | Parser (every request form), scoring, schedule invariants (chronological, ends by 22:00, meals present, no repeats), budget formulas, each review rule, revision escalation | `pytest`, no network, no LLM |
| Tool | Each external tool when disabled, on success, on timeout / error / bad payload | Fake HTTP client |
| Dataset | The committed dataset passes the build's validation rules (§10.2); every fare and ticket price has a source URL and date | `pytest`, no network |
| Build step | Each stage against recorded responses from Overpass, Nominatim, Wikidata, OSRM and Open-Meteo | Saved fixtures; the live build is run by hand |
| Graph topology | Fan-out from `parse`, join at `schedule`, conditional edge after `review`, cycle through `revise` | Inspect `app.get_graph()` edges |
| Scenario | Spec example passes; tight budget revises then passes; impossible budget stops at the cap; out-of-scope request is rejected; every agent appears in the event trace | Full graph on baseline policies |
| LLM | Parsing and ranking with a real model; fallback when the model returns invalid output | Marked `live`, skipped by default; fallback tested with a fake model |
| UI | App loads, a plan renders, scope warning appears | `streamlit.testing.v1.AppTest` |

Continuous integration runs everything except `live` tests on each push.

---

## 18. Deployment

- **Streamlit Community Cloud** from the `main` branch, entry `app.py`, Python 3.11, dependencies from `requirements.txt`, secrets in the app settings.
- **Local**: `python -m venv .venv`, `pip install -r requirements.txt`, `streamlit run app.py`.
- Free-tier apps sleep after inactivity; open the URL a few minutes before a demo.

---

## 19. Key decisions

| # | Decision | Alternatives considered | Reason |
|---|---|---|---|
| D1 | LangGraph as the only orchestration framework | LangGraph plus CrewAI | One framework keeps the build focused; LangGraph covers every orchestration behaviour the spec asks for (shared state, parallelism, conditional routing, feedback loop) |
| D2 | Deterministic tools for every number; LLM for interpretation and explanation | LLM computes prices and times | Budgets and schedules must be correct and testable; LLM arithmetic is unreliable |
| D3 | Domain core independent of LangGraph | Business logic inside graph nodes | Agents are unit-testable without the graph; nodes stay thin |
| D4 | Rule-based review is authoritative | LLM judge decides pass/fail | Spec calls for rule-based checks; deterministic pass/fail makes the loop terminate predictably |
| D5 | Fixed escalation order for budget fixes | Let the LLM choose fixes | Explainable revision story; guaranteed progress each pass |
| D6 | Logistics split into `accommodation` (parallel) and `schedule` (after join) | Logistics after Research | Matches the spec's parallel diagram while giving scheduling the places it needs |
| D7 | Curated dataset first, APIs optional | APIs required | Reliable demos; spec asks for local fallback |
| D7a | Gather open data once in a build step, not per request | Query Overpass, Nominatim and OSRM live | Their usage policies forbid using public servers as an app back end; the main Overpass server was at capacity during research; local reads are fast |
| D7b | No hotel-rate API; typical rates marked `estimated` | Amadeus | Amadeus' free test environment no longer exists; no other free hotel-rate API was found |
| D7c | Popularity from Wikipedia page views; crowd level derived from it | Google ratings | Google's terms forbid storing ratings; page views are free, open and measurable |
| D8 | JSON-schema structured output | Forced tool calls | Current Claude models reject forced `tool_choice`; schema output works across providers |
| D9 | Baseline policy for every agent | LLM required | Demos and tests never depend on a provider being reachable |

---

## 20. Success criteria traceability

| Spec success criterion | Architecture element | Verified by |
|---|---|---|
| Natural-language request → structured Dubai itinerary | Orchestrator parsing (§5.2), `Itinerary` schema (§6) | Parser unit tests; scenario tests |
| Meaningful collaboration among specialised agents | Five agents with typed hand-offs (§5), shared state (§7), parallel research (§8) | Event trace contains all five agents; topology tests |
| Realistic schedules and estimated budgets | Scheduling algorithm (§5.4), budget formulas and RTA fares (§5.5), travel-time table (§10.2), provenance (§10.5) | Schedule invariant and budget tests |
| Detect and revise at least one constraint violation | Review rules and revision loop (§5.6, §9) | Tight-budget scenario test |
| Visualise agent execution, shared state and plan changes | Event stream (§13), snapshots (§9), frontend contract (§12) | UI test; snapshot assertions in scenario tests |
