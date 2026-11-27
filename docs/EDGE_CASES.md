# Edge-case plan

Each row names an input the spec implies but does not spell out, the behaviour a user would reasonably expect, and how the prototype handles it. **Handled** means there is code and a test; **Partial** means the safe behaviour is in place and a refinement is on the roadmap; **Roadmap** means the integration point exists and is documented.

## Input parsing

| Input | Expected behaviour | Status |
|---|---|---|
| No day count ("a Dubai trip for AED 3000") | Assume 3 days, show the assumption | Handled |
| Day count outside 1–7 ("10-day trip") | Clear message: Dubai trips of 1–7 days only; no crash | Handled |
| Nights instead of days ("3 nights") | Treat as 4 days | Handled |
| Word numbers ("four-day") | Parsed as 4 | Handled |
| No budget | Skip the budget check, say so; never flag `OVER_BUDGET` | Handled |
| USD budget ("$1,000") | Convert at 3.6725 and record the assumption | Handled |
| Budget with thousands separator ("AED 5,000") | Parsed as 5000 | Handled |
| Another city ("Abu Dhabi", "Paris") | Message: only Dubai is supported | Handled |
| No interests ("plan a Dubai trip") | Use all attractions, ranked by rating | Handled |
| Group travellers ("for 2 people") | Food, activities and transport scale by travellers; rooms = ceil(n/2) | Handled |
| Start date in several forms ("from 20 December", "starting 2026-12-20", "Dec 5, 2027") | Parsed; a missing year means the next occurrence | Handled |
| Start date in the past or an impossible date ("31 February") | Ignored rather than failing; the plan simply has no weather notes | Handled |

## Planning

| Situation | Expected behaviour | Status |
|---|---|---|
| Budget achievable after revision (AED 1,200 / 3 days) | ≥1 revision, then pass | Handled |
| Budget impossible (AED 300 / 5 days) | Stop after 3 revisions, return best effort with `passed=False` and concrete alternatives | Handled |
| Avoid crowds + 7 days + one niche interest | Runs out of matching places gracefully: free-time notes, no repeats, no crash | Handled |
| Attraction closed when the schedule reaches it | Schedule waits for opening or drops the stop | Partial (opening hours used, no wait logic) |
| Same restaurant twice | Allowed only after all others used | Handled |
| Hotel tier has no hotel under the cap | Fall back to cheapest hotel overall | Handled |

## Runtime

| Situation | Expected behaviour | Status |
|---|---|---|
| No LLM key, LangGraph mode | Runs fully; narrative section says "set a key for a written summary" | Handled |
| No LLM key, CrewAI mode | Shows the crew blueprint (agents, tools, tasks) and a notice; does not crash | Handled |
| LLM call fails mid-run (CrewAI) | Error shown in the trace; deterministic reviewer still produces a result from whatever tools ran | Partial |
| CrewAI agent skips a tool | Runner fills the gap deterministically and logs it | Handled |
| Trip starts more than 16 days out | Weather notes show the month's typical highs instead of a forecast | Handled |
| Weather service down or slow | Falls back to seasonal averages; never blocks the plan | Handled |
| Google Routes or Overpass unreachable, rate-limited or returning bad data | Leg estimates and curated restaurants are used; a warning goes to the log, nothing to the traveller | Handled |
| Live APIs enabled without a Google key | Routes stays off, Overpass and weather still run | Handled |
| Live feed written from parallel worker threads | Events are collected and drawn from the main thread, so Streamlit's render order is never corrupted | Handled |
