# Playbook — how the multi-agent system is called

**What this is:** the runtime call sequence of the Dubai AI Travel Planner, from the traveller's click to the finished itinerary. It shows which agent runs when, which run **at the same time**, what each one calls underneath, and how the review loop sends work back round.

**Companion documents:** [ARCHITECTURE.md](ARCHITECTURE.md) for the design, [implementationplan.md](implementationplan.md) for the build order, [Project Context/Problem Statement.md](Project%20Context/Problem%20Statement.md) for the requirements.

---

## 1. The cast

| Participant | Module | What it is |
|---|---|---|
| `app.py` | Streamlit page | Collects the request, draws the result. Knows nothing about agents. |
| `run_plan` | `planner/service.py` | The only entry point into the system. Builds the event log, invokes the graph, returns an `Itinerary`. |
| LangGraph runtime | `planner/graph.py` | Decides what runs next, runs parallel branches, merges state updates. The only module that imports LangGraph. |
| Orchestrator | `planner/agents/orchestrator.py` | Three nodes: `parse`, `revise`, `finalize`. |
| Destination Research | `planner/agents/research.py` | One node: `research`. |
| Logistics | `planner/agents/logistics.py` | **Two nodes**: `accommodation` (parallel) and `schedule` (after the join). |
| Budget | `planner/agents/budget.py` | One node: `budget`. |
| Review | `planner/agents/review.py` + `planner/validation/rules.py` | One node: `review`. Verdict is rule-based, never the LLM's. |
| Tools | `planner/tools/*` | Typed, deterministic. Every number the traveller sees comes from here. |
| EventLog | `planner/events.py` | Every node start, output, revision and error, streamed to the UI. |

**Eight nodes, five agents.** The Orchestrator owns three nodes and Logistics owns two, because the work happens at different points in the graph.

---

## 2. End to end — one request, approved on the first pass

```mermaid
sequenceDiagram
    autonumber
    actor T as Traveller
    participant UI as app.py
    participant S as run_plan
    participant G as LangGraph runtime
    participant O as Orchestrator
    participant R as Research
    participant L as Logistics
    participant B as Budget
    participant V as Review

    T->>UI: clicks "Plan my trip"
    UI->>S: run_plan(text, listener)
    S->>S: EventLog(listener)
    S->>G: invoke state with request_text

    Note over G,O: Superstep 1 — understand the request
    G->>O: parse
    O-->>UI: event — Understanding your trip
    O-->>G: request, directives, revision 0, weather

    Note over G,L: Superstep 2 — two agents, same superstep
    par research branch
        G->>R: research
        R-->>UI: event — Finding places you'll love
        R-->>G: research
    and accommodation branch
        G->>L: accommodation
        L-->>UI: event — Mapping your days
        L-->>G: hotel
    end

    Note over G,L: Superstep 3 — join, then sequence the days
    G->>L: schedule
    L-->>G: days

    Note over G,B: Superstep 4 — price it
    G->>B: budget
    B-->>UI: event — Pricing it up
    B-->>G: budget

    Note over G,V: Superstep 5 — check it
    G->>V: review
    V-->>UI: event — Checking everything
    V-->>G: review, snapshot

    G->>G: route_after_review → finalize
    G->>O: finalize
    O-->>G: itinerary with narrative
    G-->>S: final state
    S-->>UI: Itinerary
    UI-->>T: route map, day tabs, budget, checks
```

**The join is the point.** `schedule` has two incoming edges and LangGraph will not start it until **both** `research` and `accommodation` have returned. That is why Logistics is split in two: the half that needs nothing from Research runs beside it, and the half that needs its output waits.

---

## 3. The parallel superstep in detail

Both branches run in the same superstep, on worker threads, against the same frozen input state. They write **disjoint keys** — `research` and `hotel` — so their updates can never collide when LangGraph merges them.

```mermaid
sequenceDiagram
    autonumber
    participant G as LangGraph runtime
    participant R as Research
    participant L as Logistics
    participant LLM as LLM provider
    participant PL as tools/places
    participant WX as tools/weather
    participant DS as data/repository

    G->>R: research(request, directives, weather)
    G->>L: accommodation(request, directives)

    par Research branch
        R->>PL: search_places("attraction", interests, exclude_ids)
        PL->>DS: load_dataset
        DS-->>PL: attractions
        PL-->>R: candidates
        R->>PL: search_places("restaurant", …)
        PL-->>R: candidates
        R->>R: score each candidate
        Note right of R: interest overlap · popularity<br/>crowd filter · cost · weather fit
        R->>LLM: rank and justify — optional
        LLM-->>R: reasons, or nothing
        R-->>G: ResearchResult
    and Accommodation branch
        L->>DS: hotels
        DS-->>L: hotels
        L->>L: filter by tier and nightly cap
        L->>L: score areas by interest fit and metro access
        L->>LLM: explain the area choice — optional
        LLM-->>L: reason, or nothing
        L-->>G: Hotel
    end

    Note over G: merge — research and hotel written,<br/>events appended by both
```

**Reducers make this safe.** `snapshots` and `events` are `Annotated[list[...], operator.add]`, so two branches appending events at once both land. Every other key is replace-only and written by exactly one node.

**Threading rule.** The listener only *collects* events on the worker thread. `app.py` draws them afterwards from the main thread, because Streamlit elements created on a worker thread corrupt the render order.

---

## 4. Inside `schedule` — the heaviest node

`schedule` is where the day plan is actually built. It calls the routing tool once per leg, and the routing tool itself has a three-step fallback chain.

```mermaid
sequenceDiagram
    autonumber
    participant L as Logistics · schedule
    participant RT as tools/routes
    participant GR as Google Routes
    participant TT as travel_times.json
    participant FR as tools/fares
    participant PL as tools/places

    L->>L: group attractions by neighbourhood
    L->>L: order neighbourhoods by distance from the hotel

    loop for each day
        L->>L: take the next cluster, up to max_attractions_per_day
        L->>L: order stops nearest-neighbour from the start point
        Note right of L: day 1 starts at the airport,<br/>later days at the hotel

        loop for each stop
            L->>RT: route_between(previous, stop)
            RT->>RT: choose mode — walk / metro / taxi
            alt GOOGLE_MAPS_API_KEY is set
                RT->>GR: live leg
                GR-->>RT: distance, duration — api
            else taxi leg and the pair is in the table
                RT->>TT: lookup(from_id, to_id)
                TT-->>RT: distance, duration — api, build date
            else
                RT->>RT: straight-line × 1.3 at the mode's speed — estimated
            end
            RT->>FR: get_fare(mode, distance, origin, destination)
            FR-->>RT: fare — verified, from the RTA table
            RT-->>L: Leg

            L->>L: advance the clock, wait for opening time
            alt the stop would end after closing or after 22:00
                L->>L: defer it to another day
            else
                L->>L: keep it
            end
        end

        L->>PL: nearest open restaurant for lunch, then dinner
        PL-->>L: restaurants
        L->>L: add weather and free-time notes
    end
    L-->>L: list[DayPlan]
```

**The fare never changes with the source.** Whichever of the three sources produced the distance, the fare comes from the RTA table in the dataset. Only the `Leg.provenance` differs — and the UI shows it as "Live", "Confirmed prices" or "Estimate".

---

## 5. The review loop — how work goes back round

This is the system's feedback cycle, and the thing that satisfies success criterion 4.

```mermaid
sequenceDiagram
    autonumber
    participant G as LangGraph runtime
    participant V as Review
    participant RU as validation/rules
    participant LLM as LLM provider
    participant O as Orchestrator · revise
    participant RV as validation/revision
    participant R as Research
    participant L as Logistics

    G->>V: review(request, hotel, days, budget, revision)
    V->>RU: check_all(...)
    Note right of RU: OVER_BUDGET · SCHEDULE_OVERRUN<br/>DUPLICATE_ACTIVITY · PREFERENCE_MISMATCH<br/>CROWDED_PLACE · MISSING_INFO
    RU-->>V: list[Violation]
    V->>LLM: qualitative critique — optional, advisory only
    LLM-->>V: critique
    V-->>G: ReviewResult with passed = not violations
    V-->>G: Snapshot appended

    G->>G: route_after_review(state)

    alt passed, or revision has reached the cap of 3
        G->>O: finalize
    else violations remain
        G->>O: revise
        O->>RV: next_directives(review, current, hotel)
        Note right of RV: OVER_BUDGET escalates one lever per pass<br/>1 cap the hotel · 2 prefer free · 3 cap meals · 4 fewer stops<br/>CROWDED / DUPLICATE → exclude that place<br/>OVERRUN → one fewer stop a day
        RV-->>O: RevisionDirectives, cumulative
        O-->>G: directives, revision + 1
        O-->>G: event — revision

        par re-run both branches with the new directives
            G->>R: research
        and
            G->>L: accommodation
        end
        Note over G,L: then schedule → budget → review again
    end
```

**Four passes at most.** Draft plus three revisions. Directives are cumulative and immutable, so a fix made in pass 1 is never undone in pass 3. If the cap is reached with violations outstanding, the plan is returned honestly: `review.passed = false`, the remaining violations shown, and priced alternatives offered. It is never presented as approved.

**What the traveller sees of all this:** the "How we shaped your plan" panel, built from the `snapshots` list — one entry per pass, each naming the hotel, the total and the lever applied.

---

## 6. Who reads and writes what

Every node reads from one shared `PlanState` and returns only the keys it changed.

| Superstep | Node | Agent | Reads | Writes | Event |
|---|---|---|---|---|---|
| 1 | `parse` | Orchestrator | `request_text` | `request`, `directives`, `revision`, `weather` | Understanding your trip |
| 2 | `research` | Research | `request`, `directives`, `weather` | `research` | Finding places you'll love |
| 2 | `accommodation` | Logistics | `request`, `directives` | `hotel` | Mapping your days |
| 3 | `schedule` | Logistics | `request`, `research`, `hotel`, `directives`, `weather` | `days` | Mapping your days |
| 4 | `budget` | Budget | `request`, `hotel`, `days` | `budget` | Pricing it up |
| 5 | `review` | Review | `request`, `hotel`, `days`, `budget`, `revision` | `review`, `snapshots` + | Checking everything |
| 5b | `revise` | Orchestrator | `review`, `directives` | `directives`, `revision` | revision |
| 6 | `finalize` | Orchestrator | everything | `narrative`, the `Itinerary` | Your trip is ready |

`snapshots` and `events` append; everything else replaces.

---

## 7. Degraded paths — what happens when something is missing

The system never fails because an outside service did. Each fallback is a quieter version of the same sequence.

```mermaid
sequenceDiagram
    autonumber
    participant A as Any agent
    participant LLM as LLM provider
    participant TOOL as Any live tool
    participant API as External API
    participant DS as Local dataset

    A->>LLM: structured(prompt, schema)
    alt no key, timeout, provider error, or invalid output
        LLM-->>A: None
        A->>A: deterministic baseline policy
        Note right of A: parsing by rules · scoring by weights<br/>reasons written from the terms that scored
    else valid structured output
        LLM-->>A: typed result
    end

    A->>TOOL: get_weather / convert_currency / route_between
    TOOL->>API: request with HTTP_TIMEOUT_S, cached
    alt 200 and parseable
        API-->>TOOL: data — provenance api
    else anything else
        API-->>TOOL: failure
        TOOL->>DS: typical weather / fixed peg 3.6725 / distance estimate
        DS-->>TOOL: fallback — provenance estimated
        Note right of TOOL: logged at WARNING,<br/>never shown as a failure
    end
    TOOL-->>A: value with its provenance
```

| What is missing | What still works | What is lost |
|---|---|---|
| No LLM key | The whole graph, both parallel branches, the loop, the full UI | The written trip summary and LLM-phrased reasons |
| Open-Meteo unreachable | Weather notes and indoor bias | Live forecast; the typical month is used instead |
| Frankfurter unreachable | Non-AED budgets convert at the pegged rate | Nothing material — the peg is the real rate |
| No Google Maps key | Every leg, mode, duration and fare | Live traffic and public-transport routing |
| Every API down | The entire plan, from the committed dataset | Only the "Live" provenance label |

---

## 8. How to read this during a demo

The spec asks the application to show which agent is executing, what it produces, and how the plan changes during review. Each of those maps to a visible part of the page:

| Diagram | Where it shows up on screen |
|---|---|
| §2 end-to-end | The planning status box, listing each step as it completes |
| §3 parallel branch | Two steps appearing together rather than one after the other |
| §4 schedule | The day tabs — each stop's time, its travel chip and its price chip |
| §5 review loop | "We checked", and "How we shaped your plan" when a revision happened |
| §7 degraded paths | The provenance chips: "Confirmed prices", "Live", "Estimate" |

**Demo scenarios, and what each one proves:**

| Quick start | Sequence it exercises | Proves |
|---|---|---|
| Culture & food, 4 days | §2 straight through, no loop | Natural language in, structured itinerary out |
| Shoestring weekend | §5 once — `OVER_BUDGET` → hotel cap → approved | Detects and revises a constraint violation |
| Family beach week | §2 at full length, 7 days, 4 travellers | Realistic schedules and budgets at scale |

A fourth, typed by hand — `5 days in Dubai on AED 300 total` — runs §5 three times and stops at the cap, showing the honest best-effort plan.
