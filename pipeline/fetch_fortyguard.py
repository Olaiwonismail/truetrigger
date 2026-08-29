"""Pull street-level daily max temperature from FortyGuard's Heatmap API.

Usage:
    python fetch_fortyguard.py probe    # one call, dumps the raw shape (do this first)
    python fetch_fortyguard.py          # full season for every geocoded site

Contract used by run.py / score.py (unchanged):
    fetch_site_series(lat, lon, start_date, end_date, cache_name)
        -> [{"date": "YYYY-MM-DD", "tmax_f": float}, ...]

API shape, from https://docs-api.fortyguard.com (2026-08-28):
  * POST https://api.fortyguard.com/v1/heatmap with header {"api-key": KEY}
  * Async: the POST returns {"data": {"activity_id": ...}}; poll
    GET /v1/status/<activity_id> until data.status == "Completed" | "Failed".
  * Body: polygon_aoi (GeoJSON FeatureCollection), date_time {start_date,
    filter_type}, granularity (60|80|100 m), analytic_type (default "tcm" =
    temperature in degrees C per tile).
  * filter_type 3 = single day (00:00-23:59) -- one call per site per day.
  * Historical coverage starts 2019-01-01, so summer 2024 is in range.
  * Result: {"map_data": <GeoJSON tiles>, "stats_data": {...}}.

Verified against live responses on 2026-08-28:
  * Tile properties are {tile_id, average_temperature, min_temperature,
    max_temperature}, all deg C. We take max_temperature — the day's peak,
    which is what NOAA's TMAX is and what the scorer's day-count needs.
    Spot-checked over 2024-06-01..18 against USW00013904: the two track
    within about 2 F, which is the right order of agreement for a real
    location a few miles from the airport.
  * stats_data keys come back lower-case ("temperature_stats", "maximum"),
    not capitalised as the docs show.
  * Over a ~500 m AOI the tiles are near-identical (std dev ~0.0001 C), so
    the spatial signal this project is after lives BETWEEN sites, not within
    one site's box.

CREDIT COST — READ BEFORE ANY LARGE RUN (learned the hard way, 2026-08-28):
A heatmap activity costs ~4,220 credits. The Hackathon plan grants 2,000,000
per cycle — about 474 activities TOTAL — and they do not reset until the end
of the billing cycle. One activity per site per day means a 122-day season
costs 122 per site, so a full 6-site run needs 732 and cannot fit in the
grant. We spent the whole hackathon quota on 4 sites and got 402 Payment
Required for the rest.

Check the balance before starting:

    POST https://api.fortyguard.com/v1/system/fetch-api-key-usage
    headers {"api-key": KEY}, body {"api_key": KEY}

Read credit_summary.cycle_remaining_credits, divide by ~4,220 for the
activities you can still afford, and compare that against
(sites x season days) BEFORE you launch.

If the budget is tight the daily loop is simply the wrong shape:
analytic_type "exceedance" with filter_type 4 returns hours past a threshold
for a whole month in ONE activity — 4 calls per site instead of 122, a ~30x
saving. It reports hours rather than days, so it is not directly comparable
to NOAA's daily TMAX and would need score.py's day-count reworked, but for a
quota-limited run it is the only shape that fits.

Timing: ~25s per activity (3s submit, ~20s processing); days run in a pool
of MAX_WORKERS, roughly 8 min per site. Every response is cached under
data/raw/fortyguard/<slug>/<date>.json and re-runs only call the API for
days not already on disk, so an interrupted run resumes where it stopped and
costs nothing for what it already has.
"""

import datetime
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config
from util import load_json, save_json, slugify

FORTYGUARD_BASE_URL = "https://api.fortyguard.com/v1"
HEATMAP_URL = f"{FORTYGUARD_BASE_URL}/heatmap"
STATUS_URL = f"{FORTYGUARD_BASE_URL}/status"
USAGE_URL = f"{FORTYGUARD_BASE_URL}/system/fetch-api-key-usage"
FORTYGUARD_API_KEY = os.environ.get("FORTYGUARD_API_KEY")

# Measured 2026-08-28: 1,996,060 credits consumed over 473 heatmap activities.
CREDITS_PER_ACTIVITY = 4220

# Half-width of the box drawn around each site, in degrees (~500 m).
# The basic plan caps a heatmap at 10 mi^2; this is ~0.4 mi^2.
SITE_BOX_DEG = 0.0045
# Finest resolution the API offers. Street-level detail is the whole premise.
GRANULARITY = 60

POLL_INTERVAL_S = 3
POLL_MAX_ATTEMPTS = 60
# A single activity takes ~25s wall-clock (3s submit, ~20s processing), so a
# 122-day season is ~50 min per site serially. Days are independent, so they
# run in a small pool; keep this modest, the quota is shared and 429s cost
# more time than they save.
MAX_WORKERS = 6
RETRY_ON_429_S = 30


def _require_key():
    if not FORTYGUARD_API_KEY:
        raise RuntimeError(
            "FORTYGUARD_API_KEY is not set. Put it in .env — get one at "
            "https://dashboard.fortyguard.com."
        )
    return {"api-key": FORTYGUARD_API_KEY}


def credit_status():
    """(remaining_credits, reset_date) for the current key.

    The usage endpoint wants the key in the BODY as well as the header, and
    only answers to POST — a GET returns 405.
    """
    headers = _require_key()
    resp = requests.post(
        USAGE_URL, headers=headers, json={"api_key": FORTYGUARD_API_KEY}, timeout=45
    )
    resp.raise_for_status()
    payload = resp.json()
    summary = payload.get("credit_summary") or {}
    plan = payload.get("plan_details") or {}
    return summary.get("cycle_remaining_credits"), plan.get("credits_reset_date")


def check_budget(planned_activities):
    """Refuse to start a run the grant cannot cover.

    This exists because the first full run silently overran the hackathon
    grant and died on 402s two sites from the end, having spent everything.
    A run that cannot finish is worse than one that never starts: the credits
    are gone either way, but a partial run also leaves gaps that look like
    real data unless something downstream catches them.
    """
    if not planned_activities:
        print("[fortyguard] nothing to fetch — every day already cached")
        return True

    cost = planned_activities * CREDITS_PER_ACTIVITY
    try:
        remaining, reset = credit_status()
    except Exception as exc:
        print(f"[fortyguard] WARNING: could not read credit balance ({exc}) — continuing blind")
        return True
    if remaining is None:
        print("[fortyguard] WARNING: usage endpoint returned no balance — continuing blind")
        return True

    affordable = remaining // CREDITS_PER_ACTIVITY
    print(
        f"[fortyguard] budget: {planned_activities} activities needed "
        f"(~{cost:,} credits), {remaining:,} available (~{affordable} activities), "
        f"resets {reset}"
    )
    if cost > remaining:
        raise RuntimeError(
            f"Not enough credits: need ~{cost:,} for {planned_activities} activities, "
            f"have {remaining:,} (~{affordable}). Credits reset {reset}. Either fetch "
            f"fewer sites/days, or switch to the exceedance call shape described in "
            f"this module's docstring (~30x cheaper)."
        )
    return True


def planned_activity_count(sites, start_date, end_date):
    """How many days across all sites are not already cached on disk."""
    dates = list(_season_dates(start_date, end_date))
    total = 0
    for site in sites:
        day_dir = os.path.join(config.RAW_DIR, "fortyguard", slugify(site["addr"]))
        total += sum(1 for d in dates if not os.path.exists(os.path.join(day_dir, f"{d}.json")))
    return total


def site_polygon(lat, lon, box=SITE_BOX_DEG):
    """A small square AOI centred on the site, as a GeoJSON FeatureCollection."""
    ring = [
        [lon - box, lat - box],
        [lon + box, lat - box],
        [lon + box, lat + box],
        [lon - box, lat + box],
        [lon - box, lat - box],
    ]
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        ],
    }


def build_request(lat, lon, date):
    """Body for a single-day temperature heatmap over one site."""
    return {
        "polygon_aoi": site_polygon(lat, lon),
        "date_time": {"start_date": date, "filter_type": 3},
        "granularity": GRANULARITY,
        "analytic_type": "tcm",
    }


def submit_and_wait(body, headers):
    resp = requests.post(HEATMAP_URL, json=body, headers=headers, timeout=60)
    if resp.status_code == 429:
        time.sleep(RETRY_ON_429_S)
        resp = requests.post(HEATMAP_URL, json=body, headers=headers, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    activity_id = (payload.get("data") or {}).get("activity_id")
    if not activity_id:
        raise RuntimeError(f"No activity_id in heatmap response: {payload}")

    for _ in range(POLL_MAX_ATTEMPTS):
        time.sleep(POLL_INTERVAL_S)
        status_resp = requests.get(f"{STATUS_URL}/{activity_id}", headers=headers, timeout=60)
        status_resp.raise_for_status()
        data = status_resp.json().get("data") or {}
        status = data.get("status")
        if status == "Completed":
            return data.get("result") or {}
        if status == "Failed":
            raise RuntimeError(f"Activity {activity_id} failed: {data}")
    raise TimeoutError(f"Activity {activity_id} still running after {POLL_MAX_ATTEMPTS} polls")


# Confirmed against live responses 2026-08-28: each tile in map_data carries
# {tile_id, average_temperature, min_temperature, max_temperature} in deg C.
# max_temperature is the day's peak, which is the direct analogue of NOAA's
# TMAX and the number the scorer's day-count needs — spot-checked against
# USW00013904 over 2024-06-01..18 and it tracks within about 2 F.
TEMP_KEYS = ("max_temperature", "temperature", "value", "tcm", "temp")


def extract_site_temp_c(result, lat, lon):
    """Pull the site's daily peak temperature (deg C) out of a heatmap result.

    Prefers the tile whose centroid is nearest the site; falls back to the
    AOI-wide maximum in stats_data. Over a ~500 m box the tiles are near
    enough identical that the two agree, but nearest-tile is the honest read.
    """
    map_data = result.get("map_data") or {}
    features = map_data.get("features") or []

    best, best_dist = None, None
    for feat in features:
        props = feat.get("properties") or {}
        temp = next((props[k] for k in TEMP_KEYS if isinstance(props.get(k), (int, float))), None)
        if temp is None:
            continue
        coords = ((feat.get("geometry") or {}).get("coordinates") or [[]])[0]
        if not coords:
            continue
        cy = sum(p[1] for p in coords) / len(coords)
        cx = sum(p[0] for p in coords) / len(coords)
        dist = (cy - lat) ** 2 + (cx - lon) ** 2
        if best_dist is None or dist < best_dist:
            best, best_dist = float(temp), dist
    if best is not None:
        return best

    # Live responses use lower-case keys; the docs show them capitalised.
    stats = result.get("stats_data") or {}
    stats = stats.get("temperature_stats") or stats.get("Temperature_stats") or {}
    for key in ("maximum", "Maximum", "mean", "Mean"):
        if isinstance(stats.get(key), (int, float)):
            return float(stats[key])
    return None


def c_to_f(celsius):
    return round(celsius * 9 / 5 + 32, 1)


def _season_dates(start_date, end_date):
    d = datetime.date.fromisoformat(start_date)
    end = datetime.date.fromisoformat(end_date)
    while d <= end:
        yield d.isoformat()
        d += datetime.timedelta(days=1)


def _fetch_day(lat, lon, date, day_dir, headers):
    """Return (date, tmax_f) for one site-day, using the on-disk cache first."""
    day_path = os.path.join(day_dir, f"{date}.json")
    if os.path.exists(day_path):
        result = load_json(day_path)
    else:
        result = submit_and_wait(build_request(lat, lon, date), headers)
        save_json(day_path, result)

    temp_c = extract_site_temp_c(result, lat, lon)
    if temp_c is None:
        raise RuntimeError("no temperature in result — re-run `probe` and check TEMP_KEYS")
    return date, c_to_f(temp_c)


def fetch_site_series(lat, lon, start_date, end_date, cache_name):
    headers = _require_key()
    day_dir = os.path.join(config.RAW_DIR, "fortyguard", cache_name)
    os.makedirs(day_dir, exist_ok=True)
    dates = list(_season_dates(start_date, end_date))

    by_date, failures = {}, 0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(_fetch_day, lat, lon, d, day_dir, headers): d for d in dates
        }
        for done in as_completed(futures):
            try:
                date, tmax_f = done.result()
                by_date[date] = tmax_f
            except Exception as exc:
                print(f"[fortyguard] {cache_name} {futures[done]}: {exc}")
                failures += 1

    # Sort by date rather than completion order; the scorer keys off date, but
    # a chronological file is far easier to eyeball.
    series = [{"date": d, "tmax_f": by_date[d]} for d in dates if d in by_date]

    out_path = os.path.join(config.RAW_DIR, f"fortyguard_{cache_name}.json")
    save_json(out_path, series)
    print(f"[fortyguard] {cache_name}: {len(series)} days ({failures} failed) -> {out_path}")
    return series


def probe():
    """One call against the first geocoded site, dumping the raw result shape."""
    headers = _require_key()
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    site = sites[0]
    date = config.SEASON_START
    print(f"[probe] {site['addr']} @ {site['lat']},{site['lon']} on {date}")

    result = submit_and_wait(build_request(site["lat"], site["lon"], date), headers)
    out_path = os.path.join(config.RAW_DIR, "fortyguard_probe.json")
    save_json(out_path, result)
    print(f"[probe] raw result -> {out_path}")

    print(f"[probe] top-level keys: {sorted(result.keys())}")
    features = (result.get("map_data") or {}).get("features") or []
    print(f"[probe] map_data features: {len(features)}")
    if features:
        print(f"[probe] first tile properties: {json.dumps(features[0].get('properties'), indent=2)}")
    print(f"[probe] stats_data: {json.dumps(result.get('stats_data'), indent=2)[:800]}")

    temp_c = extract_site_temp_c(result, site["lat"], site["lon"])
    if temp_c is None:
        print("[probe] NO TEMPERATURE FOUND — add the right key to TEMP_KEYS above.")
    else:
        print(f"[probe] extracted {temp_c} C = {c_to_f(temp_c)} F")
        print("[probe] sanity-check that against the NOAA station's TMAX for the same day;")
        print("[probe] a plausible street reading is within a few degrees, usually above.")


def main():
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    check_budget(planned_activity_count(sites, config.SEASON_START, config.SEASON_END))
    for site in sites:
        fetch_site_series(
            site["lat"], site["lon"], config.SEASON_START, config.SEASON_END, slugify(site["addr"])
        )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "probe":
        probe()
    else:
        main()
