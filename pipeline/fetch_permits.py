"""Pull real, recent construction permits for the active city.

Usage: python fetch_permits.py            (TT_CITY selects the city)
Writes: data/raw/<city>/permits_raw.json      (full API response, for audit)
        data/raw/<city>/permits_selected.json (clean picks, with coordinates)

Each selected site is {"addr", "type", "lat", "lon", "permit_number",
"valuation", "issue_date", "zone"}. geocode.py passes lat/lon straight
through when present, so the downstream contract is unchanged. `valuation`
is None for sources that do not publish it, and `zone` is None for sources
that do not stratify.

Two sources, chosen by config.PERMITS_SOURCE:

  austin_arcgis  Austin's own permits GIS. The spec's Socrata dataset
                 (3syk-w9eu) returns a hard 403 to every non-browser client
                 we can reach it from; maps.austintexas.gov serves the same
                 records, open, with richer fields and point geometry.

  la_shovels     LADBS permit records redistributed by Shovels via the Esri
                 Living Atlas. Same story, worse: data.lacity.org 403s the
                 spec's pi9x-tg5x, and so does every other Socrata host from
                 this network (data.cityofnewyork.us, api.us.socrata.com), so
                 it is not an LA-specific block. No citywide ArcGIS mirror of
                 LADBS 2020-present exists — the only official one covers
                 Council Districts 8/9, and the citywide LA Hub layer stops
                 at Feb 2020.
"""

import json
import math
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

# ----------------------------- Austin: ArcGIS -------------------------------

# Work types that put a crew outdoors on a real site for a season, as opposed
# to same-day interior or like-for-like replacement work.
WORK_TYPES = ("New", "Addition", "Addition and Remodel", "Shell")
MIN_VALUATION = 250_000

# Sites clustered on one block would all read the same street temperature and
# make a boring map. Keep picks at least this far apart (degrees, ~1.7 km).
MIN_SEPARATION_DEG = 0.015


def fetch_raw_austin(limit=200):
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


def select_sites_austin(features, n):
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
                "zone": None,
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
    return picks


# ------------------------------- LA: Shovels --------------------------------

# LADBS permit types that mean an open, outdoor construction site, best first.
# Ranked because Bldg-new is rare (11 active citywide at time of writing) and
# Bldg-alter/repair is abundant, so an unranked pick would be all alter/repair.
LA_TYPE_PRIORITY = ("bldg-new", "bldg-addition", "grading", "bldg-alter/repair")

# JOB_VALUE, FEES and building area are 100% empty on the LA-city rows, so
# Austin's ">$250k" scale filter has no equivalent and the free-text
# description is the only signal of job scale left.
#
# Both lists rank on job substance only. They were written after looking at
# the permit descriptions and before any FortyGuard data was pulled for any
# LA site, so they cannot be selecting on the temperature outcome. Neither
# excludes: a zone with nothing but small jobs still yields its best one.
LA_TRIVIAL_PHRASES = (
    "patio cover", "trellis", "carport", "reroof", "re-roof", "solar",
    "water heater", "panel upgrade", "panel enclosure", "enclosure",
    "canopy", "awning", "window", "fence", "retaining wall", "guardrail",
    "swimming pool", "spa", "ev charger", "changeout", "change out", "sign",
)

# Marks a job big enough to keep a crew on site, which is the population the
# policy is about.
LA_SUBSTANTIAL_PHRASES = (
    "sq ft", "s.f.", "sq. ft", "square feet", "square foot",
    "story", "stories", "dwelling unit", "new construction",
    "adu", "apartment", "units", "commercial", "excavation", "shoring",
)


def _mi(lat1, lon1, lat2, lon2):
    return math.hypot((lat1 - lat2) * 69.0, (lon1 - lon2) * 57.0)


def _get_with_retry(url, params, timeout=120, attempts=4):
    """The Living Atlas host resets connections part-way through a long page
    walk often enough that one reset should not cost the whole 15k-row pull."""
    import time

    for attempt in range(attempts):
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            if attempt == attempts - 1:
                raise
            wait = 3 * (attempt + 1)
            print(f"[fetch_permits] {type(exc).__name__} — retrying in {wait}s")
            time.sleep(wait)


def fetch_raw_la():
    """Every active permit inside the BBOX, paged out of the Living Atlas layer."""
    bbox = config.BBOX
    feats, offset = [], 0
    while True:
        params = {
            "where": "STATUS='active'",
            "geometry": f"{bbox['lon_min']},{bbox['lat_min']},{bbox['lon_max']},{bbox['lat_max']}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": 4326,
            "outSR": 4326,
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": (
                "PERMIT_NUMBER,STATUS,TYPE,SUBTYPE,DESCRIPTION,STREET_NO,STREET,"
                "CITY,ISSUE_DATE,JOB_VALUE,PROPERTY_TYPE"
            ),
            "resultOffset": offset,
            "resultRecordCount": 1000,
            "f": "json",
        }
        payload = _get_with_retry(config.PERMITS_LAYER_URL, params).json()
        if "error" in payload:
            raise RuntimeError(f"ArcGIS query failed: {payload['error']}")
        batch = payload.get("features", [])
        feats.extend(batch)
        if not batch or not payload.get("exceededTransferLimit"):
            break
        offset += len(batch)
    return feats


def _la_candidates(features):
    out, seen = [], set()
    for feat in features:
        attrs = feat.get("attributes", {})
        geom = feat.get("geometry") or {}
        if geom.get("x") is None or geom.get("y") is None:
            continue
        # The layer aggregates many jurisdictions with incompatible permit
        # vocabularies (El Segundo's rows carry no type, date or description
        # at all). Restrict to City of LA, which is the LADBS taxonomy.
        if (attrs.get("CITY") or "").strip().upper() != "LOS ANGELES":
            continue
        ptype = (attrs.get("TYPE") or "").strip().lower()
        if ptype not in LA_TYPE_PRIORITY:
            continue
        if not attrs.get("ISSUE_DATE"):
            continue
        num, street = attrs.get("STREET_NO"), (attrs.get("STREET") or "").strip()
        if not num or not street:
            continue
        addr = f"{num} {street}".title()
        if addr in seen:
            continue
        seen.add(addr)
        desc = (attrs.get("DESCRIPTION") or "").lower()
        out.append(
            {
                "addr": addr,
                "type": (attrs.get("TYPE") or "Construction permit").strip(),
                "lat": round(geom["y"], 6),
                "lon": round(geom["x"], 6),
                "permit_number": attrs.get("PERMIT_NUMBER"),
                # Published as an empty string on every LA-city row; kept in
                # the contract so the downstream shape matches Austin's.
                "valuation": None,
                "issue_date": attrs.get("ISSUE_DATE"),
                "description": (attrs.get("DESCRIPTION") or "").strip(),
                "_prio": LA_TYPE_PRIORITY.index(ptype),
                "_trivial": any(p in desc for p in LA_TRIVIAL_PHRASES),
                "_slight": not any(p in desc for p in LA_SUBSTANTIAL_PHRASES),
            }
        )
    return out


def select_sites_la(features, n):
    """One site per thermal zone, nearest-to-centroid within a radius.

    Austin took "the N most recent active permits, spread a bit", and that
    convenience sample landed entirely in the eastern third of the metro —
    the README had to scope the whole finding to north/central/east Austin.
    LA's premise IS the coast-to-Valley gradient, so leaving the spread to
    chance risks four sites in one thermal regime and a study that cannot
    answer its own question.

    Zone centroids are fixed in the city config on geography alone and were
    chosen before any temperature data was pulled, so this stratifies the
    sample without selecting on the outcome.
    """
    candidates = _la_candidates(features)
    if not candidates:
        return []

    picks = []
    for zone, (zlat, zlon) in config.ZONES.items():
        near = [
            c for c in candidates
            if _mi(c["lat"], c["lon"], zlat, zlon) <= config.ZONE_RADIUS_MI
            and all(c["addr"] != p["addr"] for p in picks)
        ]
        if not near:
            print(
                f"[fetch_permits] WARNING: no active permit within "
                f"{config.ZONE_RADIUS_MI} mi of zone {zone} — zone dropped"
            )
            continue
        # Substantial work first, then permit type, then closest to centroid.
        near.sort(
            key=lambda c: (
                c["_trivial"],
                c["_slight"],
                c["_prio"],
                _mi(c["lat"], c["lon"], zlat, zlon),
            )
        )
        best = {k: v for k, v in near[0].items() if not k.startswith("_")}
        best["zone"] = zone
        picks.append(best)
        if len(picks) >= n:
            break
    return picks


# --------------------------------- driver -----------------------------------

SOURCES = {
    "austin_arcgis": (fetch_raw_austin, select_sites_austin),
    "la_shovels": (fetch_raw_la, select_sites_la),
}


def main():
    os.makedirs(config.RAW_DIR, exist_ok=True)
    try:
        fetch_raw, select_sites = SOURCES[config.PERMITS_SOURCE]
    except KeyError:
        raise SystemExit(
            f"Unknown PERMITS_SOURCE {config.PERMITS_SOURCE!r} for city "
            f"{config.CITY}. Known: {', '.join(SOURCES)}"
        )

    raw_path = os.path.join(config.RAW_DIR, "permits_raw.json")
    try:
        features = fetch_raw()
        with open(raw_path, "w") as f:
            json.dump(features, f, indent=2)
        print(f"[fetch_permits] cached {len(features)} permits -> {raw_path}")
    except Exception as exc:
        # Same rule as the rest of the pipeline (spec Section 8): a failed
        # live call falls back to cache loudly rather than aborting.
        if not os.path.exists(raw_path):
            raise
        with open(raw_path) as f:
            features = json.load(f)
        print(
            f"[fetch_permits] LIVE FETCH FAILED ({exc}) — re-selecting from "
            f"{len(features)} cached permits in {raw_path}"
        )

    picks = select_sites(features, config.SITE_COUNT)
    out_path = os.path.join(config.RAW_DIR, "permits_selected.json")
    with open(out_path, "w") as f:
        json.dump(picks, f, indent=2)
    print(f"[fetch_permits] selected {len(picks)} sites -> {out_path}")
    for p in picks:
        val = f"${p['valuation']:,.0f}" if p.get("valuation") else "valuation n/p"
        zone = f"[{p['zone']}] " if p.get("zone") else ""
        print(f"  - {zone}{p['addr']} ({p['type']}, {val}, issued {p['issue_date']})")

    if len(picks) < 3:
        print(
            f"[fetch_permits] WARNING: only found {len(picks)} sites — "
            "widen the filters or the zone radius."
        )


if __name__ == "__main__":
    main()
