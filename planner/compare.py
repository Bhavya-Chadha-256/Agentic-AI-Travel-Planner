"""Run the same request through both orchestration engines and collect comparable metrics."""

from __future__ import annotations

import time
from dataclasses import dataclass

from planner.schemas import Itinerary

ENGINES = ("graph", "crew")


@dataclass
class RunMetrics:
    engine: str
    seconds: float
    passes: int
    total_aed: float
    passed: bool
    agent_steps: int
    error: str | None = None
    itinerary: Itinerary | None = None

    def as_row(self) -> dict[str, object]:
        return {"engine": self.engine, "seconds": round(self.seconds, 2), "passes": self.passes,
                "total_aed": round(self.total_aed), "passed": self.passed, "agent_steps": self.agent_steps, "error": self.error}


def run_engine(engine: str, text: str) -> RunMetrics:
    """Plan with one engine; failures are captured in `error` rather than raised."""
    started = time.perf_counter()
    try:
        if engine == "crew":
            from planner.crewai_mode import run_crewai

            itinerary = run_crewai(text)
        else:
            from planner.langgraph_mode import run_langgraph

            itinerary = run_langgraph(text)
    except Exception as exc:
        return RunMetrics(engine, time.perf_counter() - started, 0, 0.0, False, 0, error=f"{exc.__class__.__name__}: {exc}")
    return RunMetrics(engine, time.perf_counter() - started, len(itinerary.snapshots), itinerary.budget.total_aed,
                      itinerary.review.passed, len(itinerary.events), itinerary=itinerary)


def compare(text: str, engines: tuple[str, ...] = ENGINES) -> list[RunMetrics]:
    return [run_engine(engine, text) for engine in engines]
