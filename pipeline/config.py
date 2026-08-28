"""City configuration — edit only this block to switch cities.

Mirrors PROJECT.md Section 0. Every other pipeline module imports from here;
nothing else should hardcode a city-specific value.
"""

CITY = "Austin"
STATE = "TX"
SEASON_START = "2024-06-01"
SEASON_END = "2024-09-30"
SEASON_LABEL = "Summer 2024"

# Confirmed valid via NCEI station search 2026-08-28: "AUSTIN BERGSTROM
# INTERNATIONAL AIRPORT, TX US", period of record covers the season window.
STATION_ID = "USW00013904"
STATION_NAME = "Austin-Bergstrom Intl"

THRESHOLD_F = 100
# Placeholder. Once fetch_noaa.py has pulled the real station series, set
# this to a few days above the station's actual qualifying-day count so the
# station lands just below the line and several sites cross it (Section 0).
MIN_DAYS = 45

SOCRATA_DOMAIN = "data.austintexas.gov"
# "Issued Construction Permits" — confirmed present on the portal 2026-08-28
# (https://data.austintexas.gov/Building-and-Development/Issued-Construction-Permits/3syk-w9eu).
# Field names in fetch_permits.py were NOT verified live (the sandbox network
# used to build this got a 403 from Socrata's edge) — sanity-check the
# printed column list on first real run and adjust the candidate lists there
# if needed.
PERMITS_DATASET_ID = "3syk-w9eu"

# lat_min, lat_max, lon_min, lon_max
BBOX = {
    "lat_min": 30.10,
    "lat_max": 30.52,
    "lon_min": -97.95,
    "lon_max": -97.55,
}

RAW_DIR = "data/raw"
PROCESSED_DIR = "data/processed"

# Optional, illustrative only — the scorer has no formula for this (Section 5
# only defines station/site/missed/risk/offset/fix/crossed). Set a real
# figure if a broker/policy gives you one; otherwise leave None and let the
# UI label it illustrative per Section 9.
PAYOUT_USD = None
