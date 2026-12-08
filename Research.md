# Research — Data Sources

**Checked on:** 8 December 2026, from this machine, with live requests to each source · **Spec:** [Problem Statement](Project%20Context/Problem%20Statement.md) · **Design:** [ARCHITECTURE.md](ARCHITECTURE.md)

Every data source named in the problem statement was checked on two questions: **can it be called** (a live request, with the real response recorded below) and **is it free to use for this project** (the provider's own pricing and terms pages). Alternatives were checked where a named source turned out to be unusable.

This project is a non-commercial, educational demonstration. Several free tiers below are limited to non-commercial use, which this project meets.

---

## 1. Summary

| Need | Source | Callable? | Free? | Key? | Verdict |
|---|---|---|---|---|---|
| Weather | **Open-Meteo** | ✅ Live Dubai forecast and history returned | ✅ Non-commercial, < 10,000 calls/day | No | **Use** |
| Places (attractions, restaurants) | **OpenStreetMap via Overpass** | ✅ Through public mirrors; main server was at capacity | ✅ ODbL, attribution | No | **Use at build time**, not per request |
| Geocoding | **Nominatim** | ✅ Returned Al Fahidi coordinates | ✅ Max 1 request/second | No | **Use at build time** only |
| Routing (drive time / distance) | **OSRM demo server** | ✅ Returned a 10.5 km, 13 min route | ✅ Non-commercial, max 1 request/second | No | **Use**, with caching and the estimation fallback |
| Place descriptions, images, facts | **Wikidata + Wikipedia** | ✅ Returned Dubai museums and a page summary | ✅ CC0 / CC BY-SA | No | **Use** |
| Currency (USD → AED) | **Frankfurter** | ✅ Returned 3.6725 | ✅ Free, no quotas | No | **Use** (or the fixed peg) |
| Currency (backup) | ExchangeRate-API open access | ✅ Returned daily rates | ✅ Free, attribution required | No | Backup |
| Places (rich details, ratings) | Google Places API (New) | ✅ Endpoint live; refuses calls without a key | ⚠️ Free monthly caps per SKU, billing account needed | Yes | **Optional** |
| Routes (traffic-aware, transit) | Google Routes API | ✅ Endpoint live; refuses calls without a key | ⚠️ 10,000 free/month (Essentials) | Yes | **Optional** |
| Metro and taxi fares | RTA website | ✅ Pages load | ✅ Public information | No | **Copy by hand** into the dataset |
| Tourism information | Visit Dubai | ❌ Blocks automated requests (HTTP 403) | ⚠️ No reuse terms found | — | **Manual reference** only |
| Tourism open data | Dubai Pulse / Data.Dubai | ❌ Dubai Pulse timed out; Data.Dubai rejects automated requests | ⚠️ Licence not confirmed | — | **Not relied on** |
| Hotel rates | Amadeus Hotel APIs | ❌ Test server no longer exists; production blocks requests | ❌ Not available | Yes | **Drop**; use curated hotel data |
| Attraction ticket prices | Official venue websites | ✅ Most load (some block bots) | ✅ Public information | No | **Copy by hand**, with source URL |
| Places (alternative) | OpenTripMap | ✅ Endpoint live; key required | ✅ 5,000 requests/day, non-commercial, ODbL | Yes (free) | Optional alternative |
| Places (alternative) | Foursquare Places | ✅ Endpoint live; key required | ⚠️ Free tier unclear on pricing page | Yes | Not recommended |

---

## 2. Sources that work

### 2.1 Open-Meteo — weather

| | |
|---|---|
| Endpoints tested | `api.open-meteo.com/v1/forecast` and `archive-api.open-meteo.com/v1/archive` |
| Result | **HTTP 200.** Forecast for Dubai: 28.0 °C, 29.0 °C, 24.3 °C for 8–10 Dec 2026, no rain. Archive for 1–3 Jul 2025: 39.7 °C, 37.4 °C, 39.9 °C |
| Response time | 0.7–0.9 s |
| Key | None |
| Free tier | Non-commercial only. Fewer than 10,000 calls a day, 5,000 an hour, 600 a minute (about 300,000 a month) |
| Licence | Data under CC BY 4.0. Attribution required |
| Source | [open-meteo.com/en/terms](https://open-meteo.com/en/terms), [open-meteo.com/en/pricing](https://open-meteo.com/en/pricing) |

**Use:** forecast for trips starting within 16 days. For trips further out, use the **archive** endpoint to compute typical highs for the travel month, rather than a hand-typed table. Cache per date range.

### 2.2 OpenStreetMap via Overpass — places

| | |
|---|---|
| Endpoint tested | `/api/interpreter` on four public servers, query: museums within 3 km of Al Fahidi |
| Result | `overpass-api.de` (main server): **HTTP 502, "server is currently at capacity"**, even after retrying with back-off. `overpass.private.coffee` and `maps.mail.ru`: **HTTP 200, 5 results**: Dubai Museum, Women's Museum, Mawaheb Art Studio, Coffee Museum, Akaas Visual Arts. `overpass.kumi.systems`: HTTP 200 but an empty body |
| Key | None |
| Limits | About 10,000 requests and 1 GB a day per user on public servers. Using public servers as the back end of an app is listed as a problem; commercial use of the main server is against its policy |
| Licence | OpenStreetMap data under ODbL: credit "© OpenStreetMap contributors"; derived databases must be shared under the same licence |
| Source | [Overpass usage guidelines](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html), [OSM wiki](https://wiki.openstreetmap.org/wiki/Overpass_API), [openstreetmap.org/copyright](https://www.openstreetmap.org/copyright) |

**Use:** run Overpass queries **once, in a dataset build script**, to collect attractions, restaurants, metro stations and hotels with coordinates. Save the result into `data/dubai.json`. The live app reads the local file. This respects the "not an app back end" rule and avoids the capacity errors seen on the main server.

### 2.3 Nominatim — geocoding

| | |
|---|---|
| Endpoint tested | `nominatim.openstreetmap.org/search?q=Al Fahidi Historical Neighbourhood, Dubai` |
| Result | **HTTP 200.** One match: tourism attraction at 25.2642, 55.3002 |
| Key | None |
| Limits | At most 1 request per second; a real User-Agent or Referer is required; results must be cached; no autocomplete, no systematic or bulk querying, no reselling |
| Source | [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) |

**Use:** only in the dataset build script, to fill in coordinates for places copied by hand, one request per second. Never on the traveller's request path.

### 2.4 OSRM demo server — routing

| | |
|---|---|
| Endpoint tested | `router.project-osrm.org/route/v1/driving/55.2972,25.2637;55.2744,25.1972` (Al Fahidi → Burj Khalifa) |
| Result | **HTTP 200.** 10,493 m, 776 s (about 13 minutes by road) |
| Key | None |
| Limits | At most 1 request per second; reasonable, non-commercial use only; no uptime guarantee |
| Source | [OSRM demo server](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server) |

**Use:** driving time and distance for taxi legs, cached by origin and destination. Because the planner makes many leg requests per itinerary, the safest pattern is to **precompute a travel-time table** between all dataset places in the build script (paced at 1 request per second) and look legs up locally at run time. The distance-based estimate in the architecture stays as the fallback. OSRM has no public transport profile, so metro legs keep the estimation rule.

### 2.5 Wikidata and Wikipedia — descriptions and images

| | |
|---|---|
| Endpoints tested | Wikidata SPARQL (`query.wikidata.org/sparql`): museums located in Dubai. Wikipedia REST (`/api/rest_v1/page/summary/Dubai_Frame`) |
| Result | **HTTP 200** for both. Wikidata returned Dubai museums (for example "Dubai Moving Image Museum"). Wikipedia returned the Dubai Frame summary with its Wikidata ID and thumbnail |
| Key | None |
| Licence | Wikidata: CC0 (no conditions). Wikipedia text: CC BY-SA (attribution and share-alike); images carry their own licences on Wikimedia Commons |

**Use:** short descriptions, official websites and images for places in the dataset build script. Store the page link with each record for attribution.

### 2.6 Frankfurter — currency conversion

| | |
|---|---|
| Endpoint tested | `api.frankfurter.dev/v2/rate/usd/aed` |
| Result | **HTTP 200.** `{"date":"2026-12-08","base":"USD","quote":"AED","rate":3.6725}` |
| Key | None |
| Terms | Free, including commercial use; no quotas, but rate-limited against abuse; no SLA; attribution appreciated, not required |
| Note | The older v1 paths returned `not found` for this pair; use v2 |
| Source | [frankfurter.dev](https://frankfurter.dev/) |

**Use:** convert USD (or other currencies) budgets to AED. The dirham is pegged to the dollar at 3.6725, which this call confirms, so the fixed peg is a valid offline fallback.

**Backup:** ExchangeRate-API open access (`open.er-api.com/v6/latest/USD`) also returned **HTTP 200** with daily rates. It needs no key but requires a visible "Rates By Exchange Rate API" link, allows caching, forbids redistribution, and asks for at most one call an hour ([terms](https://www.exchangerate-api.com/docs/free)).

### 2.7 RTA website — metro and taxi fares

| | |
|---|---|
| Pages tested | `rta.ae/.../public-transport/fares` and `.../public-transport/nol` |
| Result | **HTTP 200** for both. The fare figures are loaded by JavaScript and are not in the page source, so they cannot be read automatically |
| Open data | RTA's open-data page offers reports and statistics PDFs, not a fares or stations dataset or an API; it directs data requests to Dubai Pulse |
| Terms | Public information; RTA accepts no liability for use of the data |
| Source | [RTA fares](https://www.rta.ae/wps/portal/rta/ae/public-transport/fares), [RTA open data](https://www.rta.ae/wps/portal/rta/ae/home/open-data) |

**Use:** open the fares page in a browser and copy the Nol Silver zone fares and the taxi flag-fall, per-km, minimum and airport fares into the dataset, with the page URL and the date checked. Metro station locations come from OpenStreetMap (§2.2).

---

## 3. Sources that work but need a key

### 3.1 Google Places API (New)

| | |
|---|---|
| Endpoint tested | `places.googleapis.com/v1/places:searchText`, without a key |
| Result | **HTTP 403 PERMISSION_DENIED**: the service is live and requires a key |
| Free monthly use (global list) | Text Search Pro: 5,000, then $32 per 1,000 · Nearby Search Pro: 5,000, then $32 per 1,000 · Place Details Essentials: 10,000, then $5 per 1,000 · Place Details Pro: 5,000, then $17 per 1,000 · ID-only Text Search and Place Details: unlimited |
| Billing | The pricing pages show per-SKU free caps only; no $200 monthly credit is mentioned. Maps Platform keys are created in a Google Cloud project with billing enabled, so a card is expected at sign-up (confirm when creating the key) |
| Storage rules | Place IDs may be stored indefinitely. Coordinates may be cached for up to 30 days. Names, addresses, ratings and reviews may not be copied, stored or redistributed outside Google's services |
| Source | [Pricing](https://developers.google.com/maps/billing-and-pricing/pricing), [Places policies](https://developers.google.com/maps/documentation/places/web-service/policies) |

**Verdict: optional.** Free caps are generous for a demo, but Google's storage rules forbid building the dataset from Places results. Only live lookups (fetched and shown, not saved) are allowed, which adds a card-backed dependency for little gain over OpenStreetMap.

### 3.2 Google Routes API

| | |
|---|---|
| Endpoint tested | `routes.googleapis.com/directions/v2:computeRoutes` (TRANSIT), without a key |
| Result | **HTTP 403 PERMISSION_DENIED**: the service is live and requires a key |
| Free monthly use | Compute Routes Essentials: 10,000, then $5 per 1,000 · Compute Routes Pro: 5,000, then $10 per 1,000. Transit pricing is not listed separately |
| Billing and storage | As for Places: billing-enabled project; route coordinates cacheable for up to 30 days |

**Verdict: optional.** The only checked source with public-transport routing and live traffic. Worth enabling if a key is available; OSRM plus the estimation rule covers the rest.

### 3.3 OpenTripMap (alternative for places)

| | |
|---|---|
| Endpoint tested | `api.opentripmap.com/0.1/en/places/radius` near Al Fahidi, without a key |
| Result | **HTTP 401 Unauthorized**: live, key required |
| Free tier | $0 a month, non-commercial, 5,000 requests a day, 10 a second |
| Licence | ODbL. Storing, caching and modifying the data are explicitly allowed |
| Source | [Product](https://dev.opentripmap.org/product), [Pricing](https://dev.opentripmap.org/price) |

**Verdict: optional alternative** to Overpass for attractions, with a free key and friendlier caching terms.

### 3.4 Foursquare Places (alternative for places)

| | |
|---|---|
| Endpoint tested | `places-api.foursquare.com/places/search`, without a key |
| Result | **HTTP 401 Invalid request token**: live, key required |
| Free tier | Unclear: the pricing page says "up to 10,000 free calls on Pro endpoints" but its table shows 0–500 free calls; paid Pro calls cost $15 per 1,000 |
| Source | [foursquare.com/pricing](https://foursquare.com/pricing/) |

**Verdict: not recommended.** Conflicting free-tier figures; nothing it offers that OpenStreetMap and Wikidata don't.

---

## 4. Sources that could not be used

### 4.1 Amadeus Hotel APIs

| | |
|---|---|
| Test server | `test.api.amadeus.com` **has no DNS record**: the free self-service test environment no longer exists |
| Production | `api.amadeus.com` answered **HTTP 410 "This request was blocked by our security service"** |
| Developer portal | `developers.amadeus.com` loads, but its content is rendered in the browser, so no notice about the change could be read automatically |

**Verdict: drop.** There is no free, reachable hotel-rate API. Hotels come from the curated dataset: names, areas and coordinates from OpenStreetMap (`tourism=hotel`), nightly rates as typical ranges marked `estimated`.

### 4.2 Visit Dubai

`visitdubai.com/en` returned **HTTP 403** to an automated request. Its terms page could not be located (the expected URL returns "Page not found"), so no reuse permission was found. **Verdict:** use it only as a human reference when choosing which attractions to include; write descriptions in our own words or take them from Wikipedia.

### 4.3 Dubai Pulse and Data.Dubai

- `dubaipulse.gov.ae` **timed out** on every attempt (25–30 s).
- `data.dubai`, the newer official portal run by the Dubai Data and Statistics Establishment, answered **"Request Rejected"** to automated requests.
- No tourism dataset or licence could be confirmed on either.

**Verdict: not relied on.** Worth a manual look in a browser for downloadable tourism or metro datasets; anything useful would be downloaded once into the dataset with its licence noted.

### 4.4 Official attraction websites

`dubaiframe.ae` loaded (**HTTP 200**); `burjkhalifa.ae` returned **HTTP 403** to an automated request. **Verdict:** ticket prices are copied by hand from each official site into the dataset, with the URL and date, and marked `verified`.

---

## 5. Recommended data stack

| Layer | Source | When it runs |
|---|---|---|
| Places (attractions, restaurants, hotels, metro stations) | OpenStreetMap via Overpass mirror | Dataset build script, once |
| Coordinates for hand-added places | Nominatim (1 request/s) | Dataset build script |
| Descriptions, images, official links | Wikidata + Wikipedia | Dataset build script |
| Travel-time table between places | OSRM demo server (1 request/s) | Dataset build script; estimation rule as fallback |
| Ticket prices, hotel rate ranges, RTA fares | Copied by hand from official sites | Manual, with URL and date |
| Weather | Open-Meteo forecast and archive | Live, cached per date range |
| Currency | Frankfurter (peg 3.6725 as fallback) | Live, cached daily |
| Optional live enrichment | Google Routes (transit, traffic) | Live, only with a key |

All core sources are free, keyless and checked working. The live app depends on only two external services (Open-Meteo and Frankfurter), both with offline fallbacks. Everything else is gathered once into `data/dubai.json`, which keeps the app fast and within every provider's usage rules.

### Attribution the app must show

- "© OpenStreetMap contributors" (ODbL), with a link to openstreetmap.org/copyright
- "Weather data by Open-Meteo.com" (CC BY 4.0)
- Wikipedia text: link to the source page (CC BY-SA)
- If ExchangeRate-API is used: "Rates By Exchange Rate API"

### Changes made to the architecture

All of these are now in [ARCHITECTURE.md](ARCHITECTURE.md) §3, §5.4 and §10:

- The Amadeus hotel tool is removed; hotel rates are typical ranges marked `estimated`.
- A dataset build step (`scripts/build_dataset.py`) runs Overpass, Nominatim, Wikidata and OSRM once, paced to their limits.
- Legs come from Google Routes when a key is set, otherwise from the OSRM travel-time table, otherwise from the distance estimate.
- "Typical weather" for trips beyond the forecast window comes from the Open-Meteo archive.
- The app footer shows the attribution lines above.

---

## 6. Coverage check — is this enough to build on?

A second round of live checks on 8 Dec 2026 measured what the open sources actually hold for Dubai (bounding box 24.95–25.40 N, 54.95–55.60 E), to decide which fields can be filled automatically and which need hand curation.

| Data | What OpenStreetMap returned | Field coverage | Consequence |
|---|---|---|---|
| Named attractions (museums, galleries, attractions, theme parks, zoos, aquariums, viewpoints) | **270** | English name 196 · opening hours 48 (18%) · Wikidata link 39 · fee tag 29 · price (`charge`) 6 · website 43 | Enough places to choose from; hours and prices must be completed by hand for the chosen 40–60 |
| Restaurants | **3,445** | opening hours 532 (15%) · cuisine 1,002 (29%) | Plenty to choose from; typical cost per person is curated by cuisine and price band |
| Hotels | **878** | name 784 · star rating 125 (14%) · Wikidata 242 | Enough to pick 12–18 across tiers; tier completed by hand where stars are missing |
| Metro stations | **64** (e.g. Burj Khalifa / Dubai Mall, Emirates Towers, Airport Terminal 3, Business Bay) | names and coordinates | Complete enough for "near metro" and leg choice; fare zones added by hand from the RTA zone map |

| Capability | Check | Result |
|---|---|---|
| Whole travel-time table in few calls | OSRM `table/v1/driving` with 4 places | **HTTP 200**: full 4×4 distance and duration grid in one request (e.g. Al Fahidi → Burj Khalifa 10,493 m). Supports up to 100 points per call, so the full table needs only a handful of requests |
| Popularity without Google ratings | Wikimedia page-views API, 2025 totals | **HTTP 200**: Burj Khalifa 2,139,393 views, Dubai Frame 65,404. Page titles must be taken from each place's Wikidata link (a guessed title returned "Not Found") |
| Mirror reliability | Same Overpass queries across mirrors | Mirrors time out under large queries (HTTP 504) or return HTML errors; the main server answered the metro query. The build script must try several servers in turn and cache results |

**Verdict: enough.** The open sources cover the parts that are hard to type by hand: thousands of candidate places with exact coordinates, metro stations, a full road travel-time grid, popularity, descriptions and weather history. What they do not cover is a small, bounded set of facts that no free API publishes:

| Must be hand-curated | Amount for the target dataset | Source to copy from |
|---|---|---|
| Ticket prices | 40–60 attractions (a third or more are free) | Official venue sites, with URL and date |
| Opening hours where OSM lacks them | ~35–50 attractions, ~25 restaurants | Official sites |
| Typical restaurant cost | By cuisine and price band (a short table) | Published menus and price guides |
| Hotel nightly rate ranges | 3 tiers × main areas | Published rates on hotel sites |
| RTA fares and metro zones | One fare table, 64 stations' zones | rta.ae fares page and zone map |
| Visit duration defaults | One table by place type | Set by the team, marked `estimated` |

This is about a day of careful data entry, stored in `data/curation.yaml` with a source URL for every number, which is what lets the app label prices as "Confirmed" honestly.

---

## Appendix — how each check was run

All requests were sent with a descriptive User-Agent (`dubai-travel-planner-research/0.1`) and a 20–30 s timeout.

```bash
curl "https://api.open-meteo.com/v1/forecast?latitude=25.2048&longitude=55.2708&daily=temperature_2m_max,precipitation_sum&timezone=Asia/Dubai&forecast_days=3"
curl "https://archive-api.open-meteo.com/v1/archive?latitude=25.2048&longitude=55.2708&start_date=2025-07-01&end_date=2025-07-03&daily=temperature_2m_max&timezone=Asia/Dubai"
curl --data-urlencode 'data=[out:json][timeout:20];node["tourism"="museum"](around:3000,25.2637,55.2972);out 5;' https://overpass.private.coffee/api/interpreter
curl "https://nominatim.openstreetmap.org/search?q=Al+Fahidi+Historical+Neighbourhood,+Dubai&format=json&limit=1"
curl "https://router.project-osrm.org/route/v1/driving/55.2972,25.2637;55.2744,25.1972?overview=false"
curl -G -H "Accept: application/sparql-results+json" --data-urlencode 'query=SELECT ?item ?itemLabel WHERE { ?item wdt:P31 wd:Q33506; wdt:P131 wd:Q612. SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT 5' https://query.wikidata.org/sparql
curl "https://en.wikipedia.org/api/rest_v1/page/summary/Dubai_Frame"
curl "https://api.frankfurter.dev/v2/rate/usd/aed"
curl "https://open.er-api.com/v6/latest/USD"
curl -X POST https://places.googleapis.com/v1/places:searchText -H "X-Goog-FieldMask: places.displayName" -d '{"textQuery":"museum in Dubai"}'   # 403 without key
curl -X POST https://routes.googleapis.com/directions/v2:computeRoutes -H "X-Goog-FieldMask: routes.duration" -d '{...}'                    # 403 without key
dig +short test.api.amadeus.com                                                                                                          # no record
```

Terms and pricing were read from the providers' own pages linked in each section on the same day. Limits change; recheck them before a public launch.
