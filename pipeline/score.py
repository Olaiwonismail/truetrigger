"""Compute basis risk per site and write the single results.json contract.

Usage: python score.py
Reads:  data/raw/noaa_station.json
        data/raw/geocoded_sites.json
        data/raw/fortyguard_<slug>.json   (one per site, slug = slugify(addr))
Writes: data/processed/results.json

Formulas match PROJECT.md Section 5 exactly.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import config
from util import load_json, save_json, slugify


def load_station_days():
    rows = load_json(os.path.join(config.RAW_DIR, "noaa_station.json"))
    tmax_by_date = {}
    for r in rows:
        date = r.get("DATE")
        tmax = r.get("TMAX")
        if date and tmax not in (None, ""):
            tmax_by_date[date] = float(tmax)
    return tmax_by_date


def load_site_series(slug):
    path = os.path.join(config.RAW_DIR, f"fortyguard_{slug}.json")
    if not os.path.exists(path):
        return None
    rows = load_json(path)
    return {r["date"]: float(r["tmax_f"]) for r in rows}


def season_dates():
    start = datetime.date.fromisoformat(config.SEASON_START)
    end = datetime.date.fromisoformat(config.SEASON_END)
    dates = []
    d = start
    while d <= end:
        dates.append(d.isoformat())
        d += datetime.timedelta(days=1)
    return dates


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def score_site(site, station_by_date, site_by_date, dates):
    station_days = sum(1 for d in dates if station_by_date.get(d, -999) >= config.THRESHOLD_F)
    site_days = sum(1 for d in dates if site_by_date.get(d, -999) >= config.THRESHOLD_F)
    missed = max(0, site_days - station_days)
    risk = round(missed / site_days * 100) if site_days else 0

    diffs = [
        site_by_date[d] - station_by_date[d]
        for d in dates
        if d in site_by_date and d in station_by_date
    ]
    offset = round(sum(diffs) / len(diffs), 1) if diffs else 0.0
    fix = round(config.THRESHOLD_F - offset)
    crossed = site_days >= config.MIN_DAYS

    bbox = config.BBOX
    x = clamp((site["lon"] - bbox["lon_min"]) / (bbox["lon_max"] - bbox["lon_min"]), 0.08, 0.92)
    y = clamp((bbox["lat_max"] - site["lat"]) / (bbox["lat_max"] - bbox["lat_min"]), 0.08, 0.92)

    return {
        "addr": site["addr"],
        "type": site.get("type", "Construction permit"),
        "station": station_days,
        "site": site_days,
        "missed": missed,
        "risk": risk,
        "offset": offset,
        "fix": fix,
        "crossed": crossed,
        "x": round(x, 3),
        "y": round(y, 3),
    }


def main():
    station_by_date = load_station_days()
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    dates = season_dates()

    station_days = sum(1 for d in dates if station_by_date.get(d, -999) >= config.THRESHOLD_F)
    station_fired = station_days >= config.MIN_DAYS

    scored, missing = [], []
    for site in sites:
        site_by_date = load_site_series(slugify(site["addr"]))
        if site_by_date is None:
            missing.append(site["addr"])
            continue
        scored.append(score_site(site, station_by_date, site_by_date, dates))

    if missing:
        print(f"[score] WARNING: no FortyGuard cache for {len(missing)} site(s), skipped: {missing}")
    if not scored:
        raise RuntimeError("No sites scored -- nothing to write. Run fetch_fortyguard.py first.")

    sites_crossed = sum(1 for s in scored if s["crossed"])
    avg_offset = round(sum(s["offset"] for s in scored) / len(scored), 1)

    results = {
        "summary": {
            "city": config.CITY,
            "state": config.STATE,
            "season": config.SEASON_LABEL,
            "station_name": config.STATION_NAME,
            "station_id": config.STATION_ID,
            "threshold_f": config.THRESHOLD_F,
            "min_days": config.MIN_DAYS,
            "station_days": station_days,
            "station_fired": station_fired,
            "sites_total": len(scored),
            "sites_crossed": sites_crossed,
            "avg_offset_f": avg_offset,
            "payout_usd": config.PAYOUT_USD,
            "generated_at": datetime.date.today().isoformat(),
            "data_note": (
                "FortyGuard street-level temperature, NOAA GHCN-Daily station "
                "record, City of Austin issued construction permits."
            ),
        },
        "sites": scored,
    }

    os.makedirs(config.PROCESSED_DIR, exist_ok=True)
    out_path = os.path.join(config.PROCESSED_DIR, "results.json")
    save_json(out_path, results)
    print(
        f"[score] wrote {out_path}: {sites_crossed}/{len(scored)} sites crossed, "
        f"station_fired={station_fired} (station_days={station_days}, min_days={config.MIN_DAYS})"
    )


if __name__ == "__main__":
    main()
