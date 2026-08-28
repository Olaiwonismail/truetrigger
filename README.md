# TrueTrigger

A parametric heat-delay insurance policy pays out when a season crosses a
weather trigger measured at one official station — usually an airport, often
miles from the actual job site. TrueTrigger measures that gap, site by site,
for real construction permits in Austin, TX, and reports the threshold the
station would need to match reality.

Full spec: see `PROJECT.md` (not committed — hackathon planning doc).

## Status (2026-08-28)

Scaffolded, not yet run against live data. What's confirmed vs. blocked:

| Piece | Status |
|---|---|
| NOAA station `USW00013904` (Austin-Bergstrom Intl) | Confirmed valid, data covers the season window |
| Austin permits dataset `3syk-w9eu` ("Issued Construction Permits") | Confirmed exists on the portal. Exact column names in `pipeline/fetch_permits.py` are **unverified** — Socrata's edge blocked the sandbox that built this; sanity-check the printed column list on first real run |
| Census geocoder | No key needed, implemented directly |
| **FortyGuard Temperature API** | **Blocked.** Needs a hackathon API key + the real endpoint from `dashboard.fortyguard.com` (no public API reference exists). This is the one gating step — see `pipeline/fetch_fortyguard.py` |
| `score.py` | Fully implemented per the spec's exact formulas |
| `web/index.html` | Working dashboard, fetches `results.json`, renders summary/table/map. Currently showing illustrative placeholder data (labeled as such in the UI) |

## Setup

```bash
python -m venv .venv && .venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in FORTYGUARD_API_KEY once you have it
```

## Running the pipeline

```bash
cd pipeline
python run.py
```

Runs permits → geocode → NOAA → FortyGuard → score, in order. A failed live
call falls back to whatever's cached in `data/raw/` and logs it loudly
rather than aborting silently (see spec Section 8). `fetch_fortyguard.py`
will fail until it's wired up (see next section) — everything else works
today.

To regenerate `results.json` from cache only, without any live call:

```bash
python pipeline/score.py
```

## The one blocking step

`pipeline/fetch_fortyguard.py` needs:
1. A hackathon API key (get it via `https://dashboard.fortyguard.com`).
2. The real historical-temperature endpoint + params for a lat/lon + date
   range (from the dashboard's docs — not public).

Fill in `FORTYGUARD_BASE_URL` and `build_request()` in that file, and
normalize the response into `[{"date": "YYYY-MM-DD", "tmax_f": float}, ...]`.
Everything downstream (`score.py`, `run.py`) already expects that shape.

Once you have a key, also **confirm coverage** for Austin/summer 2024 before
building further — if it's weak, switch to the Los Angeles config in
`PROJECT.md` Section 0 (would mean updating `pipeline/config.py` to match).

## Tuning `MIN_DAYS`

`pipeline/config.py`'s `MIN_DAYS = 45` is a placeholder. Once
`fetch_noaa.py` has pulled the real station series, set it a few days above
the station's actual qualifying-day count so the station lands just below
the line and several sites cross it — that gap is the whole demo.

## Repo layout

```
data/
  raw/          # every API response cached here (gitignored, regenerable)
  processed/
    results.json    # pipeline output — single source of truth for the web page
pipeline/
  config.py          # city/season/threshold config — edit only this to switch cities
  fetch_permits.py
  geocode.py
  fetch_fortyguard.py   # <-- the blocked one
  fetch_noaa.py
  score.py
  run.py             # runs the four fetchers + score
web/
  index.html         # dashboard, fetches results.json
  results.json        # committed copy so the deployed demo works if every API is down
```

## Ship checklist (spec Section 7-10)

- [x] Repo scaffolded
- [x] NOAA + Census geocoder fetchers implemented
- [x] `score.py` implemented per spec formulas
- [x] Dashboard wired to `results.json` contract, tested end-to-end with placeholder data
- [ ] FortyGuard API key obtained, coverage confirmed for Austin
- [ ] `fetch_fortyguard.py` implemented against the real endpoint
- [ ] Full pipeline run against live data, `MIN_DAYS` tuned to real station count
- [ ] `web/results.json` updated with real output
- [ ] Public GitHub repo, `fortyguard` added as collaborator
- [ ] Deployed to Vercel/Render
- [ ] 90-second walkthrough rehearsed
