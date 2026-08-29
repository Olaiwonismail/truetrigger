"""Geocode street addresses with the US Census Geocoder. Free, no key.

Permits pulled from Austin's permits GIS already carry point geometry, so
this step is now mostly a pass-through: only sites arriving without lat/lon
are sent to the Census geocoder.

Importable (geocode_address) and runnable standalone against a cached
permits file:
    python geocode.py
Reads:  data/raw/permits_selected.json (list of {"addr": ...})
Writes: data/raw/geocoded_sites.json
"""

import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"


def geocode_address(address):
    params = {
        "address": address,
        "benchmark": "Public_AR_Current",
        "format": "json",
    }
    resp = requests.get(CENSUS_URL, params=params, timeout=20)
    resp.raise_for_status()
    matches = resp.json().get("result", {}).get("addressMatches", [])
    if not matches:
        return None
    coords = matches[0]["coordinates"]
    return {"lat": coords["y"], "lon": coords["x"], "matched_address": matches[0].get("matchedAddress")}


def main():
    in_path = os.path.join(config.RAW_DIR, "permits_selected.json")
    with open(in_path) as f:
        permits = json.load(f)

    sites = []
    for p in permits:
        if p.get("lat") is not None and p.get("lon") is not None:
            sites.append(p)
            print(f"[geocode] {p['addr']} -> {p['lat']:.5f}, {p['lon']:.5f} (from permit geometry)")
            continue
        result = geocode_address(p["addr"])
        if result is None:
            print(f"[geocode] DROPPED (no match): {p['addr']}")
            continue
        sites.append({**p, **result})
        print(f"[geocode] {p['addr']} -> {result['lat']:.5f}, {result['lon']:.5f} (Census)")
        time.sleep(0.2)  # be polite to a free, unauthenticated endpoint

    out_path = os.path.join(config.RAW_DIR, "geocoded_sites.json")
    with open(out_path, "w") as f:
        json.dump(sites, f, indent=2)
    print(f"[geocode] wrote {len(sites)} geocoded sites -> {out_path}")


if __name__ == "__main__":
    main()
