"""Reproduce the scenario table in docs/EVALUATION.md.

    python scripts/evaluate.py            # LangGraph engine, prints a Markdown table
    python scripts/evaluate.py --engine crew
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from planner.compare import run_engine  # noqa: E402

SCENARIOS = {
    "Spec example": ("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural "
                     "attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places."),
    "Tight budget": "Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.",
    "Impossible budget": "Plan a 5-day trip to Dubai with a budget of AED 300. I like culture.",
    "Family week": "A 7-day Dubai trip for 4 people with AED 12,000, kids love beaches, nature and adventure.",
    "No budget given": "Dubai trip, I like beaches",
    "Unsupported": "Plan a 10-day trip to Dubai",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=("graph", "crew"), default="graph")
    engine = parser.parse_args().engine
    print("| Scenario | Passes | Totals per pass (AED) | Budget | Passed | Final issues | Alternatives | Time |")
    print("|---|---|---|---|---|---|---|---|")
    for name, text in SCENARIOS.items():
        metrics = run_engine(engine, text)
        if metrics.error:
            print(f"| {name} | — | — | — | — | {metrics.error} | — | — |")
            continue
        itinerary = metrics.itinerary
        totals = " → ".join(f"{snapshot.total_aed:,.0f}" for snapshot in itinerary.snapshots)
        budget = f"{itinerary.request.budget_aed:,.0f}" if itinerary.request.budget_aed else "none"
        issues = ", ".join(sorted({violation.code for violation in itinerary.review.violations})) or "none"
        print(f"| {name} | {metrics.passes} | {totals} | {budget} | {itinerary.review.passed} | {issues} | "
              f"{len(itinerary.budget.alternatives)} | {metrics.seconds * 1000:.0f} ms |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
