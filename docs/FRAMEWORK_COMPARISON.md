# LangGraph vs CrewAI — the same trip, two ways of coordinating it

Both engines use the same five specialists, the same data and the same validation rules, and return the same `Itinerary`. What differs is how the work is coordinated. That makes the comparison about orchestration, not about planning quality.

## Side by side

| | LangGraph (`planner/langgraph_mode.py`) | CrewAI (`planner/crewai_mode.py`) |
|---|---|---|
| Mental model | A **graph**: nodes are agents, edges are the workflow | A **team**: agents have roles, goals and tools; tasks are delegated |
| Shared context | One typed `PlanState` dictionary every node reads and writes | A `PlanningSession` every tool writes to, plus task outputs passed as context |
| Parallel research | `parse → research` and `parse → hotel` edges; LangGraph runs both in one superstep and joins at `schedule` | `research` and `hotel` tasks marked `async_execution=True`; `schedule` waits on both |
| Decisions | A conditional edge after `review` chooses `finalize` or `revise` | The Quality Reviewer agent decides, and can delegate back to Logistics or Budget |
| Feedback loop | Explicit edges `revise → research` and `revise → hotel`; the graph itself contains the cycle | The runner re-briefs the crew with the reviewer's directives as `{feedback}` and kicks off again |
| LLM | Optional — planning is deterministic; the LLM writes the summary | Required — the LLM drives each agent's reasoning and tool use |
| Determinism | Same input, same plan, every time | Tool results are deterministic; the sequence and prose are not |
| Failure handling | Pydantic validation at the boundary; graph errors surface as exceptions | Tools refuse to run out of order; any tool an agent skips is filled in deterministically and logged |
| Observability | Every node emits start/output events; the graph can be drawn from `get_graph()` | Step callbacks on each agent action, plus the same tool events |
| Typical run | ~20 ms for a four-day trip | Tens of seconds (several LLM calls per task) |

## When each fits

**LangGraph** suits pipelines whose structure is known and whose constraints are hard: you want the loop, the join and the exit condition written down and testable. Here it carries the production path: the traveller-facing app runs on it, with or without an LLM key.

**CrewAI** suits open-ended collaboration where the plan itself is uncertain and the division of labour benefits from role framing and delegation. Here it demonstrates the same work as a team of specialists reasoning over tools; its results are cross-checked by the same rule-based reviewer so the two engines are judged by one standard.

## What is identical by design

- `planner/agents.py` — the five specialists as functions
- `planner/schemas.py` — every model, including the `Itinerary` both engines return
- `data/dubai.json` and the live-data tools
- The revision levers and their order: hotel cap → prefer free attractions → meal cap → fewer stops per day
- `MAX_REVISIONS = 3`

## Try both

```bash
python cli.py "Plan a 3-day trip to Dubai with AED 1,200, I love culture and beaches" --engine both
```

or open the app with `?engine=crew` appended to the URL (an LLM key must be configured).
