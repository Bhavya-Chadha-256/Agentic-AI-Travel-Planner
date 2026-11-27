"""Command-line planner.

    python cli.py "Plan a 4-day trip to Dubai with AED 5,000, I love culture and beaches"
    python cli.py "..." --engine crew            # needs an LLM key
    python cli.py "..." --engine both --format json
    python cli.py "..." --format markdown > itinerary.md
"""

from __future__ import annotations

import argparse
import json
import sys

from planner.compare import ENGINES, RunMetrics, compare
from planner.schemas import Itinerary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Plan a Dubai trip from a plain-English request.")
    parser.add_argument("request", help="the trip request, in your own words")
    parser.add_argument("--engine", choices=("graph", "crew", "both"), default="graph")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    return parser.parse_args(argv)


def text_summary(itinerary: Itinerary) -> str:
    budget = itinerary.budget
    lines = [f"{itinerary.request.days}-day Dubai trip · stay in {itinerary.hotel.area} ({itinerary.hotel.name})",
             f"Total AED {budget.total_aed:,.0f}" + (f" of AED {budget.budget_aed:,.0f}" if budget.budget_aed else "")
             + f" · review {'passed' if itinerary.review.passed else 'has open issues'} after {len(itinerary.snapshots)} pass(es)", ""]
    for day in itinerary.days:
        lines.append(f"Day {day.day} — {day.area_focus}")
        lines += [f"  {item.start:%H:%M}  {item.place.name}" + (f"  ({item.leg_in.mode}, {item.leg_in.duration_min} min)" if item.leg_in else "")
                  for item in day.items]
        lines += [f"  · {note}" for note in day.notes]
    if budget.alternatives:
        lines += ["", "Ways to save:"] + [f"  - {alternative}" for alternative in budget.alternatives]
    return "\n".join(lines)


def render(results: list[RunMetrics], fmt: str) -> str:
    if fmt == "json":
        return json.dumps([{**metrics.as_row(), "itinerary": metrics.itinerary.model_dump(mode="json") if metrics.itinerary else None}
                           for metrics in results], indent=2)
    chunks = []
    for metrics in results:
        if metrics.error:
            chunks.append(f"[{metrics.engine}] failed: {metrics.error}")
        elif fmt == "markdown":
            from planner.ui import itinerary_markdown

            chunks.append(itinerary_markdown(metrics.itinerary))
        else:
            chunks.append(f"[{metrics.engine} · {metrics.seconds:.2f}s]\n{text_summary(metrics.itinerary)}")
    return "\n\n".join(chunks)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    engines = ENGINES if args.engine == "both" else (args.engine,)
    results = compare(args.request, engines)
    print(render(results, args.format))
    return 0 if all(metrics.error is None for metrics in results) else 1


if __name__ == "__main__":
    sys.exit(main())
