# Architecture

## One-paragraph overview

A request string enters the **Orchestrator**, which extracts constraints into a `TripRequest`. Two agents then run **in parallel**: **Destination Research** scores places against the traveller's interests, and **Logistics** picks a hotel area. Their outputs join in a scheduling step that sequences places geographically and attaches travel legs. The **Budget** agent prices the plan by category in AED. The **Review** agent checks budget, schedule, preferences and duplicates; if it finds violations it issues *revision directives* (cheaper hotel, prefer free attractions, cheaper meals, fewer stops) and the graph loops back. After a pass, or three revisions, the final itinerary is assembled.

```
          ┌──────────────┐
          │  Orchestrator│  parse_request → TripRequest
          └──────┬───────┘
         ┌───────┴────────┐          (parallel fan-out)
         ▼                ▼
 ┌──────────────┐  ┌──────────────┐
 │  Research    │  │  Logistics   │
 │ score places │  │ choose hotel │
 └──────┬───────┘  └──────┬───────┘
        └────────┬────────┘          (join)
                 ▼
         ┌──────────────┐
         │   Schedule   │  geographic day plans + travel legs
         └──────┬───────┘
                ▼
         ┌──────────────┐
         │    Budget    │  AED by category, alternatives if over
         └──────┬───────┘
                ▼
         ┌──────────────┐   pass ──▶ Final itinerary
         │    Review    │
         └──────┬───────┘
                │ revise (≤3)
                ▼
         ┌──────────────┐
         │   Revise     │  directives → back to Research + Logistics
         └──────────────┘
```

## Layers

| Layer | Files | Responsibility |
|---|---|---|
| Data | `data/dubai.json`, `planner/data.py` | Curated attractions, restaurants, hotels, RTA fares. Every priced item carries a `provenance` (`verified` / `estimated`) and, where verified, a source URL |
| Schemas | `planner/schemas.py` | Pydantic models shared by both modes: `TripRequest`, `Place`, `Hotel`, `DayPlan`, `Budget`, `ReviewResult`, `Itinerary` |
| Agents | `planner/agents.py` | One pure function per agent. No framework imports. This is what both modes orchestrate |
| Mode A | `planner/langgraph_mode.py` | `StateGraph` with a shared `PlanState`, parallel edges, a conditional edge after review and a feedback loop |
| Mode B | `planner/crewai_mode.py` | Five `Agent`s with roles/goals/backstories, six `@tool`s that call the agent functions, sequential `Task`s with `async_execution` for research + logistics |
| UI | `app.py` | Streamlit: request box, mode switch, live agent trace, result tabs |

## Shared state

Both modes read and write the same `PlanState` keys:

`request` → `directives` → (`research`, `hotel`) → `days` → `budget` → `review` → `revision`, `snapshots[]`, `events[]`

`snapshots` records hotel, total and violations after every review so the UI can show how the plan changed. `events` records every agent start/finish for the trace panel.

## How the two frameworks differ

| | LangGraph | CrewAI |
|---|---|---|
| Control flow | Explicit graph: edges, a conditional router and a loop | Role-based: each agent decides how to use its tools to complete its task |
| Parallelism | Two outgoing edges from `parse`; LangGraph runs both nodes in the same superstep | `async_execution=True` on the research and hotel tasks |
| Revision loop | A conditional edge `review → revise → research/hotel` | The runner re-kicks the crew with feedback text; the deterministic reviewer decides when to stop |
| Determinism | Fully deterministic without an LLM | Needs an LLM; tool outputs are deterministic, agent reasoning is not |
| Best for | Pipelines with known structure and hard constraints | Open-ended collaboration where the plan itself is uncertain |

## Validation

Rule-based, in `review()`: `OVER_BUDGET`, `SCHEDULE_OVERRUN`, `DUPLICATE_ACTIVITY`, `CROWDED_PLACE`, `PREFERENCE_MISMATCH`, `MISSING_INFO`. Pydantic enforces field ranges (1–7 days, positive budget, valid interests) at the boundary.

## Extension points

| Want | Where to plug in |
|---|---|
| Google Places restaurants | `research()`: merge API results into the candidate list, tag `provenance="api"` |
| Google Routes travel times | `travel_leg()` in `agents.py`: replace the haversine/speed estimate when a key is set |
| Hotel prices (Amadeus) | `logistics()`: override `nightly_aed` on the chosen hotel |
| Weather (Open-Meteo) | `schedule()`: add per-day notes, prefer indoor places on hot days |
| LLM parsing | `parse_request()`: structured-output call before the regex fallback |
