# TrueTrigger — PROJECT.md

Build a dashboard that proves a construction heat-insurance policy is measured at the wrong place. It pulls real building sites, compares street-level temperature against the policy's official weather station, and outputs a basis-risk score plus a corrected trigger for each site.

**Deadline: FortyGuard Hackathon'26, submission by Aug 30 (GST). Scope for one clean city, three to six real sites, one design. Do not widen scope.**

Read this whole file before writing code. Build in the order in Section 7. The riskiest work comes first on purpose.

---

## 0. City configuration (edit only this block to switch cities)

Every city-specific value lives here. To change cities, edit this block; the rest of the spec refers back to it. The real gate is FortyGuard coverage, so confirm it serves the chosen city before pulling anything (Section 7, step 1).

**Default — Austin, Texas.** Live, address-level permits, real summer heat, and the market where this insurance actually sells: Aon's extreme-heat parametric cover for Texas contractors is a real product. That lets the pitch say, truthfully, that this insurance is sold to Texas contractors today.

- city / state: `Austin` / `TX`
- season window: `2024-06-01` to `2024-09-30` (Summer 2024)
- reference station: Austin-Bergstrom Intl, GHCN id `USW00013904` (alternate: Camp Mabry `USW00013958`) — confirm with the NCEI search service
- trigger: `T = 100°F`. Set `D` (minimum qualifying days) **to the real data:** after pulling the station series, put `D` a few days above the station's actual count, so the station lands just below the line and several sites cross it. That gap is the whole demo. Placeholder `D = 45` until the real count is in.
- permit portal: `data.austintexas.gov`, dataset "Issued Construction Permits" — confirm the dataset id on the portal
- map bounding box `[lat_min, lat_max, lon_min, lon_max]`: `[30.10, 30.52, -97.95, -97.55]`

**Backup — Los Angeles, California.** The most dramatic station-to-site gap in the country: a cool coast and baking inland valleys. California also has the oldest state heat-safety rule, which strengthens the "why now."

- city / state: `Los Angeles` / `CA`
- season window: `2024-06-01` to `2024-09-30`
- reference station: LAX `USW00023174`, or Downtown/USC `USW00093134` — confirm
- trigger: `T = 95°F` (or 100°F), `D` tuned to the station count as above
- permit portal: `data.lacity.org`, "Building and Safety Permit Information" — confirm the dataset id
- map bounding box: `[33.90, 34.34, -118.55, -118.15]`

Why not Phoenix, despite the hotter weather: its public building-permit dataset is stale (last updated March 2023, an aggregate export, no live address-level records), so it can't supply the real, recent, geocodable job sites this build needs.

---

## 1. What this is

A parametric heat-delay insurance policy pays a contractor when a season crosses a weather trigger, measured at one official station (usually an airport). That station can sit miles from the job site and read cooler than the site. When it does, real qualifying heat happens on the ground but the trigger never fires. The gap between the station and the site is called **basis risk**. TrueTrigger measures it, site by site, and reports the threshold the station would need to match reality.

The demo tells one story on one screen: the station said "no payout," but most of the real sites crossed the line.

## 2. Core logic (implement exactly this)

- A policy is defined by a temperature threshold `T`, a minimum day count `D`, and a season window. Take all three from Section 0.
- Default policy (Austin): **pay if the season has `D` or more days at or above `T = 100°F`** over the season window. Tune `D` as Section 0 describes, so the station lands just below the line and several sites cross it.
- One reference station is read for the whole policy. Its qualifying-day count is the same for every site.
- Each site has its own street-level daily temperature, so its own qualifying-day count.
- Basis risk for a site = the qualifying days the station failed to see, as a share of the site's own qualifying days.
- The corrected station threshold = the threshold the station would need so it fires when the site does.

Everything else in the UI is a presentation of these numbers.

## 3. Output contract — `data/processed/results.json`

This file is the single source of truth. The pipeline writes it; the web reads it. Match this shape exactly so the frontend does not need to recompute anything.

```json
{
  "summary": {
    "city": "Austin",
    "state": "TX",
    "season": "Summer 2024",
    "station_name": "Austin-Bergstrom Intl",
    "station_id": "USW00013904",
    "threshold_f": 100,
    "min_days": 45,
    "station_days": 40,
    "station_fired": false,
    "sites_total": 6,
    "sites_crossed": 5,
    "avg_offset_f": 3.2,
    "payout_usd": 500000,
    "generated_at": "2026-08-27",
    "data_note": "FortyGuard street-level temperature, NOAA GHCN-Daily station record, City of Austin issued construction permits."
  },
  "sites": [
    {
      "addr": "4200 S Congress Ave",
      "type": "Mixed-use tower",
      "station": 40,
      "site": 51,
      "missed": 11,
      "risk": 22,
      "offset": 4.8,
      "fix": 95,
      "crossed": true,
      "x": 0.42,
      "y": 0.55
    }
  ]
}
```

Field meanings: `station` = station days ≥ T; `site` = site days ≥ T; `missed` = site − station (floored at 0); `risk` = round(missed / site × 100); `offset` = average °F the site runs hotter than the station over the window (1 decimal); `fix` = corrected station threshold in °F; `crossed` = site ≥ D; `x`,`y` = normalized 0–1 map position (Section 5).

The existing prototype hardcodes a `SITES` array and derives `missed`/`risk`/`crossed` in JS. Replace that: `fetch('results.json')`, read `summary` and `sites`, and render the precomputed fields.

## 4. Data sources (exact endpoints)

### a. Building permits — the real job sites
Most US cities publish permits on a Socrata portal. Find the city's "building permits" or "issued permits" dataset and read it through the SODA API:

```
GET https://<portal-domain>/resource/<dataset-id>.json?$limit=200&$where=<filters>
```

For the default city this is the "Issued Construction Permits" dataset on `data.austintexas.gov` (see Section 0). Filter to recent permits with real street addresses and outdoor construction (new build, structural). Keep three to six with clean addresses. An app token in the `X-App-Token` header avoids throttling but is not required at low volume. Confirm the dataset id on the portal before coding; do not guess it.

### b. Geocode the addresses — free, no key
US Census Geocoder turns each address into latitude and longitude:

```
GET https://geocoding.geo.census.gov/geocoder/locations/onelineaddress
    ?address=<url-encoded address>&benchmark=Public_AR_Current&format=json
```

Read `result.addressMatches[0].coordinates` (`x` = longitude, `y` = latitude). Drop any address that does not match and pick another permit.

### c. FortyGuard — street-level site temperature
Use the hackathon API key and the FortyGuard docs for the exact endpoint and parameters (get these first; treat as the project's gating unknown). What you need from it: **daily maximum 2-metre air temperature at each site's latitude/longitude, across the season window, for a US city.** If FortyGuard returns hourly data, aggregate to a daily max per site. Normalize to °F. Cache every response to `data/raw/`.

### d. NOAA — the official station temperature
Tokenless. NCEI Access Data Service, GHCN-Daily:

```
GET https://www.ncei.noaa.gov/access/services/data/v1
    ?dataset=daily-summaries
    &stations=<GHCN_STATION_ID>
    &dataTypes=TMAX
    &startDate=2024-06-01&endDate=2024-09-30
    &units=standard        # standard = Fahrenheit
    &format=json
```

`units=standard` returns TMAX in °F, matching the `T = 100°F` trigger. Use the reference station and season window from Section 0 (Austin-Bergstrom, `USW00013904`). Confirm the id with the NCEI search service before hardcoding it. Cache the response to `data/raw/`.

## 5. The scorer — `pipeline/score.py`

Load the cached site series and the single station series, align by date over the window, and compute per site:

```
window       = dates June 1 .. Sep 30
station_days = count(d in window where station_tmax[d] >= T)     # same for all sites
site_days    = count(d in window where site_tmax[d]   >= T)
missed       = max(0, site_days - station_days)
risk         = round(missed / site_days * 100) if site_days else 0
offset       = round(mean over window of (site_tmax[d] - station_tmax[d]), 1)
fix          = round(T - offset)
crossed      = site_days >= D
```

Map position, using the metro bounding box from Section 0 `[lat_min, lat_max, lon_min, lon_max]`:

```
x = clamp((lon - lon_min) / (lon_max - lon_min), 0.08, 0.92)
y = clamp((lat_max - lat) / (lat_max - lat_min), 0.08, 0.92)
```

Summary: `station_fired = station_days >= D`; `sites_crossed = count(crossed)`; `avg_offset_f = round(mean(site offsets), 1)`. Write `results.json`.

## 6. Repo layout

```
truetrigger/
  data/
    raw/                 # every API response cached here
    processed/
      results.json       # the one file the web reads
  pipeline/
    fetch_permits.py
    geocode.py
    fetch_fortyguard.py
    fetch_noaa.py
    score.py
    run.py               # runs the four fetchers + score, writes results.json
  web/
    index.html           # the chosen design, fetches results.json
    results.json         # committed copy for the deployed demo
  .env.example           # FORTYGUARD_API_KEY=, SOCRATA_APP_TOKEN=
  README.md
```

## 7. Build order (risk-first, ~4 days)

1. **Confirm FortyGuard access and coverage first.** Get the key, read the docs, confirm it serves daily/hourly historical 2m temperature for your city and season. If a city has weak coverage, switch cities now. Nothing else matters until this works.
2. **Pull and cache one full season of all three sources.** Permits → geocode → three to six sites. FortyGuard site temps. NOAA station temps. Save raw responses to `data/raw/`. These caches are also the demo's safety net.
3. **Write `score.py`.** Produce `results.json`. This is the heart of the project and it is short.
4. **Wire `results.json` into one design.** Take one skin from the prototype, swap the hardcoded array for `fetch('results.json')`, render the precomputed fields. Do not restyle four designs; pick one.
5. **Ship.** Public GitHub repo, deploy `web/` to Vercel or Render for the live link, add `fortyguard` as a repo collaborator, write the README, rehearse a 90-second walkthrough.

## 8. Fallback / demo safety

Never let the live demo depend on three live APIs at once. Commit `web/results.json`. The deployed page reads that committed file, so it renders even if every upstream API is down during judging. Keep `run.py` able to regenerate it from `data/raw/` without any live call. If a live pull fails mid-build, fall back to the cache and log it loudly; do not fabricate values.

## 9. Guardrails — do not overclaim

- **Audit the plain-temperature delay trigger.** It uses air temperature, which is what FortyGuard provides. Do not build around a heat-index or humidity worker-safety rider; FortyGuard does not supply humidity.
- **Do not claim OSHA compliance or heat-rule measurement.** Those rules use heat index, not plain air temperature. OSHA and state heat rules belong in the pitch only as "why this matters now," never as something the tool measures.
- **US-only coverage is intentional and correct** for this use case. It is a fit, not a limitation to apologize for.
- **State the scope of the claim honestly.** The tool measures the gap between the station and the site. It does not assert how contractors negotiate policies or whether the station is contractually movable; those are open questions to validate with a real broker, not facts to put on screen.
- **Label numbers.** Until real data is flowing, mark figures as illustrative in the UI. Once real, name the sources.

## 10. Definition of done

- `run.py` produces `results.json` with three or more real, geocoded permitted sites, real FortyGuard site temperatures, real NOAA station temperatures, and computed basis risk and corrected threshold for each.
- One web design fetches and renders that file, showing the station verdict, the per-site table, and at least one visual.
- Public GitHub repo with README, a live demo URL, and `fortyguard` added as collaborator.
- A clean 90-second path: what the policy is, what the station said, what the sites actually did, the corrected trigger.

## 11. Tech and environment

Python 3 with `requests` and `pandas` for the pipeline. Plain static HTML/CSS/JS for the web (the prototype is already this). Secrets in `.env`, never committed: `FORTYGUARD_API_KEY`, optional `SOCRATA_APP_TOKEN`. NOAA and the Census geocoder need no key. Submission target: Dashboard format, Data Analysis & Correlation track.
