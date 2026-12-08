# Dubai AI Travel Planner — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the backend that turns a plain-English Dubai travel request into a validated, budget-checked, day-by-day itinerary, rendered by the Streamlit frontend already in the repo.

**Architecture:** Five specialised agents run as nodes in a LangGraph state graph with shared typed state, a parallel research/accommodation step, a conditional edge after review and a bounded revise loop. Agents reason; typed deterministic tools produce every number. The domain core (schemas, agents, validation, tools) never imports LangGraph; only `planner/graph.py` does. Dubai data is gathered once by an offline build step into a committed dataset, so the live app calls at most two optional external services.

**Tech Stack:** Python 3.11 · LangGraph 1.2 · LangChain `init_chat_model` (default `anthropic:claude-opus-5-5`) · Pydantic v2 · Streamlit ≥ 1.50 with pydeck and Altair · httpx · PyYAML · pytest.

**Spec:** [ARCHITECTURE.md](ARCHITECTURE.md) (design baseline) · [Project Context/Problem Statement.md](Project%20Context/Problem%20Statement.md) (requirements) · [FRONTEND_DESIGN.md](FRONTEND_DESIGN.md) (kept-code contract) · [Research.md](Research.md) (live source checks).

---

## Global Constraints

- Python 3.11. Dependencies pinned in `requirements.txt`; `streamlit>=1.50`, `langgraph`, `langchain`, `pydantic>=2`, `httpx`, `pyyaml`, `pydeck`, `altair`, `pandas`, `pytest`.
- **Only `planner/graph.py` may import `langgraph`.** Every other module under `planner/` must import cleanly without it. A test asserts this.
- Dubai only; `days` is 1–7; every amount is AED; flights are excluded from the budget.
- **Agents reason; tools calculate.** No distance, duration, fare, price or total may come from an LLM.
- Every price, duration and place record carries `Provenance`: `verified`, `api` or `estimated`. A budget line is `verified` only when every priced item in it is verified.
- `MAX_REVISIONS = 3` (at most four passes: draft + 3 revisions).
- Default model `anthropic:claude-opus-5-5` via `init_chat_model`, read from `LLM_MODEL` in `provider:model` form. Structured output against the Pydantic JSON schema — never forced `tool_choice`. At most one LLM call per agent per pass.
- Every LLM path and every external call has a deterministic fallback. A missing key or a dead API reduces richness, never availability.
- `HTTP_TIMEOUT_S` default `5`; every external response cached on disk under `CACHE_DIR` (default `.cache/`).
- **The kept frontend is the contract.** `app.py` and `planner/ui.py` are not rewritten except for the one wiring change in Task 15. Every model field, enum value and literal string they read is fixed by them, not by this plan.
- Event `agent` values must be exactly these five strings, because `planner/ui.py:FRIENDLY_AGENT` keys on them: `"Orchestrator"`, `"Destination Research"`, `"Logistics"`, `"Budget"`, `"Review"`.
- No framework names, agent names or technical terms in any traveller-facing string.
- Tests never touch the network. Tests needing a real model or a live API are marked `@pytest.mark.live` and are deselected by default (`addopts = -m "not live"` in `pytest.ini`).
- Commits are local only. Do not push.

---

## Review Focus

Five input classes the spec implies but no task's happy-path tests exercise. Each line's test is added to the task named, in that task's own step style.

1. **Budget in a non-AED currency while Frankfurter is unreachable** — the trip is still planned, converted at the fixed peg 3.6725, and the conversion appears in `request.assumptions`. *(Task 7 and Task 8.)*
2. **No budget given** (the composer's slider at 0, or no amount in the text) — `budget_aed` is `None`, `OVER_BUDGET` is never raised, `within_budget` is `True`, `alternatives` is empty, and nothing divides by the budget. *(Task 11 and Task 12.)*
3. **A 1-day trip** — accommodation is charged for 1 night (`max(days - 1, 1)`), the day starts from the airport, and both a lunch and a dinner are scheduled. *(Task 10 and Task 11.)*
4. **A request naming no interests** — research still returns a ranked, non-empty set of places and `PREFERENCE_MISMATCH` never fires for an empty interest list. *(Task 9 and Task 12.)*
5. **Candidate pool exhausted by exclusions after repeated revisions** — days come back with fewer stops and a free-time note, no attraction repeats, `days` is never empty and `area_focus` is always set, so the map and timeline still render. *(Task 10.)*

---

## File Structure

New files, and what each owns. Paths follow ARCHITECTURE.md §16.

| File | Responsibility |
|---|---|
| `planner/config.py` | Settings read from environment, with defaults |
| `planner/schemas.py` | Every Pydantic model and enum; the frontend contract |
| `planner/events.py` | `EventLog`, agent name constants |
| `planner/llm.py` | Chat model factory, `is_configured()`, structured-output helper |
| `planner/tools/places.py` | Dataset place search and lookup |
| `planner/tools/pricing.py` | Ticket and meal prices with provenance |
| `planner/tools/fares.py` | RTA metro and taxi fares |
| `planner/tools/routes.py` | Leg between two waypoints: Google Routes → travel-time table → estimate |
| `planner/tools/weather.py` | Open-Meteo forecast, typical-month fallback |
| `planner/tools/currency.py` | Frankfurter conversion, fixed-peg fallback |
| `planner/agents/orchestrator.py` | Parse, revise, finalize, narrative; `UnsupportedRequestError` |
| `planner/agents/research.py` | Candidate scoring and ranking |
| `planner/agents/logistics.py` | Accommodation choice; day scheduling |
| `planner/agents/budget.py` | Category formulas and alternatives |
| `planner/agents/review.py` | Review agent wrapper and optional critique |
| `planner/validation/rules.py` | The six deterministic checks |
| `planner/validation/revision.py` | Violation → directive escalation policy |
| `planner/prompts/*.md` | One prompt per agent |
| `planner/graph.py` | `PlanState`, nodes, router, compiled graph — the only LangGraph import |
| `planner/service.py` | `run_plan` facade |
| `data/repository.py` | Load and validate the dataset |
| `data/curation.yaml` | Chosen places and hand-checked facts with source URLs |
| `data/dubai.json`, `data/travel_times.json` | Built, committed dataset |
| `scripts/build_dataset.py` | Offline build step |
| `tests/fixtures/dataset/` | Small hand-written dataset used by every unit, tool and UI test, selected with `DATASET_DIR` |

Modified: `app.py` (Task 15, one wiring change).

---

## Task 1: Project scaffold and configuration

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `.env.example`, `planner/__init__.py`, `planner/config.py`, `planner/agents/__init__.py`, `planner/tools/__init__.py`, `planner/validation/__init__.py`, `tests/__init__.py`
- Test: `tests/unit/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `planner.config.Settings` (frozen dataclass) and `planner.config.settings` — a module-level instance read by every other module. Fields and defaults exactly as ARCHITECTURE.md §15: `llm_model: str = "anthropic:claude-opus-5-5"`, `use_weather: bool = True`, `use_fx: bool = True`, `google_maps_api_key: str | None = None`, `http_timeout_s: float = 5.0`, `cache_dir: Path = Path(".cache")`, `dataset_dir: Path = Path("data")`, `max_revisions: int = 3`, `overpass_urls: tuple[str, ...]`, `osrm_url: str`, `build_user_agent: str`. Plus `def load_settings(env: Mapping[str, str] | None = None) -> Settings`.

- [ ] **Step 1: Write the failing test**

```python
def test_defaults_match_architecture():
    s = load_settings({})
    assert (s.llm_model, s.http_timeout_s, s.max_revisions) == ("anthropic:claude-opus-5-5", 5.0, 3)
    assert s.use_weather and s.use_fx and s.google_maps_api_key is None

def test_environment_overrides_and_bool_parsing():
    s = load_settings({"LLM_MODEL": "openai:gpt-4o", "USE_WEATHER": "false", "HTTP_TIMEOUT_S": "9"})
    assert (s.llm_model, s.use_weather, s.http_timeout_s) == ("openai:gpt-4o", False, 9.0)

def test_the_dataset_directory_can_be_pointed_elsewhere():
    """Lets tests and trimmed demos run against a dataset other than data/."""
    assert load_settings({}).dataset_dir == Path("data")
    assert load_settings({"DATASET_DIR": "tests/fixtures/dataset"}).dataset_dir == Path("tests/fixtures/dataset")
```

- [ ] **Step 2: Run the test and watch it fail**

Run: `pytest tests/unit/test_config.py -v` · Expected: FAIL, `ModuleNotFoundError: planner.config`

- [ ] **Step 3: Write `requirements.txt`, `pytest.ini` and `.env.example`**

`requirements.txt` pins the stack in Global Constraints. `pytest.ini` sets `addopts = -m "not live"` and registers the `live` marker. `.env.example` lists every variable in ARCHITECTURE.md §15 plus `DATASET_DIR`, each with its default and a one-line comment, and no real keys.

- [ ] **Step 4: Implement `load_settings` and `Settings` in `planner/config.py`**

`load_settings` defaults `env` to `os.environ`. Booleans accept `true/1/yes` case-insensitively; anything else is `False`.

- [ ] **Step 5: Run the test and watch it pass**

Run: `pytest tests/unit/test_config.py -v` · Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add requirements.txt pytest.ini .env.example planner tests
git commit -m "feat: project scaffold and configuration"
```

---

## Task 2: Schemas — the frontend contract

**Files:**
- Create: `planner/schemas.py`
- Test: `tests/unit/test_schemas.py`

**Interfaces:**
- Consumes: nothing.
- Produces: every model in ARCHITECTURE.md §6, as Pydantic v2 `BaseModel`s. The literal values below are fixed by `planner/ui.py` and `app.py` and must not be renamed:

```python
class Interest(StrEnum):   # ui.py renders interest.value in "Matches your interests"
    CULTURE = "culture"; FOOD = "food"; BEACH = "beach"; SHOPPING = "shopping"
    ADVENTURE = "adventure"; NATURE = "nature"; NIGHTLIFE = "nightlife"; FAMILY = "family"

class Provenance(StrEnum):
    VERIFIED = "verified"; API = "api"; ESTIMATED = "estimated"

Mode = Literal["walk", "metro", "taxi"]                     # ui.MODE_ICON keys
ItemKind = Literal["attraction", "lunch", "dinner"]          # ui.KIND_ICON keys
Category = Literal["accommodation", "food", "transport", "activities"]  # ui.budget_chart labels
Tier = Literal["budget", "mid", "luxury"]
EventKind = Literal["start", "output", "revision", "error"]
```

Models and their fields, as the class diagram in §6: `TripRequest`, `Place`, `Hotel`, `Leg`, `ScheduledItem`, `DayPlan`, `Budget`, `BudgetLine`, `ReviewResult`, `Violation`, `RevisionDirectives`, `Snapshot`, `AgentEvent`, `ResearchResult`, `Itinerary`, plus `DayWeather(date: date | None, high_c: float, rain: bool, provenance: Provenance)`.

Fixed by the frontend: `ScheduledItem.start`/`.end` are `datetime.time`; `Snapshot.hotel` is the hotel's **name** as `str`; `Snapshot.applied` is `list[str]`; `Budget.total_aed` and `Budget.within_budget` are computed properties; `Itinerary.narrative` is `str | None`; `TripRequest.travelers` (US spelling) and `TripRequest.assumptions: list[str]`.

- [ ] **Step 1: Write the failing test**

```python
def test_total_is_the_sum_of_lines_and_within_budget_follows_it():
    budget = Budget(lines=[line("accommodation", 600), line("food", 400)], budget_aed=1200)
    assert budget.total_aed == 1000 and budget.within_budget is True

def test_within_budget_is_true_when_no_budget_was_given():
    assert Budget(lines=[line("food", 9000)], budget_aed=None).within_budget is True

def test_trip_length_is_bounded_to_the_supported_range():
    with pytest.raises(ValidationError):
        TripRequest(raw_text="x", days=8)

def test_research_result_round_trips_through_json():
    assert ResearchResult.model_validate_json(sample_research().model_dump_json()) == sample_research()
```

- [ ] **Step 2: Run the test and watch it fail**

Run: `pytest tests/unit/test_schemas.py -v` · Expected: FAIL, `ModuleNotFoundError: planner.schemas`

- [ ] **Step 3: Implement the models in `planner/schemas.py`**

`days: int = Field(ge=1, le=7)`, `crowd_level: int = Field(ge=1, le=5)`, `popularity: float = Field(ge=0, le=1)`. `total_aed` and `within_budget` are `@computed_field` properties; `within_budget` is `True` when `budget_aed is None`. `AgentEvent.ts` defaults to `datetime.now()`.

- [ ] **Step 4: Run the test and watch it pass**

Run: `pytest tests/unit/test_schemas.py -v` · Expected: 4 passed

- [ ] **Step 5: Add a contract test that the kept frontend's names all exist**

```python
def test_every_field_the_frontend_reads_exists():
    """planner/ui.py and app.py are kept code; these names are the contract."""
    assert {"days", "travelers", "budget_aed", "interests", "avoid_crowds", "assumptions"} <= set(TripRequest.model_fields)
    assert {"lines", "budget_aed", "alternatives"} <= set(Budget.model_fields)
    assert {"revision", "hotel", "total_aed", "violations", "applied"} <= set(Snapshot.model_fields)
    assert {"request", "hotel", "days", "budget", "review", "snapshots", "events", "narrative"} <= set(Itinerary.model_fields)
```

- [ ] **Step 6: Run the whole file and commit**

Run: `pytest tests/unit/test_schemas.py -v` · Expected: 5 passed

```bash
git add planner/schemas.py tests/unit/test_schemas.py
git commit -m "feat: typed schemas for the plan contract"
```

---

## Task 3: Event log and LLM provider

**Files:**
- Create: `planner/events.py`, `planner/llm.py`
- Test: `tests/unit/test_events.py`, `tests/unit/test_llm.py`

**Interfaces:**
- Consumes: `AgentEvent`, `settings`.
- Produces:

```python
# planner/events.py
ORCHESTRATOR, RESEARCH, LOGISTICS, BUDGET, REVIEW = "Orchestrator", "Destination Research", "Logistics", "Budget", "Review"

class EventLog:
    def __init__(self, listener: Callable[[AgentEvent], None] | None = None) -> None: ...
    def emit(self, agent: str, kind: EventKind, summary: str, data: dict | None = None) -> AgentEvent: ...
    @property
    def events(self) -> list[AgentEvent]: ...

# planner/llm.py
def is_configured() -> bool: ...                                   # app.py calls llm.is_configured()
def get_model(): ...                                               # cached init_chat_model instance, or None
def structured(prompt: str, schema: type[ModelT], context: str) -> ModelT | None: ...
```

`structured` returns `None` on any failure — missing key, timeout, provider error, or output that fails validation — so every caller falls back to its baseline policy with one branch.

- [ ] **Step 1: Write the failing tests**

```python
def test_emit_records_the_event_and_forwards_it_to_the_listener():
    seen = []; log = EventLog(seen.append)
    log.emit(RESEARCH, "output", "Found 12 places you'll love")
    assert len(log.events) == 1 and seen[0].agent == "Destination Research"

def test_a_listener_that_raises_cannot_break_a_run():
    log = EventLog(lambda event: (_ for _ in ()).throw(RuntimeError("UI gone")))
    log.emit(BUDGET, "output", "Priced it up")
    assert len(log.events) == 1

def test_agent_names_match_the_frontend_mapping():
    from planner.ui import FRIENDLY_AGENT
    assert {ORCHESTRATOR, RESEARCH, LOGISTICS, BUDGET, REVIEW} <= set(FRIENDLY_AGENT)

def test_structured_returns_none_when_no_key_is_configured(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert structured("any", TripRequest, "any") is None

def test_structured_returns_none_when_the_model_returns_invalid_output(fake_model):
    fake_model.reply = {"days": 99}
    assert structured("any", TripRequest, "any") is None
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_events.py tests/unit/test_llm.py -v` · Expected: FAIL, modules not found

- [ ] **Step 3: Implement `EventLog` and the LLM factory**

`emit` appends then calls the listener inside `try/except Exception`, logging the failure at `WARNING`. `get_model` is `functools.lru_cache`d over `settings.llm_model` and calls `init_chat_model`. `structured` uses `model.with_structured_output(schema)` — never `tool_choice` — and catches `Exception` broadly.

- [ ] **Step 4: Run the tests and watch them pass**

Run: `pytest tests/unit/test_events.py tests/unit/test_llm.py -v` · Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add planner/events.py planner/llm.py tests/unit
git commit -m "feat: event log and LLM provider with safe fallbacks"
```

---

## Task 4: Dataset repository and the test fixture dataset

**Files:**
- Create: `data/__init__.py`, `data/repository.py`, `tests/fixtures/dataset/dubai.json`, `tests/fixtures/dataset/travel_times.json`, `tests/conftest.py`
- Test: `tests/unit/test_repository.py`

**Interfaces:**
- Consumes: `planner.schemas`.
- Produces:

```python
class Dataset(BaseModel):
    attractions: list[Place]; restaurants: list[Place]; hotels: list[Hotel]
    metro_stations: list[MetroStation]; fares: Fares; typical_weather: dict[int, MonthWeather]
    airport: Airport; built_at: date

def load_dataset(path: Path | None = None) -> Dataset: ...      # cached; defaults to settings.dataset_dir / "dubai.json"
def load_travel_times(path: Path | None = None) -> TravelTimes: ...
class TravelTimes:
    def lookup(self, from_id: str, to_id: str) -> tuple[float, int] | None: ...   # (km, minutes)
def validate_dataset(dataset: Dataset) -> list[str]: ...        # the coverage rules of ARCHITECTURE.md §10.2
```

`MetroStation(id, name, line, lat, lon, zone)`, `Fares(nol_silver_by_zones: dict[int, float], taxi_flagfall, taxi_per_km, taxi_minimum, taxi_airport_flagfall, source_url, checked_on)`, `MonthWeather(mean_high_c, rain_days)`, `Airport(name, lat, lon)` live in `planner/schemas.py` and are added here.

The fixture dataset is hand-written and deliberately small, and every later task's unit tests use it through the `dataset` fixture in `conftest.py`: 8 attractions across 4 areas (3 of them free, 2 with `crowd_level` 5, one indoor-only, one open 10:00–17:00 to force the opening-hours path), 6 restaurants covering all 4 areas, 5 hotels (2 budget, 2 mid, 1 luxury), 4 metro stations in zones 1 and 2, a complete fare table, 12 months of typical weather, and a DXB record. `travel_times.json` holds every pair among them.

- [ ] **Step 1: Write the failing test**

```python
def test_loads_the_fixture_and_validates_against_the_schemas(fixture_dir):
    dataset = load_dataset(fixture_dir / "dubai.json")
    assert len(dataset.attractions) == 8 and dataset.fares.source_url.startswith("https://")

def test_validation_reports_an_area_with_attractions_but_no_restaurant(dataset):
    broken = dataset.model_copy(update={"restaurants": []})
    assert any("restaurant" in problem for problem in validate_dataset(broken))

def test_travel_times_lookup_is_symmetric_and_returns_none_for_unknown_pairs(travel_times):
    assert travel_times.lookup("a1", "a2") == travel_times.lookup("a2", "a1")
    assert travel_times.lookup("a1", "nope") is None
```

- [ ] **Step 2: Run it and watch it fail**

Run: `pytest tests/unit/test_repository.py -v` · Expected: FAIL, `ModuleNotFoundError: data.repository`

- [ ] **Step 3: Hand-write the fixture dataset files**

Real Dubai coordinates and plausible values, so later schedule and fare tests read like the live system. Every record carries its `provenance`.

- [ ] **Step 4: Implement `data/repository.py` and the `dataset`, `travel_times`, `fixture_dir` fixtures in `conftest.py`**

`load_dataset` is `lru_cache`d by resolved path and raises a clear `DatasetError` when the file is missing or fails validation. With no `path` it resolves `settings.dataset_dir`, so `DATASET_DIR` points the whole app at another dataset — which is how Task 15 runs the UI against the fixture before the real dataset exists. `validate_dataset` returns a list of human-readable problems: schema breaks, an attraction missing price, duration or opening hours, fewer than 10 neighbourhoods, an attraction area with no restaurant, a tier with fewer than three hotels, a missing travel-time pair. It returns problems rather than raising, so Task 16's build step and Task 17's dataset test can both use it. The fixture dataset is exempt from the size thresholds via a `strict: bool = True` argument.

- [ ] **Step 5: Run the test and watch it pass**

Run: `pytest tests/unit/test_repository.py -v` · Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add data tests/fixtures tests/conftest.py tests/unit/test_repository.py planner/schemas.py
git commit -m "feat: dataset repository with validation and a test fixture dataset"
```

---

## Task 5: Place, price and fare tools

**Files:**
- Create: `planner/tools/places.py`, `planner/tools/pricing.py`, `planner/tools/fares.py`
- Test: `tests/tools/test_places.py`, `tests/tools/test_pricing.py`, `tests/tools/test_fares.py`

**Interfaces:**
- Consumes: `data.repository.load_dataset`, `planner.schemas`.
- Produces:

```python
# places.py
def search_places(kind: Literal["attraction", "restaurant"], interests: Sequence[Interest] = (),
                  exclude_ids: Collection[str] = (), area: str | None = None,
                  dataset: Dataset | None = None) -> list[Place]: ...
def get_place_details(place_id: str, dataset: Dataset | None = None) -> Place: ...   # raises KeyError

# pricing.py
def price_lookup(place: Place) -> tuple[float, Provenance]: ...
BREAKFAST_ALLOWANCE_AED = 35.0

# fares.py
def get_fare(mode: Mode, distance_km: float, origin: Waypoint, destination: Waypoint,
             dataset: Dataset | None = None) -> tuple[float, Provenance]: ...
def nearest_station(point: Waypoint, dataset: Dataset) -> tuple[MetroStation, float] | None: ...  # within 800 m
```

`Waypoint` is a `Protocol` in `planner/tools/routes.py` (Task 6) requiring `id`, `name`, `lat`, `lon`, `near_metro`; `Place`, `Hotel` and `Airport` all satisfy it. Define it in Task 6 and import it here under `TYPE_CHECKING` to keep the import direction clean.

- [ ] **Step 1: Write the failing tests**

```python
def test_search_ranks_nothing_but_filters_by_interest_and_exclusions(dataset):
    found = search_places("attraction", [Interest.BEACH], exclude_ids={"a3"}, dataset=dataset)
    assert all(Interest.BEACH in place.tags for place in found) and "a3" not in {p.id for p in found}

def test_search_with_no_interests_returns_every_place_of_that_kind(dataset):
    assert len(search_places("attraction", [], dataset=dataset)) == 8

def test_walking_is_free_and_metro_fare_comes_from_the_zone_table(dataset):
    assert get_fare("walk", 0.8, origin, destination, dataset) == (0.0, Provenance.VERIFIED)
    assert get_fare("metro", 6.0, zone1_place, zone2_place, dataset) == (dataset.fares.nol_silver_by_zones[2], Provenance.VERIFIED)

def test_a_taxi_leg_touching_the_airport_uses_the_airport_flagfall(dataset):
    fare, _ = get_fare("taxi", 10.0, dataset.airport, hotel, dataset)
    assert fare == pytest.approx(dataset.fares.taxi_airport_flagfall + 10.0 * dataset.fares.taxi_per_km)

def test_a_short_taxi_leg_is_charged_the_minimum_fare(dataset):
    assert get_fare("taxi", 0.5, place_a, place_b, dataset)[0] == dataset.fares.taxi_minimum

def test_a_free_attraction_prices_at_zero_and_stays_verified(dataset):
    assert price_lookup(free_place) == (0.0, Provenance.VERIFIED)
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/tools -v` · Expected: FAIL, modules not found

- [ ] **Step 3: Implement the three tools**

`search_places` filters only; ranking belongs to the Research agent (Task 9). Metro fare: zones crossed = `abs(from_zone - to_zone) + 1`, looked up in `nol_silver_by_zones`. Taxi fare: `max(flagfall + per_km * distance_km, minimum)`, with `taxi_airport_flagfall` when either end is the airport. Walking is always `0.0, VERIFIED`. `price_lookup` returns the place's `cost_aed` and its own provenance.

- [ ] **Step 4: Run them and watch them pass**

Run: `pytest tests/tools -v` · Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add planner/tools tests/tools
git commit -m "feat: place, price and RTA fare tools"
```

---

## Task 6: Routing tool — three sources, one `Leg`

**Files:**
- Create: `planner/tools/routes.py`
- Test: `tests/tools/test_routes.py`

**Interfaces:**
- Consumes: `fares.get_fare`, `fares.nearest_station`, `data.repository.load_travel_times`, `settings`.
- Produces:

```python
class Waypoint(Protocol):
    id: str; name: str; lat: float; lon: float; near_metro: str | None

def route_between(origin: Waypoint, destination: Waypoint, *, dataset=None, travel_times=None) -> Leg: ...
def haversine_km(origin: Waypoint, destination: Waypoint) -> float: ...
def choose_mode(straight_km: float, origin: Waypoint, destination: Waypoint, dataset) -> Mode: ...
```

Source order, per ARCHITECTURE.md §5.4: Google Routes when `GOOGLE_MAPS_API_KEY` is set (tagged `api`), else the travel-time table for taxi legs (tagged `api`), else the distance estimate (tagged `estimated`). Metro and walking legs always use the estimate rules unless Google Routes is on. The fare always comes from `fares.get_fare`, whatever produced the distance.

Mode and time rules, exactly: walk when straight-line ≤ 1 km; metro when both ends are within 800 m of a station and ≥ 3 km apart; taxi otherwise. Road distance = straight-line × 1.3. Speeds: walk 4.5, metro 35, taxi 30 km/h. Access time: metro +12 min, taxi +5 min.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_short_hop_is_a_free_walking_leg(dataset):
    leg = route_between(near_a, near_b, dataset=dataset)          # 0.6 km apart
    assert (leg.mode, leg.cost_aed, leg.provenance) == ("walk", 0.0, Provenance.ESTIMATED)
    assert leg.duration_min == round(0.6 * 1.3 / 4.5 * 60)

def test_two_metro_served_places_far_apart_take_the_metro(dataset):
    assert route_between(metro_place_a, metro_place_b, dataset=dataset).mode == "metro"

def test_a_taxi_leg_prefers_the_travel_time_table_over_the_estimate(dataset, travel_times):
    leg = route_between(place_a, far_place, dataset=dataset, travel_times=travel_times)
    assert (leg.distance_km, leg.duration_min) == travel_times.lookup(place_a.id, far_place.id)
    assert leg.provenance is Provenance.API

def test_a_pair_missing_from_the_table_falls_back_to_the_estimate(dataset, travel_times):
    assert route_between(place_a, unlisted, dataset=dataset, travel_times=travel_times).provenance is Provenance.ESTIMATED

def test_google_routes_is_used_when_a_key_is_set_and_its_failure_falls_back(monkeypatch, fake_http):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")
    fake_http.respond(status=500)
    assert route_between(place_a, far_place).provenance is not Provenance.API
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/tools/test_routes.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Implement `route_between` with the three sources**

Each source is a small private function returning `tuple[float, int] | None`; `route_between` tries them in order and tags the `Leg` with the provenance of the one that answered. The Google call uses `httpx` with `settings.http_timeout_s` and the on-disk cache, and any exception or non-200 returns `None`.

- [ ] **Step 4: Run them and watch them pass**

Run: `pytest tests/tools/test_routes.py -v` · Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add planner/tools/routes.py tests/tools/test_routes.py
git commit -m "feat: routing tool with live, table and estimated sources"
```

---

## Task 7: Weather and currency tools

**Files:**
- Create: `planner/tools/weather.py`, `planner/tools/currency.py`, `planner/http.py`
- Test: `tests/tools/test_weather.py`, `tests/tools/test_currency.py`, `tests/tools/test_http_cache.py`

**Interfaces:**
- Consumes: `settings`, `data.repository` (typical weather).
- Produces:

```python
# planner/http.py — one shared client so every external call has the same timeout, cache and failure shape
def get_json(url: str, params: dict | None = None, *, cache_key: str, ttl_hours: float) -> dict | None: ...

# weather.py
def get_weather(start_date: date | None, days: int, dataset=None) -> list[DayWeather]: ...

# currency.py
AED_PER_USD = 3.6725
def convert_currency(amount: float, from_currency: str) -> tuple[float, str]: ...   # (aed, assumption sentence)
```

`get_json` returns `None` on timeout, non-200, bad JSON or a disabled switch — never raises. `get_weather` uses the Open-Meteo forecast only when `start_date` is within 16 days and `USE_WEATHER` is on (tagged `api`), otherwise the dataset's `typical_weather` for that month, or for the current month when no date was given (tagged `estimated`). `convert_currency` returns the amount unchanged with an empty note when `from_currency` is already AED.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_near_date_uses_the_live_forecast(fake_http, dataset):
    fake_http.respond(json={"daily": {"temperature_2m_max": [31.0], "precipitation_sum": [0.0]}})
    assert get_weather(date.today() + timedelta(days=3), 1, dataset)[0].provenance is Provenance.API

def test_a_far_date_uses_the_typical_month(dataset):
    weather = get_weather(date(2027, 7, 1), 2, dataset)
    assert all(day.provenance is Provenance.ESTIMATED for day in weather) and weather[0].high_c > 35

def test_a_forecast_failure_still_returns_one_entry_per_day(fake_http, dataset):
    fake_http.respond(status=503)
    assert len(get_weather(date.today() + timedelta(days=2), 4, dataset)) == 4

def test_a_live_rate_converts_and_explains_itself(fake_http):
    fake_http.respond(json={"rate": 3.6725})
    aed, note = convert_currency(1000, "USD")
    assert aed == pytest.approx(3672.5) and "USD" in note and "AED" in note

def test_the_fixed_peg_is_used_when_the_rate_service_is_unreachable(fake_http):
    """Review Focus 1: a non-AED budget must still plan when Frankfurter is down."""
    fake_http.respond(status=500)
    aed, note = convert_currency(1000, "USD")
    assert aed == pytest.approx(3672.5) and "3.6725" in note

def test_responses_are_cached_so_a_repeat_call_makes_no_request(fake_http, tmp_path):
    get_json("https://example.test/x", cache_key="x", ttl_hours=24)
    get_json("https://example.test/x", cache_key="x", ttl_hours=24)
    assert fake_http.call_count == 1
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/tools/test_weather.py tests/tools/test_currency.py tests/tools/test_http_cache.py -v` · Expected: FAIL, modules not found

- [ ] **Step 3: Implement the shared client and the two tools**

`get_json` writes JSON responses to `settings.cache_dir / f"{cache_key}.json"` with a timestamp and honours `ttl_hours`; `User-Agent` is `settings.build_user_agent`. Weather is cached per date range, currency per day.

- [ ] **Step 4: Run them and watch them pass**

Run: `pytest tests/tools -v` · Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add planner/http.py planner/tools tests/tools
git commit -m "feat: weather and currency tools with caching and offline fallbacks"
```

---

## Task 8: Orchestrator — understanding the request

**Files:**
- Create: `planner/agents/orchestrator.py`, `planner/prompts/orchestrator.md`
- Modify: `planner/agents/__init__.py` (export `UnsupportedRequestError`, which `app.py` imports)
- Test: `tests/unit/test_parse_request.py`

**Interfaces:**
- Consumes: `llm.structured`, `currency.convert_currency`, `planner.schemas`.
- Produces:

```python
class UnsupportedRequestError(ValueError): ...
def parse_request(text: str) -> TripRequest: ...
def parse_baseline(text: str) -> TripRequest: ...     # the rule-based path, always available
```

`parse_request` tries the LLM first (structured output against `TripRequest`'s JSON schema with the prompt in `planner/prompts/orchestrator.md`), validates the result against the same scope rules as the baseline, and falls back to `parse_baseline` whenever `llm.structured` returns `None` or the result is out of scope in a way the text does not support.

Baseline rules: digits and number words for days; "N nights" → N + 1 days; `AED|dirham|USD|$|EUR|€|GBP|£` with an amount → `budget_aed` (converted via `convert_currency`, with the returned note appended to `assumptions`); an interest keyword map onto `Interest`; "affordable/cheap/budget" → `budget` tier, "luxury/5-star" → `luxury`, else `mid`; "avoid crowds/quieter/less busy" → `avoid_crowds = True`; "for N people" → `travelers`; an ISO or "20 December" date → `start_date`. Defaults are recorded in `assumptions`: no days → 3 days ("We planned 3 days, the usual short stay"); no budget → `budget_aed = None`.

Scope: any city other than Dubai, or more than 7 days, raises `UnsupportedRequestError` with a plain-words message and no technical terms.

- [ ] **Step 1: Write the failing tests**

```python
def test_the_spec_example_parses_completely():
    request = parse_baseline("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy "
                             "cultural attractions, local food, and beaches. I prefer affordable hotels and want "
                             "to avoid crowded places.")
    assert (request.days, request.budget_aed, request.hotel_tier, request.avoid_crowds) == (4, 5000.0, "budget", True)
    assert set(request.interests) == {Interest.CULTURE, Interest.FOOD, Interest.BEACH}

def test_nights_become_days_and_a_group_is_counted():
    request = parse_baseline("Three nights in Dubai for 4 people, around 3000 dirhams")
    assert (request.days, request.travelers, request.budget_aed) == (4, 4, 3000.0)

def test_a_dollar_budget_is_converted_and_the_conversion_is_an_assumption(fake_http):
    """Review Focus 1."""
    fake_http.respond(status=500)
    request = parse_baseline("5 days in Dubai on a $2,000 budget")
    assert request.budget_aed == pytest.approx(7345.0) and any("3.6725" in note for note in request.assumptions)

def test_no_budget_leaves_it_unset_rather_than_zero():
    """Review Focus 2."""
    assert parse_baseline("A long weekend in Dubai, I like beaches").budget_aed is None

def test_missing_length_defaults_to_three_days_and_says_so():
    request = parse_baseline("I'd love to see Dubai's museums")
    assert request.days == 3 and request.assumptions

def test_another_city_is_refused_in_plain_words():
    with pytest.raises(UnsupportedRequestError) as caught:
        parse_baseline("Plan 4 days in Abu Dhabi")
    assert "Dubai" in str(caught.value) and "agent" not in str(caught.value).lower()

def test_too_long_a_trip_is_refused():
    with pytest.raises(UnsupportedRequestError):
        parse_baseline("A 14-day Dubai holiday")

def test_the_llm_path_is_used_when_it_returns_a_valid_request(fake_model):
    fake_model.reply = TripRequest(raw_text="x", days=5, interests=[Interest.NIGHTLIFE])
    assert parse_request("something only a model would get").days == 5

def test_an_llm_failure_falls_back_to_the_rules(fake_model):
    fake_model.fail = True
    assert parse_request("Plan a 4-day trip to Dubai").days == 4
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_parse_request.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Write `planner/prompts/orchestrator.md`**

The system prompt: the agent's role, that it extracts constraints only and invents nothing, the controlled `Interest` vocabulary, and that an unsupported city or length must be reported rather than coerced.

- [ ] **Step 4: Implement `parse_baseline`, then `parse_request`**

Keep the regex table at module level as a named constant per field, so each rule is readable and testable.

- [ ] **Step 5: Run the tests and watch them pass**

Run: `pytest tests/unit/test_parse_request.py -v` · Expected: 9 passed

- [ ] **Step 6: Add the live-model test, deselected by default**

ARCHITECTURE.md §17 asks for one test that parses with a real model. It is the only test in the suite that needs a key.

```python
@pytest.mark.live
def test_a_real_model_parses_a_request_the_rules_would_miss():
    request = parse_request("A fortnight-ish is too long — let's do half a week in Dubai, nothing touristy, modest budget")
    assert 3 <= request.days <= 4 and request.avoid_crowds is True
```

Run: `pytest tests/unit/test_parse_request.py -m live -v` with a key set · Expected: 1 passed. Without a key it is deselected.

- [ ] **Step 7: Commit**

```bash
git add planner/agents planner/prompts tests/unit/test_parse_request.py
git commit -m "feat: orchestrator request parsing with rule-based fallback"
```

---

## Task 9: Destination Research agent

**Files:**
- Create: `planner/agents/research.py`, `planner/prompts/research.md`
- Test: `tests/unit/test_research.py`

**Interfaces:**
- Consumes: `places.search_places`, `weather.get_weather`, `llm.structured`.
- Produces:

```python
def research(request: TripRequest, directives: RevisionDirectives, weather: list[DayWeather],
             dataset=None) -> ResearchResult: ...
def score_place(place: Place, request: TripRequest, directives: RevisionDirectives,
                hot_or_wet: bool) -> float: ...
```

`ResearchResult.attractions` and `.restaurants` are `list[RankedPlace]`, where `RankedPlace(place: Place, score: float, reason: str)` — the reason is what the UI can show for why a place was chosen.

Scoring, per ARCHITECTURE.md §5.3: interest overlap (dominant term), popularity, crowd level (a **hard filter** removing `crowd_level >= 4` when `request.avoid_crowds`), cost (penalised when `directives.prefer_free`), weather fit (indoor places favoured when any day's high ≥ 38 °C or rain is forecast). Anything in `directives.exclude_ids` is removed first. The LLM step rewrites `reason` only; it can never change the order or the set.

- [ ] **Step 1: Write the failing tests**

```python
def test_places_matching_the_traveller_s_interests_rank_first(dataset):
    result = research(request_loving(Interest.BEACH), RevisionDirectives(), mild_weather, dataset)
    assert Interest.BEACH in result.attractions[0].place.tags

def test_crowded_places_are_removed_when_the_traveller_wants_quiet(dataset):
    result = research(request_avoiding_crowds(), RevisionDirectives(), mild_weather, dataset)
    assert all(ranked.place.crowd_level < 4 for ranked in result.attractions)

def test_excluded_places_never_come_back(dataset):
    result = research(any_request(), RevisionDirectives(exclude_ids=["a1", "a2"]), mild_weather, dataset)
    assert {"a1", "a2"}.isdisjoint({ranked.place.id for ranked in result.attractions})

def test_prefer_free_pushes_free_attractions_up(dataset):
    free_first = research(any_request(), RevisionDirectives(prefer_free=True), mild_weather, dataset)
    assert free_first.attractions[0].place.cost_aed == 0

def test_a_hot_day_favours_indoor_places(dataset):
    result = research(any_request(), RevisionDirectives(), july_weather, dataset)
    assert result.attractions[0].place.indoor is True

def test_a_request_with_no_interests_still_returns_a_full_ranking(dataset):
    """Review Focus 4."""
    result = research(TripRequest(raw_text="Dubai", days=3), RevisionDirectives(), mild_weather, dataset)
    assert len(result.attractions) == 8 and len(result.restaurants) == 6

def test_every_ranked_place_carries_a_reason(dataset):
    assert all(ranked.reason for ranked in research(any_request(), RevisionDirectives(), mild_weather, dataset).attractions)
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_research.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Write `planner/prompts/research.md`, then implement scoring and `research`**

Weights live in one named constant dict at module level so the scoring is auditable. The baseline `reason` is assembled from the terms that scored: e.g. "Matches your love of culture, and it's rarely crowded."

- [ ] **Step 4: Run the tests and watch them pass**

Run: `pytest tests/unit/test_research.py -v` · Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add planner/agents/research.py planner/prompts/research.md tests/unit/test_research.py
git commit -m "feat: destination research agent with weighted scoring"
```

---

## Task 10: Logistics agent — accommodation and the day schedule

**Files:**
- Create: `planner/agents/logistics.py`, `planner/prompts/logistics.md`
- Test: `tests/unit/test_accommodation.py`, `tests/unit/test_schedule.py`

**Interfaces:**
- Consumes: `routes.route_between`, `places.search_places`, `research.ResearchResult`.
- Produces:

```python
def choose_hotel(request: TripRequest, directives: RevisionDirectives, dataset=None) -> Hotel: ...
def build_days(request: TripRequest, research: ResearchResult, hotel: Hotel,
               directives: RevisionDirectives, weather: list[DayWeather], dataset=None,
               travel_times=None) -> list[DayPlan]: ...
```

`choose_hotel` filters by `request.hotel_tier` and `directives.max_hotel_nightly_aed`, then scores areas by interest fit and metro access; when the filter empties the list it falls back to the cheapest hotel of any tier and the reason is recorded by the caller.

`build_days` follows the seven-step algorithm in ARCHITECTURE.md §5.4 exactly: group ranked attractions by neighbourhood; order neighbourhoods by distance from the hotel; fill each day with up to `directives.max_attractions_per_day` (default 3) stops from one cluster, never repeating an attraction; order a day's stops nearest-neighbour from the starting point (the airport on day 1, the hotel afterwards); walk the clock from 09:30, adding each leg and waiting for opening time, and defer any stop that would end after closing or after 22:00; keep lunch 12:00–14:00 and dinner 19:30–20:30 free and fill each with the nearest suitable open restaurant; attach a `Leg` to every stop; add free-time and weather notes.

- [ ] **Step 1: Write the failing accommodation tests**

```python
def test_the_chosen_hotel_matches_the_requested_tier(dataset):
    assert choose_hotel(budget_request(), RevisionDirectives(), dataset).tier == "budget"

def test_a_nightly_cap_is_respected(dataset):
    hotel = choose_hotel(any_request(), RevisionDirectives(max_hotel_nightly_aed=210), dataset)
    assert hotel.nightly_aed <= 210

def test_an_impossible_cap_falls_back_to_the_cheapest_stay_rather_than_failing(dataset):
    assert choose_hotel(any_request(), RevisionDirectives(max_hotel_nightly_aed=1), dataset).nightly_aed == min(
        h.nightly_aed for h in dataset.hotels)
```

- [ ] **Step 2: Write the failing schedule tests**

```python
def test_a_day_runs_in_order_and_ends_before_the_cutoff(plan):
    for day in plan:
        starts = [item.start for item in day.items]
        assert starts == sorted(starts) and day.items[-1].end <= time(22, 0)

def test_every_day_has_a_lunch_and_a_dinner(plan):
    assert all({"lunch", "dinner"} <= {item.kind for item in day.items} for day in plan)

def test_no_attraction_appears_twice_in_the_whole_trip(plan):
    ids = [item.place.id for day in plan for item in day.items if item.kind == "attraction"]
    assert len(ids) == len(set(ids))

def test_every_stop_after_the_first_carries_a_leg(plan):
    assert all(item.leg_in for day in plan for item in day.items[1:])

def test_a_stop_is_never_scheduled_outside_its_opening_hours(plan):
    assert all(item.place.opens <= item.start and item.end <= item.place.closes
               for day in plan for item in day.items)

def test_the_cap_on_stops_per_day_is_honoured(dataset, research_result, hotel):
    days = build_days(any_request(), research_result, hotel, RevisionDirectives(max_attractions_per_day=2),
                      mild_weather, dataset)
    assert all(sum(1 for item in day.items if item.kind == "attraction") <= 2 for day in days)

def test_a_one_day_trip_starts_from_the_airport_and_still_eats_twice(dataset, research_result, hotel):
    """Review Focus 3."""
    days = build_days(one_day_request(), research_result, hotel, RevisionDirectives(), mild_weather, dataset)
    assert len(days) == 1 and days[0].items[0].leg_in.from_name == dataset.airport.name
    assert {"lunch", "dinner"} <= {item.kind for item in days[0].items}

def test_an_exhausted_candidate_pool_gives_short_days_rather_than_repeats(dataset, hotel):
    """Review Focus 5."""
    days = build_days(five_day_request(), research_with_two_attractions, hotel, RevisionDirectives(),
                      mild_weather, dataset)
    assert len(days) == 5 and all(day.area_focus for day in days)
    assert any("free time" in note.lower() for day in days for note in day.notes)

def test_a_hot_day_is_noted_for_the_traveller(dataset, research_result, hotel):
    days = build_days(any_request(), research_result, hotel, RevisionDirectives(), july_weather, dataset)
    assert any("Typically" in note or "Forecast" in note for note in days[0].notes)
```

The last assertion is fixed by `planner/ui.py:timeline_html`, which shows a weather icon only for notes starting with `"Forecast"` or `"Typically"`.

- [ ] **Step 3: Run both files and watch them fail**

Run: `pytest tests/unit/test_accommodation.py tests/unit/test_schedule.py -v` · Expected: FAIL, module not found

- [ ] **Step 4: Implement `choose_hotel`**

- [ ] **Step 5: Run the accommodation tests and watch them pass**

Run: `pytest tests/unit/test_accommodation.py -v` · Expected: 3 passed

- [ ] **Step 6: Implement `build_days`**

Write the clock walk as one private function per stage — cluster, order, place, fill meals — so each is readable on its own. `area_focus` is the day's dominant neighbourhood, or the hotel's area when a day has no attraction.

- [ ] **Step 7: Run the schedule tests and watch them pass**

Run: `pytest tests/unit/test_schedule.py -v` · Expected: 9 passed

- [ ] **Step 8: Commit**

```bash
git add planner/agents/logistics.py planner/prompts/logistics.md tests/unit/test_accommodation.py tests/unit/test_schedule.py
git commit -m "feat: logistics agent for accommodation and day scheduling"
```

---

## Task 11: Budget agent

**Files:**
- Create: `planner/agents/budget.py`, `planner/prompts/budget.md`
- Test: `tests/unit/test_budget.py`

**Interfaces:**
- Consumes: `pricing.price_lookup`, `fares.get_fare`, `routes.route_between`.
- Produces:

```python
def estimate(request: TripRequest, hotel: Hotel, days: list[DayPlan], dataset=None) -> Budget: ...
def alternatives_for(request: TripRequest, hotel: Hotel, days: list[DayPlan], total: float,
                     dataset=None) -> list[str]: ...
```

Formulas, exactly as ARCHITECTURE.md §5.5:

| Line | Formula |
|---|---|
| `accommodation` | `hotel.nightly_aed × max(days - 1, 1) × ceil(travelers / 2)` |
| `food` | `(sum of chosen meals + BREAKFAST_ALLOWANCE_AED × days) × travelers` |
| `transport` | `(sum of leg fares + return airport transfer) × travelers` |
| `activities` | `sum of ticket prices × travelers` |

Each `BudgetLine.provenance` is `verified` only when every priced item in it is verified; `detail` is one plain sentence saying how the number was reached, because `app.py` prints it under the category card.

Alternatives are produced only when over budget, each stating its saving in AED: the cheapest lower-tier hotel, free swaps for the two most expensive tickets, a shorter trip, and metro instead of taxi where both ends are near a station.

- [ ] **Step 1: Write the failing tests**

```python
def test_accommodation_charges_nights_not_days_and_rounds_rooms_up(plan, dataset):
    budget = estimate(request(days=4, travelers=3), hotel_at(300), plan, dataset)
    assert line(budget, "accommodation").amount_aed == 300 * 3 * 2

def test_a_one_day_trip_is_still_charged_one_night(plan_one_day, dataset):
    """Review Focus 3."""
    assert line(estimate(request(days=1), hotel_at(300), plan_one_day, dataset), "accommodation").amount_aed == 300

def test_every_category_appears_even_when_it_is_zero(plan, dataset):
    assert {l.category for l in estimate(any_request(), hotel, plan, dataset).lines} == {
        "accommodation", "food", "transport", "activities"}

def test_a_line_mixing_an_estimate_with_verified_prices_is_not_verified(plan_with_estimated_ticket, dataset):
    assert line(estimate(any_request(), hotel, plan_with_estimated_ticket, dataset), "activities").provenance is Provenance.ESTIMATED

def test_no_alternatives_are_offered_when_the_plan_fits(plan, dataset):
    assert estimate(request(budget_aed=99_000), hotel, plan, dataset).alternatives == []

def test_no_alternatives_are_offered_when_no_budget_was_given(plan, dataset):
    """Review Focus 2."""
    budget = estimate(request(budget_aed=None), hotel, plan, dataset)
    assert budget.alternatives == [] and budget.within_budget is True

def test_an_over_budget_plan_offers_savings_with_amounts(plan, dataset):
    budget = estimate(request(budget_aed=500), hotel_at(900), plan, dataset)
    assert budget.alternatives and all("AED" in text for text in budget.alternatives)
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_budget.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Write `planner/prompts/budget.md`, then implement `estimate` and `alternatives_for`**

The LLM step may only rephrase the alternative sentences; the amounts stay as computed. The airport transfer is two `route_between` calls between `dataset.airport` and the hotel.

- [ ] **Step 4: Run the tests and watch them pass**

Run: `pytest tests/unit/test_budget.py -v` · Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add planner/agents/budget.py planner/prompts/budget.md tests/unit/test_budget.py
git commit -m "feat: budget agent with category formulas and priced alternatives"
```

---

## Task 12: Review rules

**Files:**
- Create: `planner/validation/rules.py`, `planner/agents/review.py`, `planner/prompts/review.md`
- Test: `tests/unit/test_rules.py`

**Interfaces:**
- Consumes: `planner.schemas`, `llm.structured`.
- Produces:

```python
def check_all(request: TripRequest, hotel: Hotel, days: list[DayPlan], budget: Budget) -> list[Violation]: ...
def review(request, hotel, days, budget, revision: int) -> ReviewResult: ...
```

The six checks and their exact `code` values, which `planner/ui.py:plan_checks` keys on: `OVER_BUDGET`, `SCHEDULE_OVERRUN`, `DUPLICATE_ACTIVITY`, `PREFERENCE_MISMATCH`, `CROWDED_PLACE`, `MISSING_INFO`. Each `Violation.message` is written in plain words, because it reaches the traveller. `review` sets `passed = not violations`; the LLM critique is attached for display only and can never flip `passed`.

- [ ] **Step 1: Write the failing tests — one per rule, plus the skip cases**

```python
def test_a_plan_within_every_rule_passes_cleanly(good_plan):
    assert check_all(*good_plan) == []

def test_over_budget_is_reported_with_the_amount(good_plan):
    assert "OVER_BUDGET" in codes(check_all(*over_budget(good_plan)))

def test_no_budget_means_the_budget_check_is_skipped():
    """Review Focus 2."""
    assert "OVER_BUDGET" not in codes(check_all(*plan_with(budget_aed=None, total=50_000)))

def test_a_stop_running_past_the_cutoff_is_a_schedule_overrun(good_plan):
    assert "SCHEDULE_OVERRUN" in codes(check_all(*ending_at(good_plan, time(22, 30))))

def test_overlapping_stops_are_a_schedule_overrun(good_plan):
    assert "SCHEDULE_OVERRUN" in codes(check_all(*overlapping(good_plan)))

def test_the_same_attraction_twice_is_a_duplicate(good_plan):
    assert "DUPLICATE_ACTIVITY" in codes(check_all(*repeating(good_plan)))

def test_a_day_with_nothing_the_traveller_likes_is_a_preference_mismatch(good_plan):
    assert "PREFERENCE_MISMATCH" in codes(check_all(*day_without(good_plan, Interest.CULTURE)))

def test_no_interests_means_the_preference_check_is_skipped():
    """Review Focus 4."""
    assert "PREFERENCE_MISMATCH" not in codes(check_all(*plan_with(interests=[])))

def test_a_busy_place_is_flagged_only_when_the_traveller_wants_quiet(good_plan):
    assert "CROWDED_PLACE" in codes(check_all(*quiet_seeker_with_crowded_stop(good_plan)))
    assert "CROWDED_PLACE" not in codes(check_all(*crowd_tolerant_with_crowded_stop(good_plan)))

def test_a_missing_meal_or_an_empty_day_is_missing_info(good_plan):
    assert "MISSING_INFO" in codes(check_all(*without_dinner(good_plan)))
    assert "MISSING_INFO" in codes(check_all(*with_an_empty_day(good_plan)))

def test_violation_messages_are_written_for_a_traveller(good_plan):
    for violation in check_all(*over_budget(good_plan)):
        assert violation.message[0].isupper() and "agent" not in violation.message.lower()

def test_the_llm_critique_cannot_pass_a_failing_plan(fake_model, good_plan):
    fake_model.reply = "Looks perfect to me."
    assert review(*over_budget(good_plan), revision=0).passed is False
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_rules.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Implement one function per check, then `check_all`, then `review`**

Each check returns `list[Violation]` and sets `item_id` where one stop is at fault, so Task 13 can turn it into an exclusion.

- [ ] **Step 4: Run them and watch them pass**

Run: `pytest tests/unit/test_rules.py -v` · Expected: 13 passed

- [ ] **Step 5: Commit**

```bash
git add planner/validation/rules.py planner/agents/review.py planner/prompts/review.md tests/unit/test_rules.py
git commit -m "feat: deterministic review rules with an advisory critique"
```

---

## Task 13: Revision policy and plan assembly

**Files:**
- Create: `planner/validation/revision.py`
- Modify: `planner/agents/orchestrator.py` (add `revise` and `finalize` behaviour)
- Test: `tests/unit/test_revision.py`

**Interfaces:**
- Consumes: `ReviewResult`, `RevisionDirectives`, `Budget`, `Hotel`, dataset hotels.
- Produces:

```python
def next_directives(review: ReviewResult, current: RevisionDirectives, hotel: Hotel,
                    dataset=None) -> RevisionDirectives: ...
def snapshot_of(review: ReviewResult, hotel: Hotel, budget: Budget,
                directives: RevisionDirectives) -> Snapshot: ...
# orchestrator
def finalize(request, hotel, days, budget, review, snapshots, events) -> Itinerary: ...
def write_narrative(itinerary: Itinerary) -> str | None: ...   # None when no LLM is configured
```

The escalation order for `OVER_BUDGET`, applying **the next unused lever only**: (1) cap the hotel at the next cheaper nightly rate in the dataset, (2) prefer free attractions, (3) cap meals at AED 60, (4) one fewer stop per day. `CROWDED_PLACE` and `DUPLICATE_ACTIVITY` add the offending `item_id` to `exclude_ids`. `SCHEDULE_OVERRUN` reduces `max_attractions_per_day` by one. `PREFERENCE_MISMATCH` and `MISSING_INFO` are recorded as unresolved and reported.

Directives are immutable and cumulative: each new `RevisionDirectives` carries everything applied before, so a fix is never undone.

**`applied` strings are fixed by `planner/ui.py:shaping_story`, which rewrites them for the traveller. Use these exact forms:**

| Lever | String in `applied` | What the UI shows |
|---|---|---|
| Hotel cap | `Cap hotel at AED {rate:.0f}/night` | "Found a stay under AED …/night" |
| Free attractions | `Prefer free attractions` | "Leaned on free sights" |
| Meal cap | `Cap meals at AED 60` | "Kept meals under AED 60" |
| Fewer stops | `Reduce to {n} stops a day` | "Eased the pace to {n} stops a day" |
| Unresolved | `Unresolved: {code}` | filtered out of the story |

- [ ] **Step 1: Write the failing tests**

```python
def test_the_first_over_budget_pass_caps_the_hotel(dataset):
    directives = next_directives(review_with("OVER_BUDGET"), RevisionDirectives(), hotel_at(350), dataset)
    assert directives.max_hotel_nightly_aed < 350 and any(a.startswith("Cap hotel at") for a in directives.applied)

def test_each_pass_escalates_to_the_next_unused_lever(dataset):
    first = next_directives(review_with("OVER_BUDGET"), RevisionDirectives(), hotel_at(350), dataset)
    second = next_directives(review_with("OVER_BUDGET"), first, hotel_at(210), dataset)
    assert second.prefer_free is True and "Cap hotel at AED 210/night" not in second.applied[-1:]

def test_earlier_levers_are_carried_forward_not_undone(dataset):
    first = next_directives(review_with("OVER_BUDGET"), RevisionDirectives(), hotel_at(350), dataset)
    second = next_directives(review_with("OVER_BUDGET"), first, hotel_at(210), dataset)
    assert set(first.applied) <= set(second.applied) and second.max_hotel_nightly_aed is not None

def test_a_crowded_or_duplicate_stop_is_excluded_next_time(dataset):
    directives = next_directives(review_with("CROWDED_PLACE", item_id="a5"), RevisionDirectives(), hotel, dataset)
    assert "a5" in directives.exclude_ids

def test_a_schedule_overrun_eases_the_pace(dataset):
    assert next_directives(review_with("SCHEDULE_OVERRUN"), RevisionDirectives(), hotel, dataset).max_attractions_per_day == 2

def test_an_unfixable_violation_is_recorded_as_unresolved(dataset):
    assert any(a.startswith("Unresolved") for a in
               next_directives(review_with("MISSING_INFO"), RevisionDirectives(), hotel, dataset).applied)

def test_the_applied_strings_are_the_ones_the_frontend_rewrites(dataset):
    from planner.ui import shaping_story
    story = shaping_story(itinerary_with_two_snapshots())
    assert "Found a stay under" in story[1][1]

def test_a_snapshot_names_the_hotel_and_the_total(budget, hotel):
    snapshot = snapshot_of(review_with("OVER_BUDGET"), hotel, budget, RevisionDirectives())
    assert snapshot.hotel == hotel.name and snapshot.total_aed == budget.total_aed
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/unit/test_revision.py -v` · Expected: FAIL, module not found

- [ ] **Step 3: Implement `next_directives`, `snapshot_of`, `finalize` and `write_narrative`**

`finalize` assembles the `Itinerary` from the state it is given and attaches the snapshots and the event log. `write_narrative` returns `None` when `llm.is_configured()` is `False`, so `app.py` simply omits the summary card.

- [ ] **Step 4: Run them and watch them pass**

Run: `pytest tests/unit/test_revision.py -v` · Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add planner/validation/revision.py planner/agents/orchestrator.py tests/unit/test_revision.py
git commit -m "feat: revision escalation policy and itinerary assembly"
```

---

## Task 14: The LangGraph graph and the service facade

**Files:**
- Create: `planner/graph.py`, `planner/service.py`
- Test: `tests/graph/test_topology.py`, `tests/graph/test_run.py`

**Interfaces:**
- Consumes: every agent, `EventLog`, `settings.max_revisions`.
- Produces:

```python
class PlanState(TypedDict):
    request_text: str; request: TripRequest; directives: RevisionDirectives
    research: ResearchResult; hotel: Hotel; days: list[DayPlan]; budget: Budget
    review: ReviewResult; revision: int; weather: list[DayWeather]
    snapshots: Annotated[list[Snapshot], operator.add]
    events: Annotated[list[AgentEvent], operator.add]
    narrative: str | None

NODES: dict[str, Callable[[PlanState], dict]]       # parse, research, accommodation, schedule,
                                                     # budget, review, revise, finalize
def route_after_review(state: PlanState) -> Literal["revise", "finalize"]: ...
def build_graph(): ...                               # compiled StateGraph
def run_plan(text: str, listener: Callable[[AgentEvent], None] | None = None) -> Itinerary: ...
```

Edges exactly as ARCHITECTURE.md §8.1: `START → parse`; `parse → research` and `parse → accommodation` (parallel fan-out); `[research, accommodation] → schedule` (join); `schedule → budget → review`; a conditional edge from `review` to `revise` or `finalize`; `revise → research` and `revise → accommodation` (the feedback cycle); `finalize → END`. `recursion_limit` is set above the worst case of `4 × 6 + 2`.

Every node emits a `start` event and an `output` event through the `EventLog`; `revise` also emits a `revision` event. Node functions return only the keys they change.

- [ ] **Step 1: Write the failing topology tests**

```python
def test_parse_fans_out_to_research_and_accommodation():
    edges = edge_pairs(build_graph().get_graph())
    assert ("parse", "research") in edges and ("parse", "accommodation") in edges

def test_schedule_waits_for_both_branches():
    edges = edge_pairs(build_graph().get_graph())
    assert ("research", "schedule") in edges and ("accommodation", "schedule") in edges

def test_review_routes_conditionally_to_revise_or_finalize():
    assert {"revise", "finalize"} <= {target for source, target in edge_pairs(build_graph().get_graph()) if source == "review"}

def test_revise_closes_the_loop_back_to_the_parallel_pair():
    edges = edge_pairs(build_graph().get_graph())
    assert ("revise", "research") in edges and ("revise", "accommodation") in edges

def test_the_router_finalizes_on_a_pass_and_at_the_cap():
    assert route_after_review({"review": passing_review(), "revision": 0}) == "finalize"
    assert route_after_review({"review": failing_review(), "revision": 3}) == "finalize"
    assert route_after_review({"review": failing_review(), "revision": 1}) == "revise"

def test_only_the_graph_module_imports_langgraph():
    """Global constraint: the domain core stays framework-independent."""
    offenders = [path for path in Path("planner").rglob("*.py")
                 if path.name != "graph.py" and "langgraph" in path.read_text()]
    assert offenders == []
```

- [ ] **Step 2: Write the failing run test**

```python
def test_a_full_run_produces_an_itinerary_and_an_event_from_every_agent(fixture_dataset):
    seen = []
    itinerary = run_plan("Plan a 3-day trip to Dubai with AED 4,000. I like culture and food.", seen.append)
    assert len(itinerary.days) == 3 and itinerary.budget.total_aed > 0
    assert {event.agent for event in itinerary.events} == {"Orchestrator", "Destination Research",
                                                           "Logistics", "Budget", "Review"}
    assert seen == itinerary.events

def test_an_out_of_scope_request_raises_rather_than_returning_a_plan():
    with pytest.raises(UnsupportedRequestError):
        run_plan("Plan a week in Paris")
```

- [ ] **Step 3: Run both files and watch them fail**

Run: `pytest tests/graph -v` · Expected: FAIL, modules not found

- [ ] **Step 4: Implement `planner/graph.py`**

Each node is a thin wrapper: read state, emit `start`, call the agent, emit `output`, return the changed keys. `parse` also fetches the weather once and seeds `directives` and `revision = 0`.

- [ ] **Step 5: Implement `planner/service.py`**

`run_plan` builds an `EventLog` with the listener, invokes the compiled graph with `{"request_text": text}` and the recursion limit, and returns the `Itinerary` that `finalize` left in the state. `UnsupportedRequestError` propagates unchanged; any other exception is logged and re-raised for `app.py` to render.

- [ ] **Step 6: Run the tests and watch them pass**

Run: `pytest tests/graph -v` · Expected: 8 passed

- [ ] **Step 7: Commit**

```bash
git add planner/graph.py planner/service.py tests/graph
git commit -m "feat: LangGraph workflow with parallel research, routing and revision loop"
```

---

## Task 15: Wire the kept frontend to the new backend

**Files:**
- Modify: `app.py` (remove `_run` and the `engine` query parameter; call `run_plan`)
- Test: `tests/ui/test_app.py`

**Interfaces:**
- Consumes: `planner.service.run_plan`, `planner.agents.UnsupportedRequestError`, `planner.llm.is_configured`.
- Produces: nothing new. This task proves the contract.

ARCHITECTURE.md §12 names the LLM check `llm_is_configured()`; the kept frontend calls `llm.is_configured()`. **The kept code wins** — `planner/llm.py` provides `is_configured()` and `planner/agents/__init__.py` exports `UnsupportedRequestError`, exactly as `app.py` already imports them.

The real dataset does not exist until Task 16, so these tests set `DATASET_DIR` to the Task 4 fixture and prove the wiring, not the data. The app is run by hand against the real dataset in Task 17.

- [ ] **Step 1: Write the failing test**

```python
@pytest.fixture(autouse=True)
def _fixture_dataset(monkeypatch):
    """Task 16 has not run yet; the wiring is what is under test here."""
    monkeypatch.setenv("DATASET_DIR", "tests/fixtures/dataset")

def test_the_app_loads_and_shows_the_composer():
    app = AppTest.from_file("app.py").run(timeout=60)
    assert not app.exception and any("Plan my trip" in button.label for button in app.button)

def test_a_quick_start_renders_a_full_plan():
    app = AppTest.from_file("app.py").run(timeout=120)
    app.button(key_for("Culture & food, 4 days")).click().run(timeout=180)
    assert not app.exception
    assert any("Where the money goes" in block.value for block in app.markdown)

def test_an_out_of_scope_request_shows_a_warning_not_a_traceback(monkeypatch):
    monkeypatch.setattr("planner.service.run_plan", raising_unsupported)
    app = AppTest.from_file("app.py").run(timeout=60)
    app.button[0].click().run(timeout=60)
    assert app.warning and not app.exception
```

- [ ] **Step 2: Run it and watch it fail**

Run: `pytest tests/ui/test_app.py -v` · Expected: FAIL — `app.py` still imports `planner.langgraph_mode`

- [ ] **Step 3: Make the one wiring change in `app.py`**

Delete `_run`, delete the `engine` query-parameter read in `plan_trip`, and call `run_plan(text, feed.append)` instead. Add `from planner.service import run_plan` to the imports. Change nothing else in the file.

- [ ] **Step 4: Run the test and watch it pass**

Run: `pytest tests/ui/test_app.py -v` · Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add app.py tests/ui
git commit -m "feat: wire the traveller-facing app to the planning service"
```

---

## Task 16: The dataset build step

**Files:**
- Create: `scripts/build_dataset.py`, `data/curation.yaml`, `data/dubai.json`, `data/travel_times.json`, `data/LICENSE`
- Test: `tests/build/test_build_dataset.py`, `tests/build/fixtures/*.json` (recorded responses)

**Interfaces:**
- Consumes: `planner.schemas`, `data.repository.validate_dataset`, `settings.overpass_urls`, `settings.osrm_url`, `settings.build_user_agent`.
- Produces: `python scripts/build_dataset.py [--only STAGE] [--no-cache]`, writing `data/dubai.json` and `data/travel_times.json`. Stage functions, each pure over its fetched input so it can be tested against a recorded response:

```python
def fetch_osm(curation: Curation) -> list[OsmRecord]: ...
def fill_coordinates(records, curation) -> list[OsmRecord]: ...          # Nominatim, 1 req/s
def enrich_from_wikidata(records) -> list[OsmRecord]: ...                 # description, link, page views
def merge(records, curation) -> Dataset: ...                              # curation always wins
def build_travel_times(dataset) -> TravelTimes: ...                       # OSRM table, ≤100 points per call
def monthly_weather() -> dict[int, MonthWeather]: ...                     # Open-Meteo archive, last full year
```

This task is independent of Tasks 5–15 and can be done in parallel with them: `DATASET_DIR` keeps every earlier task running against the Task 4 fixture, so the day of curation never blocks the agents. Task 17 is the first task that needs the real dataset.

`data/curation.yaml` is the hand-entered half of the dataset, and it is the task's real work: the chosen 40–60 attractions across 10+ neighbourhoods (at least a third free) with ticket price, opening hours and visit duration; 25–40 restaurants covering every attraction area, AED 20–350; 12–18 hotels across three tiers with nightly ranges; the 64 metro stations' fare zones; and the RTA fare table. **Every price and fare carries `source_url` and `checked_on`.** Per Research.md §6, OSM supplies names, coordinates, areas and tags, and only about 18% of opening hours and 2% of prices — the rest is entered by hand.

Courtesy rules, from Research.md §2: a descriptive `User-Agent` on every call; one request per second to Nominatim and OSRM; Overpass tried across `settings.overpass_urls` in turn with back-off; every response cached on disk so a re-run only fetches what changed.

- [ ] **Step 1: Write the failing stage tests against recorded responses**

```python
def test_osm_records_become_places_with_coordinates_and_tags(recorded_overpass):
    places = fetch_osm(curation_fixture)
    assert all(place.lat and place.lon for place in places)
    assert Interest.CULTURE in next(p for p in places if p.id == "museum_dubai").tags

def test_curation_overrides_osm_for_price_and_hours(recorded_overpass):
    merged = merge(fetch_osm(curation_fixture), curation_fixture)
    assert merged.attractions[0].cost_aed == curation_fixture.attractions[0].cost_aed
    assert merged.attractions[0].provenance is Provenance.VERIFIED

def test_popularity_is_scaled_across_the_dataset_from_page_views(recorded_pageviews):
    enriched = enrich_from_wikidata(records)
    assert max(r.popularity for r in enriched) == 1.0 and min(r.popularity for r in enriched) >= 0.0

def test_the_travel_time_table_covers_every_pair(recorded_osrm, dataset):
    table = build_travel_times(dataset)
    assert all(table.lookup(a.id, b.id) for a in dataset.attractions for b in dataset.hotels)

def test_the_build_refuses_to_write_a_dataset_that_fails_validation(tmp_path):
    with pytest.raises(BuildError):
        write_dataset(incomplete_dataset, tmp_path)

def test_requests_are_paced_and_identify_themselves(recorded_nominatim, clock):
    fill_coordinates(records_needing_coordinates, curation_fixture)
    assert clock.min_gap_s >= 1.0 and "dubai-travel-planner" in recorded_nominatim.headers["User-Agent"]
```

- [ ] **Step 2: Run them and watch them fail**

Run: `pytest tests/build -v` · Expected: FAIL, module not found

- [ ] **Step 3: Write `data/curation.yaml`**

Enter the hand-checked facts listed above, each with its source URL and the date checked. This is a day of careful data entry, and the honesty of the "Confirmed prices" chip depends on it.

- [ ] **Step 4: Implement `scripts/build_dataset.py` stage by stage**

- [ ] **Step 5: Run the stage tests and watch them pass**

Run: `pytest tests/build -v` · Expected: 6 passed

- [ ] **Step 6: Run the real build and commit its output**

Run: `python scripts/build_dataset.py` · Expected: `data/dubai.json` and `data/travel_times.json` written, validation reporting no problems. Write `data/LICENSE` with the ODbL notice for the OpenStreetMap-derived data.

- [ ] **Step 7: Commit**

```bash
git add scripts data/curation.yaml data/dubai.json data/travel_times.json data/LICENSE tests/build
git commit -m "feat: dataset build step and curated Dubai dataset"
```

---

## Task 17: Scenario tests on the real dataset

**Files:**
- Create: `tests/graph/test_scenarios.py`, `tests/data/test_dataset.py`
- Test: both of the above

**Interfaces:**
- Consumes: `run_plan`, `data/dubai.json`.
- Produces: nothing. This task proves the five success criteria of the problem statement.

The three demonstration scenarios of ARCHITECTURE.md §9 are also the frontend's three quick starts, so these tests and the demo exercise the same paths.

- [ ] **Step 1: Write the failing dataset test**

```python
def test_the_committed_dataset_passes_every_coverage_rule():
    assert validate_dataset(load_dataset()) == []

def test_every_price_and_fare_cites_a_source_and_a_date():
    dataset = load_dataset()
    assert dataset.fares.source_url and dataset.fares.checked_on
    assert all(place.source_url for place in dataset.attractions if place.provenance is Provenance.VERIFIED)
```

- [ ] **Step 2: Write the failing scenario tests**

```python
def test_the_spec_example_is_approved_on_the_first_pass():
    itinerary = run_plan(SPEC_EXAMPLE)
    assert itinerary.review.passed and len(itinerary.snapshots) == 1
    assert itinerary.budget.total_aed <= 5000 and len(itinerary.days) == 4

def test_a_tight_budget_is_detected_and_revised_into_an_approved_plan():
    """Success criterion 4: detect and revise at least one constraint violation."""
    itinerary = run_plan("Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.")
    assert len(itinerary.snapshots) >= 2 and itinerary.review.passed
    assert itinerary.snapshots[-1].total_aed < itinerary.snapshots[0].total_aed
    assert any(applied.startswith("Cap hotel at") for applied in itinerary.snapshots[-1].applied)

def test_an_impossible_budget_stops_at_the_cap_with_an_honest_best_effort_plan():
    itinerary = run_plan("5 days in Dubai on AED 300 total.")
    assert itinerary.review.passed is False and itinerary.snapshots[-1].revision == 3
    assert itinerary.budget.alternatives

def test_a_family_week_plans_seven_days_for_four_travellers():
    itinerary = run_plan("A 7-day Dubai trip for 4 people with AED 12,000, kids love beaches, nature and adventure.")
    assert len(itinerary.days) == 7 and itinerary.request.travelers == 4

def test_the_event_trace_shows_every_agent_and_the_revision():
    events = run_plan("Plan a 3-day trip to Dubai with a budget of AED 1,200.").events
    assert {event.agent for event in events} == {"Orchestrator", "Destination Research", "Logistics", "Budget", "Review"}
    assert any(event.kind == "revision" for event in events)

def test_the_whole_itinerary_renders_to_markdown_without_a_missing_field():
    from planner.ui import itinerary_markdown, trip_map, plan_checks, shaping_story, travel_tips
    itinerary = run_plan(SPEC_EXAMPLE)
    for render in (itinerary_markdown, trip_map, plan_checks, shaping_story, travel_tips):
        assert render(itinerary) is not None
```

- [ ] **Step 3: Run them and watch them fail**

Run: `pytest tests/graph/test_scenarios.py tests/data -v` · Expected: FAIL — the dataset or the thresholds do not yet satisfy the scenarios

- [ ] **Step 4: Tune the dataset and the scoring weights until the three scenarios behave as designed**

Change `data/curation.yaml` and the Research agent's weights only. Do **not** weaken a review rule or a budget formula to make a scenario pass; if a scenario cannot pass, the dataset is too thin and needs more cheap places.

- [ ] **Step 5: Run the app by hand against the real dataset**

Run: `streamlit run app.py` with `DATASET_DIR` unset, click each of the three quick starts, and confirm the map, the day tabs, the donut, the checks, the revision story and the download all render. This is the first time the app meets the curated dataset.

- [ ] **Step 6: Run the whole suite and watch it pass**

Run: `pytest -v` · Expected: every test passes, no network access, no LLM key needed

- [ ] **Step 7: Commit**

```bash
git add tests/graph/test_scenarios.py tests/data data/curation.yaml data/dubai.json planner/agents/research.py
git commit -m "test: end-to-end scenarios proving the success criteria"
```

---

## Task 18: Attribution, documentation and deployment

**Files:**
- Modify: `app.py` (footer), `planner/ui.py` (`footer_html`)
- Create: `README.md`, `.streamlit/secrets.toml.example`
- Test: `tests/ui/test_attribution.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `planner.ui.footer_html() -> str`.

The footer is required by the licences the dataset is built from (ARCHITECTURE.md §10.4, Research.md): "© OpenStreetMap contributors" linked to `openstreetmap.org/copyright`, "Weather data by Open-Meteo.com", and the Wikipedia source link on any description taken from Wikipedia.

- [ ] **Step 1: Write the failing test**

```python
def test_the_footer_carries_every_required_attribution():
    html = footer_html()
    assert "OpenStreetMap contributors" in html and "openstreetmap.org/copyright" in html
    assert "Open-Meteo" in html

def test_the_rendered_page_shows_the_attribution():
    app = AppTest.from_file("app.py").run(timeout=60)
    assert any("OpenStreetMap" in block.value for block in app.markdown)
```

- [ ] **Step 2: Run it and watch it fail**

Run: `pytest tests/ui/test_attribution.py -v` · Expected: FAIL, `footer_html` not defined

- [ ] **Step 3: Add `footer_html` to `planner/ui.py` and render it at the end of `app.py:main`**

Styled with the existing `.feed` caption treatment; no new theme tokens.

- [ ] **Step 4: Run it and watch it pass**

Run: `pytest tests/ui/test_attribution.py -v` · Expected: 2 passed

- [ ] **Step 5: Write `README.md` and `.streamlit/secrets.toml.example`**

`README.md`: what the project is, the five agents and the graph in one diagram, how to run it locally (`python -m venv .venv`, `pip install -r requirements.txt`, `streamlit run app.py`), how to run the tests, how to rebuild the dataset, which environment variables exist, and the data attributions. State plainly that the app runs without any API key, on its curated dataset and rule-based agents, and that a configured LLM adds request understanding and the written summary.

- [ ] **Step 6: Verify a clean checkout runs**

Run: in a fresh virtual environment, `pip install -r requirements.txt && pytest && streamlit run app.py` · Expected: the suite passes and the app plans a trip with no keys set.

- [ ] **Step 7: Commit**

```bash
git add app.py planner/ui.py README.md .streamlit/secrets.toml.example tests/ui/test_attribution.py
git commit -m "feat: data attribution footer and project documentation"
```

---

## Appendix: traceability

| Problem-statement success criterion | Tasks | Proved by |
|---|---|---|
| Natural-language request → structured Dubai itinerary | 2, 8, 14 | `tests/unit/test_parse_request.py`, `tests/graph/test_scenarios.py` |
| Meaningful collaboration among specialised agents | 9, 10, 11, 12, 14 | `tests/graph/test_topology.py`, the event-trace assertions in Task 17 |
| Realistic schedules and estimated budgets | 5, 6, 10, 11, 16 | `tests/unit/test_schedule.py`, `tests/unit/test_budget.py`, `tests/data/test_dataset.py` |
| Detect and revise at least one constraint violation | 12, 13, 14 | the tight-budget scenario in Task 17 |
| Visualise agent execution, shared state and plan changes | 3, 13, 14, 15 | `tests/ui/test_app.py`, the snapshot assertions in Task 17 |
