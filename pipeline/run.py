"""Run the full pipeline: permits -> geocode -> NOAA -> FortyGuard -> score.

Writes data/processed/results.json. Per PROJECT.md Section 8, a failed live
fetch logs loudly and falls back to whatever is already cached in
data/raw/ rather than aborting the whole run silently.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv

load_dotenv()

import config
import fetch_fortyguard
import fetch_noaa
import fetch_permits
import geocode
import score
from util import load_json, slugify


SITES_PATH = os.path.join(config.RAW_DIR, "geocoded_sites.json")


def run_step(name, fn, cache_path):
    try:
        fn()
    except Exception as exc:
        if os.path.exists(cache_path):
            print(f"[run] LIVE FETCH FAILED for {name}: {exc} -- falling back to cached {cache_path}")
        else:
            print(f"[run] LIVE FETCH FAILED for {name}: {exc} -- no cache available, aborting")
            raise


def _season_day_count():
    start = datetime.date.fromisoformat(config.SEASON_START)
    end = datetime.date.fromisoformat(config.SEASON_END)
    return (end - start).days + 1


def run_fortyguard():
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    expected_days = _season_day_count()

    # Priced before anything is spent. The first full run overran the credit
    # grant and died on 402s with two sites left, so this checks up front
    # rather than discovering the shortfall two hours in. Per Section 8 an
    # unaffordable run skips the live fetch loudly and still scores what is
    # cached, rather than taking the whole pipeline down with it.
    try:
        fetch_fortyguard.check_budget(
            fetch_fortyguard.planned_activity_count(sites, config.SEASON_START, config.SEASON_END)
        )
    except Exception as exc:
        print(f"[run] SKIPPING FortyGuard fetch: {exc}")
        return

    for site in sites:
        slug = slugify(site["addr"])
        cache_path = os.path.join(config.RAW_DIR, f"fortyguard_{slug}.json")
        # Only skip a site whose series is actually complete. An interrupted
        # run leaves a short series behind, and skipping on mere existence
        # would freeze those gaps in permanently. Re-running is cheap: the
        # per-day responses are cached, so only missing days hit the API.
        if os.path.exists(cache_path) and len(load_json(cache_path)) >= expected_days:
            print(f"[run] FortyGuard cache hit for {site['addr']} ({expected_days} days)")
            continue
        try:
            fetch_fortyguard.fetch_site_series(
                site["lat"], site["lon"], config.SEASON_START, config.SEASON_END, slug
            )
        except Exception as exc:
            print(f"[run] FortyGuard fetch failed for {site['addr']}: {exc}")


def main(refresh_sites=False):
    # The site population is PINNED once selected. fetch_permits asks the city
    # for the most recent active permits, and that answer changes daily as new
    # permits are issued -- on 2026-08-29 two sites silently dropped out of the
    # top 6 and were replaced, changing the study population mid-analysis and
    # costing the sample its only site west of -97.75. Re-selecting on every
    # run also makes results.json unreproducible: same code, same season,
    # different sites. So permits/geocode run only to establish the population,
    # and --refresh-sites is the deliberate way to re-draw it.
    if refresh_sites or not os.path.exists(SITES_PATH):
        run_step("permits", fetch_permits.main, os.path.join(config.RAW_DIR, "permits_selected.json"))
        run_step("geocode", geocode.main, SITES_PATH)
    else:
        sites = load_json(SITES_PATH)
        print(
            f"[run] site population pinned: {len(sites)} sites from {SITES_PATH} "
            f"(--refresh-sites re-selects from today's permits and will change them)"
        )
    run_step("noaa", fetch_noaa.main, os.path.join(config.RAW_DIR, "noaa_station.json"))
    run_fortyguard()
    score.main()


if __name__ == "__main__":
    main(refresh_sites="--refresh-sites" in sys.argv)
