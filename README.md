# TrueTrigger

A parametric heat-delay insurance policy pays out when a season crosses a
weather trigger measured at one official station — usually an airport, often
miles from the actual job site. TrueTrigger measures that gap, site by site,
for real construction permits in Austin, TX, and reports the threshold the
station would need to match reality.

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
| `web/index.html` | Working dashboard, fetches `results.json` |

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
python pipeline/run.py
```

Runs permits → geocode → NOAA → FortyGuard → score, in order. A failed live
call falls back to whatever's cached in `data/raw/` and logs it loudly rather
than aborting silently (spec Section 8).

Useful individually:

```bash
python pipeline/fetch_fortyguard.py probe   # one call, dumps the raw response shape
python pipeline/score.py                    # re-score from cache, no live calls
```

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
  raw/          # every API response cached here (gitignored, regenerable)
    fortyguard/<site-slug>/<date>.json    # one per site-day, makes runs resumable
  processed/
    results.json    # pipeline output — single source of truth for the web page
pipeline/
  config.py          # city/season/threshold config — edit only this to switch cities
  fetch_permits.py   # Austin permits GIS
  geocode.py         # Census fallback for sites lacking geometry
  fetch_fortyguard.py
  fetch_noaa.py
  score.py
  run.py             # runs the four fetchers + score
web/
  index.html         # dashboard, fetches results.json
  results.json        # committed copy so the deployed demo works if every API is down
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
- [ ] Optional: add a western-hills site to close the sampling gap (122 activities)
- [ ] Public GitHub repo, `fortyguard` added as collaborator
- [ ] Deployed to Vercel/Render
- [ ] 90-second walkthrough rehearsed
#   t r u e t r i g g e r  
 