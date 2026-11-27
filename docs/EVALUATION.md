# Evaluation

How the system is judged against the five success criteria in the problem statement, and the measured results. All numbers below come from running the LangGraph mode on the committed dataset (`pytest -q` and the scenario script reproduce them; runs are deterministic without an LLM key).

## Success criteria → evidence

| # | Success criterion (spec) | Evidence | Result |
|---|---|---|---|
| 1 | Accept natural-language travel requirements and produce a structured Dubai itinerary | `parse_request` handles the spec example, word numbers, nights, USD, missing fields and scope errors (`tests/test_agents.py`, 5 tests). Output is a validated `Itinerary` Pydantic model | ✅ |
| 2 | Demonstrate meaningful collaboration among specialised agents | Every run's trace contains all five agents (`test_langgraph_spec_example_passes_first_review`). Research and Logistics outputs are both consumed by scheduling; Review's directives change Research and Logistics behaviour on the next pass | ✅ |
| 3 | Generate realistic schedules and estimated budgets | Days are chronological, each has lunch and dinner, no attraction repeats, day 1 starts from DXB, legs carry mode/duration/RTA fare; budget has four categories with provenance (`test_schedule_is_chronological…`, `test_budget_has_four_categories…`) | ✅ |
| 4 | Detect and revise at least one itinerary constraint violation | Tight-budget scenario: revision 0 flags `OVER_BUDGET`, hotel cap applied, revision 1 approved (`test_langgraph_tight_budget_revises_then_passes`) | ✅ |
| 5 | Visualise agent execution and compare LangGraph and CrewAI approaches | Live agent trace and revisions table in the UI; both modes return the same `Itinerary`; crew structure verified (`test_crew_has_five_agents_and_async_research`) | ✅ |

## Scenario results (LangGraph mode)

| Scenario | Request | Passes | Totals per pass (AED) | Budget (AED) | Outcome | Time |
|---|---|---|---|---|---|---|
| Spec example | 4 days, AED 5,000, culture/food/beach, affordable, avoid crowds | 1 | 1,198 | 5,000 | Approved first time; 12 stops, no crowded venues | 10–20 ms |
| Tight budget | 3 days, AED 1,200, culture/beach | 2 | 1,644 → 903 | 1,200 | `OVER_BUDGET` detected → "Cap hotel at AED 210/night" → approved | 11 ms |
| Impossible budget | 5 days, AED 300, culture | 4 | 2,602 → 3,280 → 1,794 → 1,794 | 300 | Stops at the revision cap with `passed=False` and 3 priced alternatives | 17 ms |
| Family week | 7 days, 4 people, AED 12,000, beach/nature/adventure | 4 | 15,343 → 12,248 → 12,250 → 9,890 | 12,000 | Over budget on the first draft; hotel cap, free attractions and a meal cap bring it under → approved | 20 ms |
| No budget given | "Dubai trip, I like beaches" | 1 | 1,711 | none | Approved; budget check skipped and shown as an assumption | 8 ms |
| Unsupported | 10-day trip / Abu Dhabi | — | — | — | Scope message shown in UI, no exception | — |

Agent trace sizes: 14 events for a single pass, 25 for one revision, 47 for the full three-revision loop — every agent start, output and revision request is recorded and displayed. The first run in a process includes module import time (≈1 s); subsequent plans take tens of milliseconds.

## Test suite

```
pytest
38 passed
```

| File | Covers |
|---|---|
| `tests/test_agents.py` (11) | Parsing (spec example, word numbers, nights, USD, assumptions, scope errors), crowd filtering, schedule validity, budget categories and night counting, no-budget handling, revision directives, 7-day niche trip |
| `tests/test_modes.py` (7) | Graph topology (parallel fan-out, join, feedback loop, conditional edge), spec example, tight-budget revision, impossible-budget cap, CrewAI tools and session, crew composition (5 agents, 7 tasks, async research/hotel, single delegating agent), missing-key handling |
| `tests/test_tools.py` (16) | Google Routes parsing and every failure mode, Overpass parsing and failures, weather forecast vs seasonal fallback and advisories, no calls when a source is disabled, start-date parsing in several forms |
| `tests/test_cli.py` (4) | Engine metrics, comparison capturing a missing-key failure, CLI text / JSON / Markdown output |

CI (`.github/workflows/ci.yml`) runs the suite and then drives the Streamlit app headlessly through a full plan on every push.

Reproduce the scenario table at any time with `python scripts/evaluate.py`.

## CrewAI mode

CrewAI mode requires an LLM key and is therefore exercised manually rather than in the automated suite. With a key configured, the crew runs the same five tools in order, the Quality Reviewer's verdict is cross-checked by the deterministic reviewer, and any tool an agent skips is computed and logged so the itinerary is always complete. Without a key, the UI shows the crew blueprint (agents, tools, tasks) in place of a run.

## Observations

- The deterministic core makes the comparison fair: both frameworks see the same data and the same specialists, so differences in the trace are differences in orchestration, not in planning quality.
- Revision levers escalate in a fixed order (hotel cap → prefer free → meal cap → fewer stops), which makes the review loop explainable: the revisions table reads as a short story of how the plan was brought under budget.
- The impossible-budget case shows the cap working as designed — the planner does not loop forever and does not silently return an over-budget plan as if it passed; it reports the failure and offers alternatives.
