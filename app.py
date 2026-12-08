"""Dubai AI Travel Planner — traveller-facing app."""

from __future__ import annotations

import logging
import os
from datetime import date

import streamlit as st

from planner import llm, ui
from planner.agents import UnsupportedRequestError
from planner.schemas import AgentEvent, Itinerary

INTEREST_OPTIONS = {
    "🏛️ Culture & heritage": "cultural attractions", "🍢 Local food": "local food", "🏖️ Beaches": "beaches",
    "🛍️ Shopping": "shopping", "🏜️ Adventure": "adventure", "🌿 Nature": "nature",
    "🌃 Nightlife": "nightlife", "👨‍👩‍👧 Family fun": "family activities",
}
STAY_OPTIONS = {"Affordable": "affordable", "Comfortable": "comfortable", "Luxury": "luxury"}
QUICK_STARTS = {
    "Culture & food, 4 days": ("Plan a 4-day trip to Dubai with a budget of AED 5,000, excluding flights. I enjoy cultural "
                               "attractions, local food, and beaches. I prefer affordable hotels and want to avoid crowded places."),
    "Shoestring weekend": "Plan a 3-day trip to Dubai with a budget of AED 1,200. I love culture and beaches.",
    "Family beach week": "A 7-day Dubai trip for 4 people with AED 12,000, kids love beaches, nature and adventure.",
}


def load_secrets() -> None:
    """Streamlit Cloud exposes secrets via st.secrets; mirror string values into the environment."""
    try:
        secrets = dict(st.secrets.items())
    except Exception as exc:  # no secrets file locally
        logging.debug("no Streamlit secrets available: %s", exc)
        return
    for key, value in secrets.items():
        if isinstance(value, str):
            os.environ.setdefault(key, value)


def compose_request(choices: dict) -> str:
    """Turn the composer's choices into the same plain-English request a traveller would type."""
    wants = ", ".join(INTEREST_OPTIONS[label] for label in choices["interests"]) or "a bit of everything"
    budget_text = f" with a budget of AED {choices['budget']:,}" if choices["budget"] else ""
    group = f" for {choices['travelers']} people" if choices["travelers"] > 1 else ""
    when = f" starting {choices['start'].isoformat()}" if choices.get("start") else ""
    text = (f"Plan a {choices['days']}-day trip to Dubai{group}{when}{budget_text}. I enjoy {wants}. "
            f"I prefer {STAY_OPTIONS[choices['stay']]} hotels")
    return text + (" and want to avoid crowded places." if choices["quiet"] else ".")


def composer_fields() -> dict:
    """The structured part of the composer. Returns the traveller's choices."""
    left, right = st.columns([3, 2])
    with left:
        days = st.slider("How many days?", 1, 7, 4)
        budget = st.slider("Budget for the trip, excluding flights (AED)", 0, 20000, 5000, step=250,
                           help="Set to 0 if you'd rather see what a trip costs first.")
    with right:
        travelers = st.slider("Travellers", 1, 8, 1)
        start = st.date_input("First day of the trip (optional, for weather)", value=None, min_value=date.today())
        stay = st.segmented_control("Where you'd like to stay", list(STAY_OPTIONS), default="Affordable")
        quiet = st.toggle("Prefer quieter places", value=True)
    interests = st.pills("What do you love?", list(INTEREST_OPTIONS), selection_mode="multi", default=list(INTEREST_OPTIONS)[:3])
    return {"days": days, "budget": budget, "travelers": travelers, "start": start, "stay": stay or "Affordable",
            "quiet": quiet, "interests": interests or []}


def composer() -> str | None:
    """The trip composer. Returns the request text when the traveller asks for a plan."""
    with st.container(border=True):
        choices = composer_fields()
        free_text = st.text_area("Or say it in your own words", height=80, placeholder="e.g. Three nights in Dubai for a "
                                 "couple who love street food and museums, around AED 3,000, from 20 December")
        submitted = st.button("Plan my trip", type="primary", width="stretch")
    st.caption("Quick starts")
    columns = st.columns(len(QUICK_STARTS))
    for column, (label, text) in zip(columns, QUICK_STARTS.items()):
        if column.button(label, width="stretch"):
            return text
    if submitted:
        return free_text.strip() or compose_request(choices)
    return None


def feed_line(event: AgentEvent) -> str:
    return f'<div class="feed"><b>{ui.FRIENDLY_AGENT.get(event.agent, event.agent)}</b> — {event.summary}</div>'


def plan_trip(text: str) -> Itinerary | None:
    engine = st.query_params.get("engine", "graph")
    feed: list[AgentEvent] = []  # planning runs on worker threads; only the main thread may draw
    with st.status("Planning your trip…", expanded=True) as status:
        try:
            itinerary = _run(engine, text, feed.append)
            st.markdown("".join(feed_line(event) for event in feed if event.kind == "output"), unsafe_allow_html=True)
        except UnsupportedRequestError as exc:
            status.update(label="We can't plan that one yet", state="error")
            st.warning(f"{exc} Try a Dubai trip of one to seven days.")
            return None
        except Exception as exc:  # surfaced in the traveller's words; details stay in the server log
            logging.exception("planning failed")
            status.update(label="Something went wrong", state="error")
            st.error(f"We couldn't finish this plan ({exc.__class__.__name__}). Try again, or simplify the request.")
            return None
        status.update(label="Your trip is ready", state="complete", expanded=False)
    return itinerary


def _run(engine: str, text: str, listener) -> Itinerary:  # noqa: ANN001
    if engine == "crew":
        from planner.crewai_mode import run_crewai

        return run_crewai(text, listener)
    from planner.langgraph_mode import run_langgraph

    return run_langgraph(text, listener)


def render_summary(itinerary: Itinerary) -> None:
    request, budget, hotel = itinerary.request, itinerary.budget, itinerary.hotel
    over = bool(budget.budget_aed) and budget.total_aed > budget.budget_aed
    cols = st.columns(4)
    cols[0].markdown(ui.stat_html("Trip length", f"{request.days} days", f"{request.travelers} traveller{'s' if request.travelers > 1 else ''}"),
                     unsafe_allow_html=True)
    if budget.budget_aed:
        left = budget.budget_aed - budget.total_aed
        sub = f"AED {abs(left):,.0f} {'to spare' if left >= 0 else 'over your budget'}"
        cols[1].markdown(ui.stat_html("Estimated cost", f"AED {budget.total_aed:,.0f}", sub, budget.total_aed / budget.budget_aed, over),
                         unsafe_allow_html=True)
    else:
        cols[1].markdown(ui.stat_html("Estimated cost", f"AED {budget.total_aed:,.0f}", "all in, excluding flights"), unsafe_allow_html=True)
    cols[2].markdown(ui.stat_html("Your stay", hotel.area, f"{hotel.name} · AED {hotel.nightly_aed:.0f}/night"), unsafe_allow_html=True)
    stops = sum(1 for day in itinerary.days for item in day.items if item.kind == "attraction")
    cols[3].markdown(ui.stat_html("Places", f"{stops} stops", "plus lunch and dinner every day"), unsafe_allow_html=True)
    if itinerary.narrative:
        st.markdown(f'<div class="card tip"><div class="body">{itinerary.narrative}</div></div>', unsafe_allow_html=True)
    if request.assumptions:
        st.caption("We assumed: " + "; ".join(request.assumptions))


def render_days(itinerary: Itinerary) -> None:
    st.markdown("### Your route")
    st.pydeck_chart(ui.trip_map(itinerary), width="stretch")
    st.markdown(ui.legend_html(itinerary), unsafe_allow_html=True)
    st.markdown("### Day by day")
    tabs = st.tabs([f"Day {day.day} · {day.area_focus}" for day in itinerary.days])
    for tab, day in zip(tabs, itinerary.days):
        with tab:
            st.markdown(ui.timeline_html(day, ui.DAY_COLORS[(day.day - 1) % len(ui.DAY_COLORS)]), unsafe_allow_html=True)


def render_budget(itinerary: Itinerary) -> None:
    st.markdown("### Where the money goes")
    chart_col, table_col = st.columns([2, 3])
    chart_col.altair_chart(ui.budget_chart(itinerary), width="stretch")
    labels = {"accommodation": "Stay", "food": "Food", "transport": "Getting around", "activities": "Tickets"}
    with table_col:
        for line in itinerary.budget.lines:
            tag = "Confirmed prices" if line.provenance.value == "verified" else "Estimate"
            st.markdown(f'<div class="card"><div class="title">{labels[line.category]} · AED {line.amount_aed:,.0f} '
                        f'<span class="chip">{tag}</span></div><div class="body">{line.detail}</div></div>', unsafe_allow_html=True)
    if itinerary.budget.alternatives:
        st.markdown("### Ways to save")
        for alternative in itinerary.budget.alternatives:
            st.markdown(f'<div class="card warn"><div class="body">{alternative}</div></div>', unsafe_allow_html=True)


def render_checks(itinerary: Itinerary) -> None:
    st.markdown("### We checked")
    cols = st.columns(2)
    for index, (ok, title, detail) in enumerate(ui.plan_checks(itinerary)):
        cols[index % 2].markdown(f'<div class="card {"good" if ok else "warn"}"><div class="title">{"✓" if ok else "!"} {title}</div>'
                                 f'<div class="body">{detail}</div></div>', unsafe_allow_html=True)
    story = ui.shaping_story(itinerary)
    if story:
        st.markdown("### How we shaped your plan")
        steps = "".join(f'<div class="step"><div class="amt">{amount}</div><div>{sentence}</div></div>' for amount, sentence in story)
        st.markdown(f'<div class="story">{steps}</div>', unsafe_allow_html=True)


def render_tips(itinerary: Itinerary) -> None:
    st.markdown("### Good to know")
    for tip in ui.travel_tips(itinerary):
        st.markdown(f'<div class="card tip"><div class="body">{tip}</div></div>', unsafe_allow_html=True)
    with st.expander("See how your plan came together"):
        st.markdown("".join(feed_line(event) for event in itinerary.events if event.kind in ("output", "revision")),
                    unsafe_allow_html=True)


def render_results(itinerary: Itinerary) -> None:
    render_summary(itinerary)
    render_days(itinerary)
    render_budget(itinerary)
    render_checks(itinerary)
    render_tips(itinerary)
    st.download_button("Download this itinerary", ui.itinerary_markdown(itinerary),
                       file_name=f"dubai-{itinerary.request.days}-days.md", mime="text/markdown", width="stretch")


def main() -> None:
    st.set_page_config(page_title="Dubai AI Travel Planner", page_icon="🌴", layout="wide")
    load_secrets()
    st.markdown(ui.CSS, unsafe_allow_html=True)
    st.markdown(ui.hero_html(), unsafe_allow_html=True)
    request_text = composer()
    if request_text:
        st.session_state["itinerary"] = plan_trip(request_text)
    itinerary = st.session_state.get("itinerary")
    if itinerary:
        render_results(itinerary)
    elif not llm.is_configured():
        logging.debug("no LLM key; planning runs without a written summary")


main()  # craftsman-ignore: PY007 (Streamlit executes the script top to bottom)
