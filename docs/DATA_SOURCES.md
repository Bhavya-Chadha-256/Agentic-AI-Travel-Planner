# Data sources

Every number the planner shows carries a provenance tag so the traveller can tell what is confirmed from what is estimated.

| Tag | Meaning | Shown as |
|---|---|---|
| `verified` | Taken from an official or published source, with the URL stored on the record | "Confirmed prices" |
| `api` | Returned by a live service during this run | "Live" |
| `estimated` | Computed by the planner from distances, averages or typical ranges | "Estimate" |

## Curated dataset — `data/dubai.json`

The planner always starts from this file and always completes with it, whether or not any live source is reachable.

| Section | Records | Fields that matter | Source basis |
|---|---|---|---|
| `attractions` | 40 across 14 neighbourhoods — Al Fahidi / Bur Dubai, Deira, Al Seef, Jumeirah, Dubai Marina / JBR, Downtown, Al Barsha, Al Quoz, Palm Jumeirah, Zabeel, Trade Centre, Jaddaf, Ras Al Khor, Bur Dubai creekside — half of them free | tags, cost, duration, crowd level, rating, opening hours, metro access, indoor/outdoor | Visit Dubai listings; ticket prices from each venue's official site where marked `verified` |
| `restaurants` | 21, AED 20–350 per person, from shawarma stands to creekside and pier dining | cost, tags, hours, location | Public listings; prices are typical per-person estimates |
| `hotels` | 14 across three tiers (budget AED 150–210, mid AED 340–480, luxury AED 1,100–1,800 per night) in nine areas | nightly rate, area, metro access, what each is good for | Typical shoulder-season rates; marked `estimated` |
| `fares` | RTA metro zone fares (Nol Silver), taxi flag-fall, per-km and minimum fares, airport taxi flag-fall | — | [rta.ae](https://www.rta.ae) |
| `airport` | DXB | coordinates, metro access | — |

Opening hours, crowd levels and durations are used by the scheduler; prices by the budget agent; coordinates by routing and the map.

## Live sources

| Source | What it adds | Key needed | Enabled by | Fallback |
|---|---|---|---|---|
| **Open-Meteo** forecast | Daily maximum temperature and rainfall for trips starting within 16 days; produces the per-day weather notes | None | `USE_WEATHER=true` (default) | Seasonal averages for the month, labelled "Typically" |
| **Google Routes** | Road distance and duration for each leg (DRIVE for taxi, TRANSIT for metro, WALK) | `GOOGLE_MAPS_API_KEY` | `USE_LIVE_APIS=true` | Straight-line distance × 1.3 road factor at a mode-specific speed, plus access time |
| **OpenStreetMap / Overpass** | Extra restaurants near the shortlisted attractions, tagged `api` | None | `USE_LIVE_APIS=true` | Curated restaurants only |

Fares are never taken from a live source: the RTA table is applied to whichever distance was used, so a live route changes the time and the taxi fare consistently.

## Estimation rules

| Quantity | Rule |
|---|---|
| Travel mode | Walk ≤ 1 km; metro when both ends are near a station and ≥ 3 km apart; otherwise taxi |
| Travel time | Road km ÷ speed (walk 4.5, metro 35, taxi 30 km/h) + access time (metro 12 min, taxi 5 min) |
| Taxi fare | max(minimum fare, flag-fall + per-km × road km); airport flag-fall when a leg touches DXB |
| Metro fare | Zone by straight-line distance: ≤ 5 km zone 1, ≤ 15 km zone 2, otherwise zone 3 |
| Food | Sum of chosen meals + AED 25 breakfast per day, × travellers |
| Accommodation | Nightly rate × (days − 1) nights × ⌈travellers ÷ 2⌉ rooms |
| USD budgets | Converted at 3.6725 AED per USD, recorded as an assumption |

## Keeping the data fresh

- Prices marked `verified` should be re-checked against the stored `source_url` before a demo; a one-line change in `data/dubai.json` is all that is needed.
- New places only need the fields above; `load_data()` validates every record on start-up, so a typo fails fast rather than producing a wrong plan.
