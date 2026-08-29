"""Pull real, recent construction permits from the City of Austin's permits GIS.

Usage: python fetch_permits.py
Writes: data/raw/permits_raw.json      (full API response, for caching/audit)
        data/raw/permits_selected.json (3-6 clean picks, with coordinates)

Source note (2026-08-28): this originally targeted the Socrata dataset
3syk-w9eu, but data.austintexas.gov returns a hard 403 to every non-browser
client we can reach it from (plain requests, curl, browser UA, datacenter and
residential IPs alike, on the resource/, api/views/ and api/v3/ paths). The
same permit records are served by Austin's own ArcGIS instance at
maps.austintexas.gov, which is open, has richer fields, and -- crucially --
carries point geometry, so most sites never need the Census geocoder at all.

Each selected site is {"addr", "type", "lat", "lon", "permit_number",
"valuation", "issue_date"}. geocode.py passes lat/lon straight through when
present, so the downstream contract is unchanged.
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

# Work types that put a crew outdoors on a real site for a season, as opposed
# to same-day interior or like-for-like replacement work.
WORK_TYPES = ("New", "Addition", "Addition and Remodel", "Shell")
MIN_VALUATION = 250_000

# Sites clustered on one block would all read the same street temperature and
# make a boring map. Keep picks at least this far apart (degrees, ~1.7 km).
MIN_SEPARATION_DEG = 0.015


def fetch_raw(limit=200):
    bbox = config.BBOX
    work_types = ", ".join(f"'{w}'" for w in WORK_TYPES)
    params = {
        "where": (
            f"STATUS='Active' AND WORK_TYPE IN ({work_types}) "
            f"AND TOTAL_JOB_VALUATION > {MIN_VALUATION}"
        ),
        "geometry": f"{bbox['lon_min']},{bbox['lat_min']},{bbox['lon_max']},{bbox['lat_max']}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": (
            "PERMIT_NUMBER,PERMIT_LOCATION,WORK_TYPE,SUB_TYPE,"
            "WORK_DESCRIPTION,ISSUE_DATE,TOTAL_JOB_VALUATION"
        ),
        "outSR": 4326,
        "orderByFields": "ISSUE_DATE DESC",
        "resultRecordCount": limit,
        "f": "json",
    }
    resp = requests.get(config.PERMITS_LAYER_URL, params=params, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload:
        raise RuntimeError(f"ArcGIS query failed: {payload['error']}")
    return payload.get("features", [])


def _epoch_ms_to_date(ms):
    if not ms:
        return None
    import datetime

    return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).date().isoformat()


def _far_enough(candidate, chosen):
    return all(
        abs(candidate["lat"] - c["lat"]) > MIN_SEPARATION_DEG
        or abs(candidate["lon"] - c["lon"]) > MIN_SEPARATION_DEG
        for c in chosen
    )


def select_sites(features, n=6):
    if not features:
        return []

    candidates, seen = [], set()
    for feat in features:
        attrs = feat.get("attributes", {})
        geom = feat.get("geometry") or {}
        addr = (attrs.get("PERMIT_LOCATION") or "").strip()
        if not addr or geom.get("x") is None or geom.get("y") is None:
            continue
        if addr in seen:  # the layer carries one row per sub-permit
            continue
        seen.add(addr)
        candidates.append(
            {
                "addr": addr,
                "type": attrs.get("SUB_TYPE") or attrs.get("WORK_TYPE") or "Construction permit",
                "lat": round(geom["y"], 6),
                "lon": round(geom["x"], 6),
                "permit_number": attrs.get("PERMIT_NUMBER"),
                "valuation": attrs.get("TOTAL_JOB_VALUATION"),
                "issue_date": _epoch_ms_to_date(attrs.get("ISSUE_DATE")),
            }
        )

    picks = []
    for c in candidates:
        if _far_enough(c, picks):
            picks.append(c)
        if len(picks) >= n:
            break

    # Spreading is a nice-to-have, not a reason to ship two sites.
    if len(picks) < 3:
        print(f"[fetch_permits] only {len(picks)} spread-out sites — relaxing separation")
        for c in candidates:
            if c not in picks:
                picks.append(c)
            if len(picks) >= n:
                break

    if len(picks) < 3:
        print(
            f"[fetch_permits] WARNING: only found {len(picks)} sites — "
            "lower MIN_VALUATION or widen WORK_TYPES."
        )
    return picks


def main():
    os.makedirs(config.RAW_DIR, exist_ok=True)
    features = fetch_raw()

    raw_path = os.path.join(config.RAW_DIR, "permits_raw.json")
    with open(raw_path, "w") as f:
        json.dump(features, f, indent=2)
    print(f"[fetch_permits] cached {len(features)} permits -> {raw_path}")

    picks = select_sites(features)
    out_path = os.path.join(config.RAW_DIR, "permits_selected.json")
    with open(out_path, "w") as f:
        json.dump(picks, f, indent=2)
    print(f"[fetch_permits] selected {len(picks)} sites -> {out_path}")
    for p in picks:
        val = f"${p['valuation']:,.0f}" if p["valuation"] else "n/a"
        print(f"  - {p['addr']} ({p['type']}, {val}, issued {p['issue_date']})")


if __name__ == "__main__":
    main()
