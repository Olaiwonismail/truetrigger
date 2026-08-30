"""Compute basis risk per site and write the single results.json contract.

Usage: python score.py
Reads:  data/raw/noaa_station.json
        data/raw/geocoded_sites.json
        data/raw/fortyguard_<slug>.json   (one per site, slug = slugify(addr))
Writes: data/processed/results.json

Formulas match PROJECT.md Section 5 exactly.
"""

import datetime
import math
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
    # A fetch that failed every day still writes an empty series. Scoring that
    # as zero qualifying days is indistinguishable from a real site that never
    # got hot, which would quietly put fabricated rows in results.json — so an
    # empty series counts as missing, not as data.
    if not rows:
        return None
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


def bbox_position(lat, lon):
    """Normalised (x, y) inside the city BBOX, for the dashboard's map panel."""
    bbox = config.BBOX
    x = clamp((lon - bbox["lon_min"]) / (bbox["lon_max"] - bbox["lon_min"]), 0.08, 0.92)
    y = clamp((bbox["lat_max"] - lat) / (bbox["lat_max"] - bbox["lat_min"]), 0.08, 0.92)
    return round(x, 3), round(y, 3)


def corrected_trigger(station_values, site_days):
    """Lowest integer trigger at which the station's day-count matches the site's.

    Count-matching, not mean-shifting. Deriving the correction from the mean
    offset (T - offset) badly understates it when the two are close: in Austin
    the mean site-station difference was a few tenths of a degree, yet the
    qualifying-day counts differed by most of their own size, because a
    threshold sitting on the steep part of the distribution amplifies a
    near-zero mean into a large count gap. The honest question is "at what
    threshold would the station report the number of days the site actually
    saw", which is a quantile match, not a shift.

    Direction-neutral by construction. Where the station over-reports this
    returns a trigger above the current one (raise it until the station stops
    firing more often than the site); where it under-reports, one below it.
    Integer degrees because that is how a policy trigger is written.
    """
    if not station_values:
        return None
    lo = int(math.floor(min(station_values))) - 1
    hi = int(math.ceil(max(station_values))) + 1
    for t in range(lo, hi + 1):
        if sum(1 for v in station_values if v >= t) <= site_days:
            return t
    return hi


def score_site(site, station_by_date, site_by_date, dates, station_values):
    # Both counts must come from the same days. Scoring a site that is missing
    # part of the season against a station scored over the whole of it makes
    # the site look cooler purely because it was measured less, which biases
    # `gap` negative — in the same direction as the finding, so it would
    # manufacture support for the conclusion rather than test it.
    common = [d for d in dates if d in site_by_date and d in station_by_date]
    station_days = sum(1 for d in common if station_by_date[d] >= config.THRESHOLD_F)
    site_days = sum(1 for d in common if site_by_date[d] >= config.THRESHOLD_F)

    # Signed, because station-vs-site mismeasurement is inherently
    # two-directional and max(0, ...) can only see one of them. Positive means
    # the station under-reports and a contractor is denied a payout the site
    # earned; negative means it over-reports and the risk carrier is pricing
    # off a station hotter than the sites it insures.
    gap = site_days - station_days
    # Normalised against whichever side is the reference for that direction,
    # which keeps the figure inside +/-100% and readable as a share.
    #
    # Dividing by site_days unconditionally (the original) blows up in the
    # over-reporting direction, because that denominator is small exactly when
    # the station over-reports: a coastal LA site with 1 qualifying day and a
    # gap of -5 rendered as -500%, and Austin's coolest site as -267%. Those
    # are not percentages of anything a reader can name.
    #
    #   station_under (gap > 0): share of the days the SITE earned that the
    #                            station failed to report  -> gap / site_days
    #   station_over  (gap < 0): share of the days the STATION reported that
    #                            the site never had        -> gap / station_days
    denom = site_days if gap > 0 else station_days
    risk = round(gap / denom * 100) if denom else None
    if gap > 0:
        direction = "station_under"
    elif gap < 0:
        direction = "station_over"
    else:
        direction = "match"

    diffs = [site_by_date[d] - station_by_date[d] for d in common]
    offset = round(sum(diffs) / len(diffs), 1) if diffs else 0.0
    # Match the trigger against the same days too, for the same reason.
    fix = corrected_trigger([station_by_date[d] for d in common], site_days)
    crossed = site_days >= config.MIN_DAYS

    x, y = bbox_position(site["lat"], site["lon"])

    return {
        "addr": site["addr"],
        "type": site.get("type", "Construction permit"),
        "station": station_days,
        "site": site_days,
        "gap": gap,
        "direction": direction,
        "risk": risk,
        "offset": offset,
        "fix": fix,
        "crossed": crossed,
        # station/site/gap above are scored over `days_covered` days, not
        # necessarily the whole season — check this before quoting a row.
        "days_covered": len(common),
        "zone": site.get("zone"),
        "lat": site["lat"],
        "lon": site["lon"],
        "x": x,
        "y": y,
    }


def main():
    station_by_date = load_station_days()
    sites = load_json(os.path.join(config.RAW_DIR, "geocoded_sites.json"))
    dates = season_dates()

    station_values = [station_by_date[d] for d in dates if d in station_by_date]
    station_days = sum(1 for d in dates if station_by_date.get(d, -999) >= config.THRESHOLD_F)
    station_fired = station_days >= config.MIN_DAYS

    scored, missing, partial = [], [], []
    for site in sites:
        site_by_date = load_site_series(slugify(site["addr"]))
        if site_by_date is None:
            missing.append(site["addr"])
            continue
        row = score_site(site, station_by_date, site_by_date, dates, station_values)
        if row["days_covered"] < len(dates):
            partial.append(f"{site['addr']} ({row['days_covered']}/{len(dates)})")
        scored.append(row)

    if missing:
        print(f"[score] WARNING: no FortyGuard data for {len(missing)} site(s), skipped: {missing}")
    if partial:
        # A short series understates the site's day count against a station
        # scored over the full season, which biases `gap` negative.
        print(f"[score] WARNING: incomplete season for {len(partial)} site(s): {partial}")
    if not scored:
        raise RuntimeError("No sites scored -- nothing to write. Run fetch_fortyguard.py first.")

    sites_crossed = sum(1 for s in scored if s["crossed"])
    avg_offset = round(sum(s["offset"] for s in scored) / len(scored), 1)
    sites_station_over = sum(1 for s in scored if s["direction"] == "station_over")
    sites_station_under = sum(1 for s in scored if s["direction"] == "station_under")

    results = {
        "summary": {
            "city": config.CITY,
            "state": config.STATE,
            "season": config.SEASON_LABEL,
            "station_name": config.STATION_NAME,
            "station_id": config.STATION_ID,
            # Real position of the station inside the BBOX. The map panel used
            # to pin the station at dead centre, which was already approximate
            # for Austin and would be badly wrong for a city whose station sits
            # off-centre in the study area.
            "station_x": bbox_position(config.STATION_LAT, config.STATION_LON)[0],
            "station_y": bbox_position(config.STATION_LAT, config.STATION_LON)[1],
            "threshold_f": config.THRESHOLD_F,
            "min_days": config.MIN_DAYS,
            "station_days": station_days,
            "station_fired": station_fired,
            "sites_total": len(scored),
            "sites_crossed": sites_crossed,
            "sites_station_over": sites_station_over,
            "sites_station_under": sites_station_under,
            "sites_missing_data": len(missing),
            "avg_offset_f": avg_offset,
            "payout_usd": config.PAYOUT_USD,
            "generated_at": datetime.date.today().isoformat(),
            # The dashboard shows a caution badge when this is true. Anything
            # this scorer writes came from a real pipeline run, so it is false;
            # only the hand-written placeholder in web/results.json sets it.
            "placeholder": False,
            "data_note": config.DATA_NOTE,
            "scope_note": config.SCOPE_NOTE,
            "caveat": config.CAVEAT,
            # Sites with zero qualifying days can't produce a station/site
            # ratio. The dashboard has to report them separately rather than
            # dropping them, since a site the station says is hot and the
            # street says never crossed the trigger is the strongest row in
            # the table, not one to omit for being awkward to divide by.
            "sites_zero_days": sum(1 for s in scored if s["site"] == 0),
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
    print(
        f"[score] direction: station over-reports at {sites_station_over} site(s), "
        f"under-reports at {sites_station_under}"
    )


if __name__ == "__main__":
    main()
