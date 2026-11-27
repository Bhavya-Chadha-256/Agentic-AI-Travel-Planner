"""Agent execution trace shared by both orchestration modes."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime

from planner.schemas import AgentEvent

ORCHESTRATOR = "Orchestrator"
RESEARCH = "Destination Research"
LOGISTICS = "Logistics"
BUDGET = "Budget"
REVIEW = "Review"

Listener = Callable[[AgentEvent], None]


class EventLog:
    """Records every agent step; an optional listener lets the UI stream them live."""

    def __init__(self, listener: Listener | None = None) -> None:
        self.events: list[AgentEvent] = []
        self.listener = listener

    def emit(self, agent: str, kind: str, summary: str) -> AgentEvent:
        event = AgentEvent(ts=datetime.now(), agent=agent, kind=kind, summary=summary)
        self.events.append(event)
        if self.listener:
            try:
                self.listener(event)
            except Exception as exc:  # the UI must never break a planning run
                logging.warning("event listener failed: %s", exc)
        return event
