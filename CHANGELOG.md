# Changelog

## 1.1.0 — in progress (`develop`)

- Weather for the trip dates: Open-Meteo forecast within 16 days, seasonal averages beyond; per-day notes in the plan
- Trip start date in the composer and in free text ("from 20 December", "starting 2026-12-20")
- Google Routes travel times and OpenStreetMap restaurant discovery behind `USE_LIVE_APIS`, each with a fallback
- `planner/config.py` settings, `.env.example`
- Command-line planner (`cli.py`), engine comparison (`planner/compare.py`), evaluation script (`scripts/evaluate.py`)
- GitHub Actions CI: tests plus a headless run of the app
- Docs: data sources, user guide, deployment, framework comparison

## 1.0.0 — 2026-11-27

- Traveller-facing dashboard: composer, route map by day, day-by-day timeline with travel legs and fares, budget breakdown with provenance, plan checks, revision story, tips, download
- Five agents (orchestrator, research, logistics, budget, review) as shared functions
- LangGraph engine: parallel research, conditional routing, revision loop (cap 3)
- CrewAI engine: role agents, tools, async tasks, delegating reviewer, feedback re-briefing
- Curated Dubai dataset with RTA fares and price provenance
- 18 tests; architecture, plan, edge-case and evaluation docs
