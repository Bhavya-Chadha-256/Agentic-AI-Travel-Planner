"""Presentation helpers for the traveller-facing app: theme, timeline, map, charts, tips, export."""

from __future__ import annotations

from html import escape

import altair as alt
import pandas as pd
import pydeck as pdk

from planner.schemas import DayPlan, Itinerary, ScheduledItem

TEAL, GOLD, INK, MIST = "#0E4F5C", "#C9A24D", "#14222E", "#F3F6F6"
DAY_COLORS = ["#0E4F5C", "#C9A24D", "#B5543B", "#3E7C59", "#6B4E9B", "#2F6DB5", "#A33E6C"]
MODE_ICON = {"walk": "🚶", "metro": "🚇", "taxi": "🚕"}
KIND_ICON = {"attraction": "📍", "lunch": "🍽️", "dinner": "🌙"}
FRIENDLY_AGENT = {
    "Orchestrator": "Understanding your trip",
    "Destination Research": "Finding places you'll love",
    "Logistics": "Mapping your days",
    "Budget": "Pricing it up",
    "Review": "Checking everything",
    "Crew": "Planning",
}

LATTICE = (
    "data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' width='96' height='96' viewBox='0 0 96 96'>"
    "<g fill='none' stroke='%23C9A24D' stroke-opacity='0.22' stroke-width='1.2'>"
    "<path d='M48 4 L92 48 L48 92 L4 48 Z'/><path d='M48 20 L76 48 L48 76 L20 48 Z'/>"
    "<circle cx='48' cy='48' r='8'/><path d='M0 48 H96 M48 0 V96'/></g></svg>"
)

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600&family=Manrope:wght@400;500;600;700&display=swap');
.stApp p, .stApp label, .stApp button, .stApp input, .stApp textarea, .stApp li, .stApp td, .stApp th,
.stApp [data-testid="stMarkdownContainer"] div, .stApp [data-testid="stMarkdownContainer"] span:not([class*="material"]) {{
  font-family: 'Manrope', sans-serif; }}
.stApp h1, .stApp h1 *, .stApp h2, .stApp h2 *, .stApp h3, .stApp h3 *, .stApp .serif, .stApp .stat .value, .stApp .story .amt {{
  font-family: 'Fraunces', Georgia, serif !important; font-weight: 500 !important; letter-spacing: -0.01em; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stToolbar"], [data-testid="stDecoration"] {{ display: none; }}
.block-container {{ max-width: 1120px; padding-top: 1.2rem; padding-bottom: 4rem; }}
.hero {{ background: {TEAL} url("{LATTICE}"); color: #fff; border-radius: 22px; padding: 44px 48px 40px;
         margin-bottom: 22px; box-shadow: 0 18px 40px rgba(14,79,92,.22); }}
.hero h1 {{ font-size: 46px; line-height: 1.05; margin: 0 0 10px; color: #fff; }}
.hero p {{ font-size: 18px; max-width: 560px; margin: 0; opacity: .92; }}
.hero .kicker {{ font-size: 14px; color: {GOLD}; margin-bottom: 14px; letter-spacing: .02em; }}
.stat {{ background: #fff; border-radius: 16px; padding: 16px 18px; border: 1px solid #E3EAEB; height: 100%; }}
.stat .label {{ font-size: 13px; color: #5B6B74; margin-bottom: 4px; }}
.stat .value {{ font-family: 'Fraunces', serif; font-size: 30px; line-height: 1.1; color: {INK}; }}
.stat .sub {{ font-size: 13px; color: #5B6B74; margin-top: 4px; }}
.bar {{ height: 10px; border-radius: 6px; background: #E3EAEB; overflow: hidden; margin-top: 10px; }}
.bar > div {{ height: 100%; border-radius: 6px; background: {TEAL}; }}
.bar.over > div {{ background: #B5543B; }}
.tl {{ position: relative; margin: 6px 0 4px 8px; padding-left: 26px; border-left: 2px solid #D9E2E4; }}
.tl-item {{ position: relative; padding: 4px 0 18px; }}
.tl-item::before {{ content: ""; position: absolute; left: -33px; top: 10px; width: 12px; height: 12px; border-radius: 50%;
                    background: var(--dot, {TEAL}); border: 3px solid #fff; box-shadow: 0 0 0 2px #D9E2E4; }}
.tl-time {{ font-size: 13px; color: #5B6B74; }}
.tl-name {{ font-size: 17px; font-weight: 600; color: {INK}; margin: 2px 0; }}
.tl-meta {{ font-size: 13px; color: #5B6B74; }}
.chip {{ display: inline-block; background: #EAF1F2; color: {TEAL}; border-radius: 999px; padding: 3px 10px; font-size: 12.5px;
         font-weight: 600; margin: 6px 6px 0 0; }}
.chip.free {{ background: #E9F4EC; color: #2F6B43; }}
.chip.gold {{ background: #F7EFD9; color: #7A5A12; }}
.card {{ background: #fff; border: 1px solid #E3EAEB; border-radius: 16px; padding: 16px 18px; margin-bottom: 12px; }}
.card.good {{ border-left: 5px solid #3E7C59; }}
.card.warn {{ border-left: 5px solid #B5543B; }}
.card.tip {{ border-left: 5px solid {GOLD}; }}
.card .title {{ font-weight: 700; color: {INK}; margin-bottom: 4px; }}
.card .body {{ font-size: 14.5px; color: #3C4A52; }}
.story {{ background: #fff; border: 1px solid #E3EAEB; border-radius: 16px; padding: 20px 22px; }}
.story .step {{ display: flex; gap: 14px; padding: 8px 0; border-bottom: 1px dashed #E3EAEB; }}
.story .step:last-child {{ border-bottom: 0; }}
.story .amt {{ font-family: 'Fraunces', serif; font-size: 22px; min-width: 110px; color: {INK}; }}
.legend span {{ display: inline-flex; align-items: center; gap: 6px; margin-right: 14px; font-size: 13px; color: #3C4A52; }}
.legend i {{ width: 12px; height: 12px; border-radius: 50%; display: inline-block; }}
.feed {{ font-size: 14px; color: #3C4A52; }}
.feed b {{ color: {INK}; }}
div[data-testid="stExpander"] details {{ border-radius: 14px; border-color: #E3EAEB; }}
[data-testid="stBaseButton-primary"] {{ background: {TEAL} !important; border-color: {TEAL} !important; color: #fff !important;
                                       border-radius: 12px; font-weight: 700; }}
[data-testid="stBaseButton-primary"]:hover {{ background: #0B3F4A !important; }}
.kind {{ display: inline-block; font-size: 11.5px; font-weight: 700; letter-spacing: .02em; color: #fff; border-radius: 6px;
         padding: 2px 7px; margin-right: 8px; vertical-align: 2px; background: {TEAL}; }}
.kind.meal {{ background: {GOLD}; color: {INK}; }}
</style>
"""


def hero_html() -> str:
    return (
        '<div class="hero"><div class="kicker">Dubai, planned around you</div>'
        "<h1>Your Dubai, day by day.</h1>"
        "<p>Tell us how long you have, what you love and what you'd like to spend. "
        "You'll get a route through the city that fits your budget, your pace and your taste.</p></div>"
    )


def stat_html(label: str, value: str, sub: str = "", bar: float | None = None, over: bool = False) -> str:
    bar_html = f'<div class="bar{" over" if over else ""}"><div style="width:{min(bar, 1) * 100:.0f}%"></div></div>' if bar is not None else ""
    return f'<div class="stat"><div class="label">{escape(label)}</div><div class="value">{escape(value)}</div><div class="sub">{escape(sub)}</div>{bar_html}</div>'


def _leg_chip(item: ScheduledItem) -> str:
    leg = item.leg_in
    if not leg:
        return ""
    cost = "free" if leg.cost_aed == 0 else f"AED {leg.cost_aed:.0f}"
    return f'<span class="chip">{MODE_ICON[leg.mode]} {leg.mode} · {leg.duration_min} min · {cost}</span>'


def timeline_html(day: DayPlan, color: str) -> str:
    items = []
    for item in day.items:
        place = item.place
        price = '<span class="chip free">Free entry</span>' if place.cost_aed == 0 and item.kind == "attraction" else (
            f'<span class="chip gold">AED {place.cost_aed:.0f}{" per person" if item.kind != "attraction" else ""}</span>')
        kind = (f'<span class="kind meal">{item.kind.title()}</span>' if item.kind != "attraction"
                else f'<span class="kind">{(place.tags[0].value if place.tags else "sight").title()}</span>')
        items.append(
            f'<div class="tl-item" style="--dot:{color}"><div class="tl-time">{item.start:%H:%M} – {item.end:%H:%M}</div>'
            f'<div class="tl-name">{kind}{escape(place.name)}</div>'
            f'<div class="tl-meta">{escape(place.area)}</div>{_leg_chip(item)}{price}</div>')
    notes = "".join(f'<div class="tl-meta">{"🌤" if note.startswith(("Forecast", "Typically")) else "✨"} {escape(note)}</div>'
                    for note in day.notes)
    return f'<div class="tl">{"".join(items)}</div>{notes}'


def _hex_to_rgb(color: str) -> list[int]:
    return [int(color[index:index + 2], 16) for index in (1, 3, 5)]


def trip_map(itinerary: Itinerary) -> pdk.Deck:
    """Every stop coloured by day, routes drawn in order, hotel marked in gold."""
    points, paths = [], []
    for day in itinerary.days:
        rgb = _hex_to_rgb(DAY_COLORS[(day.day - 1) % len(DAY_COLORS)])
        path = [[itinerary.hotel.lon, itinerary.hotel.lat]]
        for item in day.items:
            points.append({"name": item.place.name, "when": f"Day {day.day} · {item.start:%H:%M}", "lon": item.place.lon,
                           "lat": item.place.lat, "color": rgb})
            path.append([item.place.lon, item.place.lat])
        paths.append({"path": path, "color": rgb, "name": f"Day {day.day}"})
    points.append({"name": itinerary.hotel.name, "when": "Your stay", "lon": itinerary.hotel.lon, "lat": itinerary.hotel.lat,
                   "color": _hex_to_rgb(GOLD)})
    layers = [
        pdk.Layer("PathLayer", data=paths, get_path="path", get_color="color", width_min_pixels=3, opacity=0.7),
        pdk.Layer("ScatterplotLayer", data=points, get_position="[lon, lat]", get_fill_color="color", get_radius=120,
                  radius_min_pixels=7, pickable=True, stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2),
    ]
    return pdk.Deck(layers=layers, initial_view_state=_frame(points), tooltip={"text": "{name}\n{when}"}, map_style="light")


def _frame(points: list[dict]) -> pdk.ViewState:
    """Centre on the stops and zoom to fit their spread."""
    lats, lons = [point["lat"] for point in points], [point["lon"] for point in points]
    span = max(max(lats) - min(lats), (max(lons) - min(lons)) * 0.9)
    zoom = 12.2 if span < 0.05 else 11.4 if span < 0.12 else 10.8 if span < 0.22 else 10.3
    return pdk.ViewState(latitude=(max(lats) + min(lats)) / 2, longitude=(max(lons) + min(lons)) / 2, zoom=zoom, pitch=0)


def legend_html(itinerary: Itinerary) -> str:
    spans = "".join(f'<span><i style="background:{DAY_COLORS[(day.day - 1) % len(DAY_COLORS)]}"></i>Day {day.day} · {escape(day.area_focus)}</span>'
                    for day in itinerary.days)
    return f'<div class="legend">{spans}<span><i style="background:{GOLD}"></i>Your stay</span></div>'


def budget_chart(itinerary: Itinerary) -> alt.Chart:
    labels = {"accommodation": "Stay", "food": "Food", "transport": "Getting around", "activities": "Tickets"}
    frame = pd.DataFrame([{"Category": labels[line.category], "AED": line.amount_aed} for line in itinerary.budget.lines])
    return (alt.Chart(frame).mark_arc(innerRadius=58, outerRadius=95)
            .encode(theta=alt.Theta("AED:Q"), color=alt.Color("Category:N", scale=alt.Scale(range=DAY_COLORS[:4]),
                                                                legend=alt.Legend(title=None, orient="bottom")),
                    tooltip=["Category", alt.Tooltip("AED:Q", format=",.0f")])
            .properties(height=250).configure_view(strokeWidth=0))


def plan_checks(itinerary: Itinerary) -> list[tuple[bool, str, str]]:
    """What was checked, in the traveller's words. (ok, title, detail)."""
    request, budget, codes = itinerary.request, itinerary.budget, {violation.code for violation in itinerary.review.violations}
    checks = [
        ("OVER_BUDGET" not in codes, "Within your budget" if request.budget_aed else "Costed in full",
         f"AED {budget.total_aed:,.0f} of AED {budget.budget_aed:,.0f}" if request.budget_aed else f"AED {budget.total_aed:,.0f} all in"),
        ("SCHEDULE_OVERRUN" not in codes, "Timings work", "Opening hours and travel time between every stop are accounted for"),
        ("MISSING_INFO" not in codes, "A meal every lunch and dinner", "Picked near wherever you'll be"),
        ("DUPLICATE_ACTIVITY" not in codes, "Nothing repeated", "Every stop in the trip is a new one"),
    ]
    if request.interests:
        checks.append(("PREFERENCE_MISMATCH" not in codes, "Matches your interests",
                       ", ".join(interest.value for interest in request.interests)))
    if request.avoid_crowds:
        checks.append(("CROWDED_PLACE" not in codes, "Quieter places only", "The busiest spots were left out"))
    return checks


def shaping_story(itinerary: Itinerary) -> list[tuple[str, str]]:
    """How the plan changed across passes, as (amount, sentence)."""
    snapshots, budget_aed = itinerary.snapshots, itinerary.request.budget_aed
    if len(snapshots) < 2:
        return []
    story = [(f"AED {snapshots[0].total_aed:,.0f}", f"First draft, staying at {snapshots[0].hotel}"
              + (f" — over your AED {budget_aed:,.0f}" if budget_aed and snapshots[0].total_aed > budget_aed else ""))]
    for earlier, later in zip(snapshots, snapshots[1:]):
        levers = [lever for lever in later.applied if lever not in earlier.applied and not lever.startswith("Unresolved")]
        change = "; ".join(levers).replace("Cap hotel at", "Found a stay under").replace("Prefer free attractions", "Leaned on free sights")
        change = change.replace("Cap meals at", "Kept meals under").replace("Reduce to", "Eased the pace to")
        story.append((f"AED {later.total_aed:,.0f}", f"{change or 'Re-planned'} → {later.hotel}"))
    return story


def travel_tips(itinerary: Itinerary) -> list[str]:
    items = [item for day in itinerary.days for item in day.items]
    names = " ".join(item.place.name.lower() for item in items)
    tags = {tag.value for item in items for tag in item.place.tags}
    tips = []
    if any(item.leg_in and item.leg_in.mode == "metro" for item in items):
        tips.append("Pick up a Nol card at the airport metro station — every metro fare in this plan is priced on it.")
    if "mosque" in names:
        tips.append("For the mosque visit, cover shoulders and knees; scarves are provided for women at the door.")
    if "beach" in tags:
        tips.append("Beach mornings beat beach afternoons: shade is scarce after 11am, and the water is calmest early.")
    if "souk" in names:
        tips.append("Bargaining is expected in the souks — open at about half the asking price and enjoy the back-and-forth.")
    if "safari" in names:
        tips.append("Desert safari pickups are usually from your hotel around 15:00; bring a light layer for after sunset.")
    if "abra" in names:
        tips.append("The abra across the Creek costs AED 1 in cash — have coins ready and sit on the shaded side.")
    tips.append("Taxis are metered and plentiful; the fares shown are RTA rates with a short wait built in.")
    return tips[:5]


def itinerary_markdown(itinerary: Itinerary) -> str:
    request, budget = itinerary.request, itinerary.budget
    lines = [f"# Your {request.days}-day Dubai itinerary", "",
             f"**Stay:** {itinerary.hotel.name}, {itinerary.hotel.area} (AED {itinerary.hotel.nightly_aed:.0f}/night)",
             f"**Total:** AED {budget.total_aed:,.0f}" + (f" of AED {budget.budget_aed:,.0f}" if budget.budget_aed else ""), ""]
    for day in itinerary.days:
        lines.append(f"## Day {day.day} — {day.area_focus}")
        for item in day.items:
            leg = f" (via {item.leg_in.mode}, {item.leg_in.duration_min} min)" if item.leg_in else ""
            lines.append(f"- {item.start:%H:%M}–{item.end:%H:%M} {item.place.name}{leg}")
        lines += [f"  _{note}_" for note in day.notes] + [""]
    lines.append("## Budget")
    lines += [f"- {line.category.title()}: AED {line.amount_aed:,.0f} — {line.detail}" for line in budget.lines]
    if budget.alternatives:
        lines += ["", "## Ways to save"] + [f"- {alternative}" for alternative in budget.alternatives]
    if itinerary.narrative:
        lines += ["", "## Summary", itinerary.narrative]
    return "\n".join(lines)
