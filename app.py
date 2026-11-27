"""Dubai AI Travel Planner — Streamlit front end for the LangGraph and CrewAI modes."""

from __future__ import annotations

import logging
import os
import threading

import streamlit as st

from planner import llm
from planner.agents import UnsupportedRequestError
from planner.schemas import AgentEvent, Itinerary

PRESETS = {
    "Spec example": ("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural "
                     "attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places."),
    "Tight budget (triggers a revision)": "Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.",
    "Impossible budget (stops at the revision cap)": "Plan a 5-day trip to Dubai with a budget of AED 300. I like culture.",
    "Family week": "A 7-day Dubai trip for 4 people with AED 12,000, kids love beaches, nature and adventure.",
}
ICONS = {"Orchestrator": "🧭", "Destination Research": "🔎", "Logistics": "🗺️", "Budget": "💰", "Review": "✅", "Crew": "🤝"}


def load_secrets() -> None:
    """Streamlit Cloud exposes secrets via st.secrets; mirror string values into the environment for the LLM layer."""
    try:
        secrets = dict(st.secrets.items())
    except Exception as exc:  # no secrets file locally
        logging.debug("no Streamlit secrets available: %s", exc)
        return
    for key, value in secrets.items():
        if isinstance(value, str):
            os.environ.setdefault(key, value)


def sidebar() -> tuple[str, str]:
    st.sidebar.title("Dubai AI Travel Planner")
    mode = st.sidebar.radio("Orchestration framework", ["LangGraph", "CrewAI"], horizontal=True)
    preset = st.sidebar.selectbox("Example requests", list(PRESETS))
    st.sidebar.divider()
    st.sidebar.caption(f"LLM: `{llm.model_name()}` — {'configured ✅' if llm.is_configured() else 'no key set'}")
    st.sidebar.caption("Data: curated Dubai dataset · RTA fares · published attraction prices")
    return mode, PRESETS[preset]


def render_header(itinerary: Itinerary) -> None:
    request, budget = itinerary.request, itinerary.budget
    cols = st.columns(4)
    cols[0].metric("Days", request.days)
    delta = f"{budget.total_aed - budget.budget_aed:+,.0f} vs budget" if budget.budget_aed else None
    cols[1].metric("Total cost", f"AED {budget.total_aed:,.0f}", delta=delta, delta_color="inverse")
    cols[2].metric("Hotel", itinerary.hotel.area, itinerary.hotel.tier)
    cols[3].metric("Review", "Passed" if itinerary.review.passed else "Issues remain", f"{len(itinerary.snapshots)} pass(es)")
    if itinerary.narrative:
        st.info(itinerary.narrative)
    elif not llm.is_configured():
        st.caption("Set an LLM key to get a written summary of the itinerary.")
    if request.assumptions:
        st.warning("Assumptions: " + "; ".join(request.assumptions))


def render_days(itinerary: Itinerary) -> None:
    hotel = itinerary.hotel
    st.markdown(f"**Stay:** {hotel.name} — {hotel.area}, AED {hotel.nightly_aed:.0f}/night")
    for day in itinerary.days:
        with st.expander(f"Day {day.day} · {day.area_focus}", expanded=day.day == 1):
            st.table([{"Time": f"{item.start:%H:%M}–{item.end:%H:%M}", "Stop": item.place.name, "Type": item.kind,
                       "Area": item.place.area, "Cost (AED)": f"{item.place.cost_aed:.0f}",
                       "Get there": (f"{item.leg_in.mode} · {item.leg_in.duration_min} min · AED {item.leg_in.cost_aed:.0f}"
                                     if item.leg_in else "")} for item in day.items])
            for note in day.notes:
                st.caption(note)


def render_budget(itinerary: Itinerary) -> None:
    budget = itinerary.budget
    st.bar_chart({line.category: line.amount_aed for line in budget.lines})
    st.table([{"Category": line.category, "AED": f"{line.amount_aed:,.0f}", "Basis": line.detail,
               "Source": line.provenance.value} for line in budget.lines])
    if budget.alternatives:
        st.markdown("**Ways to bring it under budget**")
        for alternative in budget.alternatives:
            st.markdown(f"- {alternative}")


def render_review(itinerary: Itinerary) -> None:
    st.table([{"Revision": snap.revision, "Hotel": snap.hotel, "Total (AED)": f"{snap.total_aed:,.0f}",
               "Violations": ", ".join(snap.violations) or "none", "Levers applied": "; ".join(snap.applied) or "—"}
              for snap in itinerary.snapshots])
    for violation in itinerary.review.violations:
        st.error(f"{violation.code}: {violation.message}")


def render_trace(itinerary: Itinerary) -> None:
    for event in itinerary.events:
        st.markdown(f"`{event.ts:%H:%M:%S}` {ICONS.get(event.agent, '•')} **{event.agent}** · {event.kind} — {event.summary}")


def render_itinerary(itinerary: Itinerary) -> None:
    render_header(itinerary)
    tabs = st.tabs(["Itinerary", "Budget", "Review & revisions", "Agent trace"])
    for tab, renderer in zip(tabs, (render_days, render_budget, render_review, render_trace)):
        with tab:
            renderer(itinerary)


def run(mode: str, text: str) -> Itinerary | None:
    from planner.crewai_mode import LLMNotConfiguredError, describe_crew, run_crewai
    from planner.langgraph_mode import run_langgraph

    from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

    script_ctx = get_script_run_ctx()
    with st.status("Agents at work…", expanded=True) as status:
        def listener(event: AgentEvent) -> None:
            add_script_run_ctx(threading.current_thread(), script_ctx)  # parallel graph nodes run in worker threads
            st.write(f"{ICONS.get(event.agent, '•')} **{event.agent}** — {event.summary}")

        try:
            itinerary = run_langgraph(text, listener) if mode == "LangGraph" else run_crewai(text, listener)
        except UnsupportedRequestError as exc:
            status.update(label="Request outside scope", state="error")
            st.warning(str(exc))
            return None
        except LLMNotConfiguredError as exc:
            status.update(label="CrewAI needs an LLM key", state="error")
            st.info(str(exc))
            st.table(describe_crew())
            return None
        status.update(label="Itinerary ready", state="complete", expanded=False)
    return itinerary


def main() -> None:
    st.set_page_config(page_title="Dubai AI Travel Planner", page_icon="🌴", layout="wide")
    load_secrets()
    mode, preset_text = sidebar()
    st.title("Dubai AI Travel Planner")
    st.caption("Five specialised agents · shared state · parallel research · review loop · same itinerary format in both frameworks")
    text = st.text_area("Describe your trip", value=preset_text, height=100)
    if st.button("Plan my trip", type="primary"):
        itinerary = run(mode, text)
        if itinerary:
            render_itinerary(itinerary)


main()  # craftsman-ignore: PY007 (Streamlit executes the script top to bottom)
