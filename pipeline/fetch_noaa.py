"""Pull the official station TMAX series from NOAA NCEI (GHCN-Daily). Tokenless.

Usage: python fetch_noaa.py
Writes: data/raw/noaa_station.json
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

NCEI_URL = "https://www.ncei.noaa.gov/access/services/data/v1"


def fetch_station_tmax():
    params = {
        "dataset": "daily-summaries",
        "stations": config.STATION_ID,
        "dataTypes": "TMAX",
        "startDate": config.SEASON_START,
        "endDate": config.SEASON_END,
        "units": "standard",  # standard = Fahrenheit
        "format": "json",
    }
    resp = requests.get(NCEI_URL, params=params, timeout=30)
    resp.raise_for_status()
    rows = resp.json()
    if not rows:
        raise RuntimeError(
            f"NOAA returned no rows for station {config.STATION_ID} over "
            f"{config.SEASON_START}..{config.SEASON_END}"
        )
    return rows


def main():
    os.makedirs(config.RAW_DIR, exist_ok=True)
    rows = fetch_station_tmax()
    out_path = os.path.join(config.RAW_DIR, "noaa_station.json")
    with open(out_path, "w") as f:
        json.dump(rows, f, indent=2)
    days_with_tmax = sum(1 for r in rows if r.get("TMAX") not in (None, ""))
    print(f"[fetch_noaa] wrote {len(rows)} rows ({days_with_tmax} with TMAX) -> {out_path}")


if __name__ == "__main__":
    main()
