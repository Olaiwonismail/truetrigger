"""Pull street-level daily max 2m air temperature from FortyGuard's Temperature API.

BLOCKED as of 2026-08-28: this needs a hackathon API key and the real
endpoint/params, neither of which are public (fortyguard.com/hackathon26 has
no public API reference; the dev docs sit behind https://dashboard.fortyguard.com
login). This is PROJECT.md's Section 7 step 1 — the gating unknown. Get the
key, log into the dashboard, find the historical-temperature endpoint for a
lat/lon + date range, then fill in FORTYGUARD_BASE_URL and build_request()
below before this will run.

Once wired up, this module's contract (used by run.py) should stay:
    fetch_site_series(lat, lon, start_date, end_date) -> list of
        {"date": "YYYY-MM-DD", "tmax_f": float}
    over the season window, daily-max aggregated from hourly if needed,
    normalized to Fahrenheit, one call per site, each raw response cached to
    data/raw/fortyguard_<slug>.json.
"""

import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

FORTYGUARD_BASE_URL = None  # TODO: fill in once confirmed from the dashboard docs
FORTYGUARD_API_KEY = os.environ.get("FORTYGUARD_API_KEY")


def build_request(lat, lon, start_date, end_date):
    raise NotImplementedError(
        "FortyGuard endpoint not yet confirmed. See the module docstring: "
        "get API access at https://dashboard.fortyguard.com, read the "
        "historical-temperature endpoint docs, then implement this."
    )


def fetch_site_series(lat, lon, start_date, end_date, cache_name):
    if not FORTYGUARD_API_KEY:
        raise RuntimeError(
            "FORTYGUARD_API_KEY is not set (.env). Cannot fetch site temperatures "
            "without it — see pipeline/fetch_fortyguard.py for what's still needed."
        )
    url, params, headers = build_request(lat, lon, start_date, end_date)
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    os.makedirs(config.RAW_DIR, exist_ok=True)
    cache_path = os.path.join(config.RAW_DIR, f"fortyguard_{cache_name}.json")
    with open(cache_path, "w") as f:
        import json

        json.dump(payload, f, indent=2)

    # TODO: normalize `payload` into [{"date": ..., "tmax_f": ...}, ...] once
    # the real response shape is known (aggregate hourly -> daily max if needed).
    raise NotImplementedError("Normalize FortyGuard's response shape once confirmed.")


if __name__ == "__main__":
    print(
        "fetch_fortyguard.py is not runnable yet — see the module docstring "
        "for the one blocking step (Section 7, step 1 of PROJECT.md)."
    )
