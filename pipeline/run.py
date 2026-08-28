"""Run the full pipeline: permits -> geocode -> NOAA -> FortyGuard -> score.

Writes data/processed/results.json. Per PROJECT.md Section 8, a failed live
fetch logs loudly and falls back to whatever is already cached in
data/raw/ rather than aborting the whole run silently.
"""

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


def run_step(name, fn, cache_path):
    try:
        fn()
    except Exception as exc:
        if os.path.exists(cache_path):
            print(f"[run] LIVE FETCH FAILED for {name}: {exc} -- falling back to cached {cache_path}")
        else:
            print(f"[run] LIVE FETCH FAILED for {name}: {exc} -- no cache available, aborting")
            raise


def run_fortyguard():
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    for site in sites:
        slug = slugify(site["addr"])
        cache_path = os.path.join(config.RAW_DIR, f"fortyguard_{slug}.json")
        if os.path.exists(cache_path):
            print(f"[run] FortyGuard cache hit for {site['addr']}")
            continue
        try:
            fetch_fortyguard.fetch_site_series(
                site["lat"], site["lon"], config.SEASON_START, config.SEASON_END, slug
            )
        except Exception as exc:
            print(f"[run] FortyGuard fetch failed for {site['addr']}: {exc}")


def main():
    run_step("permits", fetch_permits.main, os.path.join(config.RAW_DIR, "permits_selected.json"))
    run_step("geocode", geocode.main, os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    run_step("noaa", fetch_noaa.main, os.path.join(config.RAW_DIR, "noaa_station.json"))
    run_fortyguard()
    score.main()


if __name__ == "__main__":
    main()
