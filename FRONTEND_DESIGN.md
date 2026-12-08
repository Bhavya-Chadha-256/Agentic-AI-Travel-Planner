# Frontend design — Dubai AI Travel Planner

The design to carry into the rebuild. The files that implement it are kept as they were: `app.py` (page layout and flow), `planner/ui.py` (theme CSS, map, timeline, charts, copy helpers) and `.streamlit/config.toml` (Streamlit theme). They import the old backend, which has been removed, so they will not run until the new backend provides the same pieces (see "What the frontend needs from the backend").

## Principles

- **A product, not a demo.** The page speaks to a traveller. No framework names, agent names or technical terms anywhere on the page.
- **Every capability is visible.** Each thing the system does shows up as something the traveller can see or use: the route, the timings, the fares, the budget, the checks, the revisions, the weather, the tips.
- **Plain, warm copy.** Sentence case, active verbs, no jargon ("Where the money goes", "We checked", "Good to know", "How we shaped your plan").

## Theme

| Token | Value | Use |
|---|---|---|
| Gulf teal | `#0E4F5C` | Hero background, primary button, chips, Day 1 colour |
| Desert gold | `#C9A24D` | Hero kicker, meal tags, tips accent, hotel marker on the map |
| Ink | `#14222E` | Body text and numbers |
| Mist | `#F3F6F6` | Page background |
| Card white | `#FFFFFF` with `#E3EAEB` border | Cards and stat tiles |
| Day palette | teal `#0E4F5C`, gold `#C9A24D`, clay `#B5543B`, palm `#3E7C59`, plum `#6B4E9B`, sky `#2F6DB5`, rose `#A33E6C` | One colour per day on the map, legend and timeline dots |
| Good / warn | palm `#3E7C59` / clay `#B5543B` | Left border on check cards and "ways to save" cards |

- **Type:** Fraunces (serif, 500) for headings, stat values and amounts; Manrope for everything else. Loaded from Google Fonts.
- **Signature element:** the hero card in Gulf teal with a faint gold Islamic-lattice SVG pattern, 22 px radius, soft teal shadow.
- **Shapes:** 16 px radius cards, 999 px pills for chips, 12 px radius primary button. Streamlit's header toolbar and decoration are hidden. Content max width 1,120 px.

## Page structure, top to bottom

1. **Hero** — kicker "Dubai, planned around you", headline "Your Dubai, day by day.", one-line promise.
2. **Trip composer** (bordered container)
   - Left: days slider (1–7), budget slider (AED 0–20,000, step 250; 0 means "show me what it costs").
   - Right: travellers slider (1–8), optional first-day date picker (for weather), hotel style segmented control (Affordable / Comfortable / Luxury), "Prefer quieter places" toggle.
   - Full width: interest pills with emoji (Culture & heritage, Local food, Beaches, Shopping, Adventure, Nature, Nightlife, Family fun), free-text box "Or say it in your own words" (overrides the controls), full-width teal **Plan my trip** button.
3. **Quick starts** — three buttons: "Culture & food, 4 days", "Shoestring weekend" (shows a revision), "Family beach week".
4. **Planning status** — collapsible status box "Planning your trip…" that lists each step in friendly words ("Understanding your trip", "Finding places you'll love", "Mapping your days", "Pricing it up", "Checking everything"), then collapses to "Your trip is ready".
5. **Summary tiles** (4 across): Trip length · Estimated cost (with a budget progress bar, teal or clay when over, "AED X to spare / over") · Your stay (area, hotel, nightly rate) · Places (stop count). Optional written summary in a gold-bordered card. Assumptions as a caption.
6. **Your route** — pydeck map: dots coloured by day, day routes drawn as lines in order, hotel in gold, hover shows stop and time, auto-zoom to fit the stops. Legend underneath.
7. **Day by day** — one tab per day ("Day 1 · Al Fahidi / Bur Dubai"). Each tab is a vertical timeline: coloured dot, time range, a small tag (Culture / Lunch / Dinner …), place name, area, a chip for how to get there ("🚇 metro · 27 min · AED 5") and a price chip ("Free entry" in green, "AED 70 per person" in gold). Weather and free-time notes under the day.
8. **Where the money goes** — donut chart (Stay, Food, Getting around, Tickets) beside four cards, each with amount, how it was worked out, and a "Confirmed prices" or "Estimate" chip. "Ways to save" cards appear only when over budget.
9. **We checked** — two-column check cards with ✓ or !: Within your budget, Timings work, A meal every lunch and dinner, Nothing repeated, Matches your interests, Quieter places only.
10. **How we shaped your plan** — only when the plan was revised: a list of steps with the amount in Fraunces on the left ("AED 1,644 — First draft… over your AED 1,200", "AED 903 — Found a stay under AED 210/night → Deira hotel").
11. **Good to know** — gold-bordered tip cards picked from the plan (Nol card, mosque dress code, beach timing, souk bargaining, desert safari pickup, abra coins, taxis).
12. Collapsible "See how your plan came together" with the full step log.
13. Full-width **Download this itinerary** (Markdown file).

## Behaviour

- Results are kept in session state so the page survives reruns.
- Planning may run steps in parallel on worker threads; the step log is collected during the run and drawn afterwards from the main thread (drawing from worker threads breaks Streamlit's render order).
- An out-of-scope request (other city, more than 7 days) shows a warning in plain words; any other failure shows a short error, never a stack trace.
- An engine can be picked with a URL parameter (`?engine=…`) so the page itself stays free of technical choices.

## What the frontend needs from the backend

`app.py` and `planner/ui.py` expect:

- `run(text, listener) -> Itinerary`, where `listener(event)` receives step events with `agent`, `kind` (`start` / `output` / `revision` / `error`) and `summary`.
- An `Itinerary` with: `request` (days, travelers, budget_aed, interests, avoid_crowds, assumptions), `hotel` (name, area, tier, nightly_aed, lat, lon), `days` (each with day, area_focus, notes, items; each item with kind, start, end, place {name, area, lat, lon, tags, cost_aed}, leg_in {mode, duration_min, cost_aed}), `budget` (lines {category, amount_aed, provenance, detail}, budget_aed, total_aed, alternatives), `review` (passed, violations {code, message}), `snapshots` (revision, hotel, total_aed, violations, applied), `events`, optional `narrative`.
- An exception for out-of-scope requests, shown as a warning.
- An `llm.is_configured()` check (used only to decide whether a written summary is expected).

## Dependencies the frontend uses

`streamlit>=1.50` (pills, segmented control, `width="stretch"`), `pydeck`, `altair`, `pandas` (all ship with Streamlit).
