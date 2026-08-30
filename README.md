# TrueTrigger

A parametric heat-delay insurance policy pays out when a season crosses a
weather trigger measured at one official station — usually an airport, often
miles from the actual job site. TrueTrigger measures that gap, site by site,
for real construction permits, and reports the threshold the station would
need to match reality.

Two cities are built: **Austin, TX** (`python pipeline/run.py`) and
**Los Angeles, CA** (`TT_CITY=la python pipeline/run.py`). Austin came back
one-directional — the station over-reports at every site. LA was chosen to
test the method where the error should run both ways.

Full spec: see `PROJECT.md` (not committed — hackathon planning doc).

## Status (2026-08-28)

Every data source is live. Nothing is stubbed. The constraint now is API
credits, not access.

| Piece | Status |
|---|---|
| NOAA station `USW00013904` (Austin-Bergstrom Intl) | **Live.** 122/122 days of the season returned, all with TMAX |
| Austin construction permits | **Live**, but not from Socrata — see below. 6 real active sites, each with permit-supplied coordinates |
| Census geocoder | Implemented, now a fallback only (permits arrive with geometry) |
| FortyGuard Temperature API | **Live**, but the hackathon credit grant is spent — 4 of 6 sites fetched |
| `score.py` | Signed and coverage-matched — see "Scoring changed" below |
| `web/index.html` | Working dashboard, direction-agnostic, `?city=` switches |
| NOAA station `USW00093134` (LA Downtown/USC) | **Live.** 46/46 days of the window, all with TMAX |
| LA construction permits | **Live**, but not from Socrata and not the spec's dataset — see the LA section |
| LA FortyGuard | **Live.** 4 sites × 46 days complete, 0 failures. Carries a measured calibration caveat |

### Result: 6 of 6 sites, full season

Station (Bergstrom) crossed 100 °F on 11 days. Every site crossed it fewer
times — the direction is unanimous.

| Site | lat | lon | Site days | Gap | Offset | `fix` |
|---|---|---|---|---|---|---|
| 2631 Kramer Ln | 30.394 | −97.719 | 5 | −6 | −0.5 °F | 102 °F |
| 5800 E Parmer Ln | 30.369 | −97.611 | 4 | −7 | −1.4 °F | 103 °F |
| 1412 Norseman Ter | 30.365 | −97.710 | 7 | −4 | −0.1 °F | 101 °F |
| 805 E Rundberg Ln | 30.357 | −97.687 | 6 | −5 | −0.3 °F | 102 °F |
| 4401 Tilley St | 30.296 | −97.695 | 5 | −6 | +0.0 °F | 102 °F |
| 7200 Springfield Dr | 30.164 | −97.729 | 3 | −8 | −1.5 °F | 104 °F |

The two most peripheral sites (Springfield far south, Parmer far northeast)
carry both the largest gaps and the only non-trivial offsets, while the three
central sites sit at parity with the airport. Divergence tracks distance from
the core, which is what the runway-heat-island reading predicts.

### Known sampling limit — state this before anyone asks

All six sites fall in lon −97.73…−97.61, the eastern third of the configured
BBOX (−97.95…−97.55). **No site lies west of −97.75**, so Austin's western
hills — higher, greener, the terrain most likely to run the other way — are
untested. The claim is scoped to north/central/east Austin, not "Austin".

This was not a deliberate choice. An earlier draw included 5707 Southwest
Pkwy (lon −97.845, the only hills site); it dropped out of the permit query
overnight and was replaced. Adding it back costs 122 activities (~515k
credits) and is the single most informative thing left to do.

### The site population is pinned

`fetch_permits` asks the city for the most recent active permits, and that
answer changes daily. On 2026-08-29 two sites silently left the top 6 and
were replaced mid-analysis. `run.py` therefore reuses
`data/raw/geocoded_sites.json` once it exists, so the same code and season
give the same sites and `results.json` reproduces. `--refresh-sites`
deliberately re-draws the population and *will* change your results.

The grant is ~474 heatmap activities and a 6-site season needs 732 — it never
fit. See the credit note at the top of `pipeline/fetch_fortyguard.py`;
credits reset 2026-10-02. Everything already fetched is cached on disk and
re-scores for free.

`run.py` now prices the run before spending anything: it counts the days not
already cached, multiplies by the measured ~4,220 credits per activity, and
compares that against the live balance. If the run is unaffordable it skips
the fetch loudly and still scores what is cached, rather than half-spending
the grant and dying on 402s two sites from the end. Finishing all six sites
needs 266 activities, ~1.12M credits.

### The permits source changed

The spec's Socrata dataset (`3syk-w9eu` on `data.austintexas.gov`) returns a
hard **403 to every client we can reach it from** — plain `requests`, `curl`,
browser User-Agent, datacenter and residential IPs, across the `/resource/`,
`/api/views/` and `/api/v3/` paths, and the dataset landing page too. The
dataset itself is alive (last updated 2026-08-01); the edge just refuses us.

The same records are served by the city's own ArcGIS instance:

```
https://maps.austintexas.gov/arcgis/rest/services/Shared/Permits/MapServer/0
```

It is open, has richer fields, and carries point geometry — so sites arrive
already located and the Census geocoder is only a fallback now. Set in
`config.PERMITS_LAYER_URL`.

### FortyGuard, as actually implemented

The API reference is public at `https://docs-api.fortyguard.com` (the spec
assumed it was behind the dashboard login). What `fetch_fortyguard.py` uses:

- `POST https://api.fortyguard.com/v1/heatmap`, header `api-key: <KEY>`
- Async: the POST returns an `activity_id`; poll
  `GET /v1/status/<activity_id>` until `status` is `Completed` or `Failed`
- Body: a ~500 m `polygon_aoi` around the site, `date_time` with
  `filter_type: 3` (single day), `granularity: 60` (metres),
  `analytic_type: "tcm"`
- Tiles come back with `{tile_id, average_temperature, min_temperature,
  max_temperature}` in °C. We take **`max_temperature`** — the day's peak,
  the direct analogue of NOAA's TMAX, which is what a day-count needs.

Sanity-checked against the station over 2024-06-01..18: the two track within
about 2 °F, which is the right order of agreement for a real location a few
miles from the airport.

One activity per site per day, ~25 s each. A full season is 122 days × 6
sites = 732 activities, so days run in a pool (`MAX_WORKERS`) — roughly an
hour end to end. Every response is cached to
`data/raw/fortyguard/<slug>/<date>.json`, and re-runs only call the API for
days not already on disk, so an interrupted run resumes where it stopped.

## Setup

```bash
python -m venv .venv && .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in FORTYGUARD_API_KEY
```

## Running the pipeline

Run from the repo root — paths in `config.py` are relative to the working
directory, so `cd pipeline` first would scatter output into `pipeline/data/`.

```bash
python pipeline/run.py              # Austin (default)
TT_CITY=la python pipeline/run.py   # Los Angeles
```

Runs permits → geocode → NOAA → FortyGuard → score, in order. A failed live
call falls back to whatever's cached in `data/raw/<city>/` and logs it loudly
rather than aborting silently (spec Section 8).

Useful individually:

```bash
python pipeline/fetch_fortyguard.py probe   # one call, dumps the raw response shape
python pipeline/score.py                    # re-score from cache, no live calls
```

## Adding a city

`TT_CITY` picks one module out of `pipeline/cities/`. Each module holds
everything city-specific — station, season, threshold, BBOX, permit source —
and `cities/__init__.py` checks at load time that it defines the full set,
so a half-written city fails immediately instead of an hour into a fetch.

Raw caches and results are namespaced per city (`data/raw/<slug>/`,
`data/processed/<slug>/results.json`). That namespacing is the point of the
indirection: both used to be single shared paths, so a second city would have
overwritten the first one's `results.json` and collided with its FortyGuard
day-cache, which is real spent credits and not cheaply regenerable.

A new city needs a permit source. `fetch_permits.py` dispatches on
`PERMITS_SOURCE`; adding a city whose portal is shaped differently means
adding a `fetch_raw_*` / `select_sites_*` pair there and nothing else.

## Scoring changed (supersedes spec Section 5)

Two formulas were wrong for this data, and both failed in the direction of
the conclusion — which is the dangerous direction.

**`missed` is now signed `gap`.** `max(0, site − station)` can only see a
station that under-reports. Station-vs-site mismeasurement is inherently
two-directional, and in this dataset every site runs the *other* way, so the
original formula reported a flat zero everywhere. `gap = site − station`,
with a `direction` field of `station_over` / `station_under` / `match`.

**`fix` is now count-matched, not mean-shifted.** `round(T − offset)` derives
the correction from the mean site-station difference. Those means are −0.3,
−0.1, +0.0 and −1.3 °F — near zero — so that formula returned **100 °F for
every site: "no correction needed"**, from data where the day counts differ
by 4–7 days. The estimator was blind, not merely imprecise. `fix` is now the
lowest integer trigger at which the station stops over-reporting relative to
the site — a quantile match rather than a shift — which returns 101–104 °F.

**`risk` is normalised per direction.** It was `gap / site_days` regardless of
sign, and that denominator is small exactly when the station over-reports — so
LA's coastal site (1 qualifying day, gap −5) rendered as **−500%** and Austin's
coolest as **−267%**. Percentages of nothing nameable. It now divides by the
side that is the reference for that direction: `site_days` when the station
under-reports (the share of days the site earned that the station missed),
`station_days` when it over-reports (the share of days the station reported
that the site never had). Both stay inside ±100% — Austin now reads −36…−73%,
LA −83…+79%.

**Counts are coverage-matched.** A site missing part of the season is scored
only over days it actually has, with the station scored over those same days.
Otherwise a partially-fetched site looks cooler purely because it was
measured less — again biasing toward the conclusion. Rows carry
`days_covered`; check it before quoting a row.

### What the numbers do and don't say

The mean offsets are ~0 °F. **This is not a temperature finding, and stating
it as one ("the airport is hotter") collapses under the first question.**
What the data shows is trigger frequency: the station crosses the 100 °F
policy threshold 1.6–3.3× as often as the job sites, because 11 days sits on
the steep part of the distribution where a fraction of a degree moves the
count sharply. Frame it as threshold sensitivity plus station siting —
Bergstrom is a runway heat island — never as a temperature gap.

Note also that with station days (11) below `MIN_DAYS` (14), nothing fires
anywhere in this dataset, so there is no "contractor denied a payout it
earned" story here. What is left is calibration: the trigger is priced off a
station that does not represent the sites. In the over-reporting direction
the party carrying mispriced risk is the insurer or reinsurer, not the
contractor.

## Los Angeles

### Why Downtown/USC and not LAX

Both were candidates. LAX (`USW00023174`) would have given the cleaner
one-directional story — a station cooled by the marine layer, Valley job
sites 20 miles inland — but two things measured *before* any site data was
pulled ruled it out:

| | LAX | Downtown/USC |
|---|---|---|
| days ≥95 °F, summer 2024 | **1** | **6** |
| same, series shifted +1 °F | 1 | 8 |
| +2 °F | 1 | 11 |
| +5 °F | 2 | 19 |
| median TMAX | 74 °F | 84 °F |

LAX's summer is one freak day (6 Sep, 102 °F) and then nothing above 92 °F.
At a 95 °F trigger it sits on a dead-flat tail, so there is no steep shoulder
to tune `MIN_DAYS` against and the Austin method does not transfer. USC's 6
days sit on the steep part, exactly as Bergstrom's 11 did.

The second reason is in the calibration below.

### FortyGuard runs warm in LA — which is why the direction matters

Coverage was confirmed before any bulk pull: a Valley point returned 90 tiles
at 107.5 °F on 2024-09-06, a coastal point 129 tiles at 74.2 °F. Then
FortyGuard was sampled **at each station's own coordinates** and compared
against that station's TMAX:

| date | FG @ LAX | LAX obs | diff | FG @ USC | USC obs | diff |
|---|---|---|---|---|---|---|
| 2024-09-06 | 101.5 | 102 | −0.5 | 106.2 | 112 | −5.8 |
| 2024-09-05 | 92.1 | 87 | **+5.1** | 105.4 | 102 | +3.4 |
| 2024-08-20 | 87.3 | 82 | **+5.3** | 100.0 | 97 | +3.0 |
| 2024-07-06 | 83.8 | 80 | **+3.8** | 91.0 | 88 | +3.0 |

Austin agreed within about 2 °F. LA runs **+3 to +5 °F warm on ordinary hot
days** and cold on the one extreme day. That is the reason LAX was rejected
on evidence rather than taste: a uniform warm bias of that size *by itself*
manufactures a "station under-reports" result at every site, which is exactly
what the LAX pairing would have produced. Bias and conclusion would have
pointed the same way with no way to separate them.

A two-directional result is self-controlling against this. No uniform offset
produces opposite signs at coastal and Valley sites, and the `near_station`
site (2.0 mi from USC) is a deliberate control — if the pipeline is sound its
gap should be near zero. **Read that row first.** It is the check on
everything else, and the +3 °F residual above says site offsets in the low
single digits are within instrument error, not signal.

### The permits source, again

The spec's dataset (`pi9x-tg5x` on `data.lacity.org`) is unreachable: 403 on
`/resource/`, `/api/views/`, `/api/v3/` and the landing page, plain and
browser-UA. It is not LA-specific — `data.cityofnewyork.us` and
`api.us.socrata.com` 403 identically, so this network cannot reach Socrata at
all and no request shape gets around it.

Unlike Austin there is no official citywide ArcGIS mirror. The only LADBS
2020-present layer covers Council Districts 8/9 (South LA, useless for a
coast-to-Valley study) and the citywide LA Hub layer stops at Feb 2020. What
is used instead is LADBS permit records redistributed by Shovels via the Esri
Living Atlas — same `Bldg-new` / `Bldg-addition` / `Grading` /
`Bldg-alter/repair` vocabulary, 14,648 active permits inside the BBOX.

**The cost of that substitution is real and worth stating up front:**
`JOB_VALUE`, `FEES` and building area are **100% empty** on the LA-city rows,
so Austin's ">$250k job" scale floor has no equivalent. Job scale is ranked
from the free-text description instead (`LA_TRIVIAL_PHRASES` /
`LA_SUBSTANTIAL_PHRASES` in `fetch_permits.py`). LA sites are real active
construction, but smaller on average than Austin's.

### Sites are stratified, not convenience-sampled

Austin took "the most recent active permits, spread a bit", and that sample
landed entirely in the eastern third of the metro — the README above has to
scope the whole finding to north/central/east Austin. LA's premise *is* the
coast-to-Valley gradient, so leaving the spread to chance risked four sites
in one thermal regime and a study that could not answer its own question.

LA draws one site per thermal zone. Zone centroids are fixed in
`cities/la.py` on geography alone and were chosen before any temperature data
was pulled, so this stratifies the sample without selecting on the outcome.

| zone | site | lat, lon | mi from USC |
|---|---|---|---|
| `coastal` | 12441 W Verdi St | 33.989, −118.420 | 11.4 |
| `mid_basin` | 1735 S Hayworth Ave | 34.045, −118.370 | 7.7 |
| `near_station` | 1137 S Marietta St | 34.027, −118.214 | **2.0** |
| `valley` | 9438 N Burnet Ave | 34.242, −118.463 | 18.5 |

### The window is 46 days, not the full season

`2024-08-01 .. 2024-09-15`. Credits only covered ~194 activities this cycle
and a 4-site full season needs 488. The window is not cherry-picked to the
result: it contains **all six** of the station's ≥95 °F days from the whole
of summer 2024, verified against the full Jun 1 – Sep 30 series, so nothing
that could trigger the policy is excluded. It drops cooler June/July days,
which if anything works against the finding by removing days where every
location agrees.

`MIN_DAYS = 9`, derived the same way as Austin's: the station crossed 95 °F
on 6 days, so 9 leaves it 3 short of firing. +1 °F → 8 days (still short),
+2 °F → 11 (fires).

### Result: 4 of 4 sites, and the error runs both ways

| zone | site | mi from stn | Station | Site | Gap | Direction | Offset | `fix` |
|---|---|---|---|---|---|---|---|---|
| `coastal` | 12441 W Verdi St | 11.4 | 6 | 1 | −5 | station_over | −6.7 °F | 106 °F |
| `mid_basin` | 1735 S Hayworth Ave | 7.7 | 6 | 6 | 0 | match | +0.0 °F | 95 °F |
| `near_station` | 1137 S Marietta St | 2.0 | 6 | 17 | +11 | station_under | +5.1 °F | 91 °F |
| `valley` | 9438 N Burnet Ave | 18.5 | 6 | 29 | +23 | station_under | +7.7 °F | 86 °F |

This is what LA was chosen for and Austin could not provide: one station,
sites on both sides of it, corrected triggers spanning **86 °F to 106 °F** —
a 20-degree range of "the right trigger" depending only on which side of the
city the job is. No single number prices all four.

### But the control failed, and it changes how to read that table

`near_station` was placed 2.0 mi from the station as a check: its gap should
have been near zero. It came back **+5.1 °F and +11 days**. Chasing that
down is the most important result of the LA run:

* FortyGuard sampled at the **station's own coordinates** returns the same
  value as the control site 2.0 mi away — +0.0, +0.0, +0.1 °F across the
  three tested days. Not close: the same.
* Austin shows the same signature. Its two closest sites (1.4 mi apart)
  return **identical values on 34 of 122 days**; at 2.1 mi, 28 of 122.

So FortyGuard's effective resolution is coarser than about 2 miles, well
short of the 60 m tiles the API advertises and the "street-level" premise
this project was built on. On the days tested the control site is not
measuring its own microclimate — it is returning the station's location, so
its offset is **FortyGuard-minus-NOAA disagreement rather than siting**.

State the limit of that inference plainly: it rests on three days, and those
three are not representative of the window. FortyGuard-minus-NOAA on them was
+3.0, +3.4 and −5.8 °F (mean +0.2 °F), against the control site's +5.1 °F
mean across all 46. So the *direction* of the problem is established — some
large fraction of every site's offset is cross-instrument — but its
magnitude is not pinned down, and 5.1 °F is the best available estimate
rather than a measured constant. That is what the 46-day baseline below is
for.

Subtracting that offset — using the control as the calibration reference,
which is what it is for — gives:

| zone | mi | raw offset | control-corrected |
|---|---|---|---|
| `near_station` | 2.0 | +5.1 °F | +0.0 °F (by construction) |
| `mid_basin` | 7.7 | +0.0 °F | −5.1 °F |
| `coastal` | 11.4 | −6.7 °F | −11.8 °F |
| `valley` | 18.5 | +7.7 °F | +2.6 °F |

The control lands at zero and the picture stays coherent and still
two-directional: the coast runs far cooler than downtown, the Valley warmer.

**What survives and what does not.** The coast-to-Valley gradient is real and
large — Venice and Van Nuys differ by 14.4 °F on average and 26.5 °F at peak,
and FortyGuard resolves separations of 5 miles and up perfectly well (no two
LA sites returned an identical value on any of the 46 days). The relative
ordering and the two-directional structure are sound. What is **not** sound
is any absolute "the station under-reports by 11 days" claim, because roughly
5 °F of every site's offset is cross-instrument disagreement rather than
geography. `results.json` deliberately stores the raw measurement rather than
a corrected one; the dashboard carries the caveat next to the figures.

Austin is unaffected by this. Its site offsets span −1.45 to +0.03 °F, so
there is no meaningful FortyGuard-minus-NOAA offset there to subtract, and
its conclusion was about trigger frequency rather than temperature anyway.

### The single most informative thing left to do

Measure FortyGuard at `USW00093134`'s own coordinates for all 46 days of the
window — one clean baseline series — and subtract it. That is 46 activities.
Credits reset 2026-10-03; the current cycle has ~10 left, and spending them
on a 13-day partial estimate would repeat the mistake this repo already
documents once. The bias is not a constant to guess at: across the four
tested days it ranged from **+3.4 °F to −5.8 °F**, flipping sign on the
hottest day of the year, so a short sample would not pin it down.

## Neither city can produce an over-payment, and that is a bug in the rule

Across both cities the trigger has never fired. Austin reached 11 days against
`MIN_DAYS = 14`; LA reached 6 against 9. That is not a coincidence of climate —
both configs derived `MIN_DAYS` as *station days + 3*, which **guarantees the
station cannot fire**. An insurer over-payment requires the station to fire
while the site stays below the trigger, so that rule makes one of the two
findings this project exists to measure structurally impossible.

The result is that the only realisable case is a contractor under-payment, and
across ten scored sites there is exactly one that survives scrutiny: LA's
`valley` site at 29 days against a station that saw 6. Its robustness is
checkable — it takes **8 °F** of uniform downward correction before it stops
crossing, against a measured instrument bias of +3 to +5 °F.

To get an over-payment, set `MIN_DAYS` *below* the station's own count.

## Next city: Inland Empire / Orange County

The strongest remaining candidate, screened on 2024 station data before
committing anything:

| station | mean | days ≥95 °F |
|---|---|---|
| Riverside Municipal (`USW00003171`) | 94.2 °F | **68** |
| Ontario (`USW00003102`) | 92.3 °F | 49 |
| Long Beach (`USW00023129`) | 82.4 °F | 7 |
| Santa Ana John Wayne (`USW00093184`) | 79.3 °F | **4** |

Over the best 60-day window (2024-06-22 .. 2024-08-20) Riverside crosses 95 °F
on **52 days**. With `MIN_DAYS = 30` the station fires, while coastal Orange
County sites recorded **zero** — an over-payment on sites that never once hit
the trigger. It survives past **+12 °F** of instrument bias, roughly 3× what
was measured in LA. Flip the reference to Santa Ana and the same fetch yields
the under-payment direction.

Draw coastal sites from Orange County, not Long Beach: Long Beach breaks at
about +10 °F of bias, Santa Ana holds past +12 °F.

### Permit access is solved, and not just for one city

`Nationwide New Construction Permits` on the same ArcGIS host that serves LA:

```
https://services5.arcgis.com/ygiShlCiglrHaijs/arcgis/rest/services/Nationwide_New_Construction_Permits/FeatureServer/0
```

37,142 records across all 50 states, point geometry, with `STATUS`,
`START_DATE`, `PROPERTY_TYPE`, `CATEGORY` and `CONTRACTOR_NAME` populated —
207 records inside the Inland Empire zone, 120 in coastal Orange County. Since
this network cannot reach Socrata at all, this replaces the per-city portal
hunt that cost time in both Austin and LA.

Same limitation as LA: `PROPERTY_ASSESS_MARKET_VALUE` is **0% populated**, so
there is still no job-scale floor.

## Tuning `MIN_DAYS`

`config.MIN_DAYS = 14` is tuned against the real station series, not a
placeholder. Austin-Bergstrom hit ≥100 °F on **11 days** of summer 2024, so
14 leaves the station 3 days short of firing.

The station sits on a steep part of the distribution, which is what makes the
demo work — shifting the whole series by a degree or two swings the count
hard:

| Offset | Days ≥100 °F |
|---|---|
| +0 °F | 11 |
| +1 °F | 23 |
| +2 °F | 35 |
| +3 °F | 52 |

If you change `THRESHOLD_F`, re-derive `MIN_DAYS` from the new station count
rather than keeping 14.

## Repo layout

```
data/
  raw/<city>/   # every API response cached here (gitignored, regenerable)
    fortyguard/<site-slug>/<date>.json    # one per site-day, makes runs resumable
  processed/<city>/
    results.json    # pipeline output — single source of truth for the web page
pipeline/
  cities/
    __init__.py      # city loader; validates a city module has every required name
    austin.py        # station, season, threshold, BBOX, permit source
    la.py
  config.py          # loads one city via TT_CITY and re-exports it flat
  fetch_permits.py   # Austin permits GIS + LA permits, dispatched on PERMITS_SOURCE
  geocode.py         # Census fallback for sites lacking geometry
  fetch_fortyguard.py
  fetch_noaa.py
  score.py
  run.py             # runs the four fetchers + score
web/
  index.html         # dashboard; ?city=la switches, default Austin
  results.json       # committed Austin copy so the demo works if every API is down
  results.la.json    # committed LA copy
```

`results.json` carries a `summary.placeholder` flag; the dashboard shows a
caution badge only when it is true. Anything `score.py` writes sets it false.

## Ship checklist (spec Section 7-10)

- [x] Repo scaffolded
- [x] NOAA + Census geocoder fetchers implemented
- [x] `score.py` implemented per spec formulas
- [x] Dashboard wired to `results.json` contract
- [x] FortyGuard API key obtained, endpoint confirmed, coverage verified for Austin
- [x] `fetch_fortyguard.py` implemented against the real endpoint
- [x] `MIN_DAYS` tuned to the real station count
- [x] Scorer made signed, count-matched and coverage-matched
- [x] All 6 sites fetched, full 122-day season each
- [x] Site population pinned so runs reproduce
- [x] `web/results.json` published with real output
- [x] LA city module added, `TT_CITY` city loader, per-city data namespacing
- [x] LA: 4 of 4 sites fetched, 46/46 days each, scored to `data/processed/la/`
- [x] FortyGuard calibrated against both LA stations' own coordinates
- [x] Nationwide permit layer found — removes the per-city portal hunt
- [ ] LA: 46-day FortyGuard baseline at `USW00093134` (46 activities, needs Oct 3 credits)
- [ ] Re-derive `MIN_DAYS` below the station count so an over-payment is possible
- [ ] Optional: add a western-hills site to close the sampling gap (122 activities)
- [ ] Public GitHub repo, `fortyguard` added as collaborator
- [ ] Deployed to Vercel/Render
- [ ] 90-second walkthrough rehearsed
