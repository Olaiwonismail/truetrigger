"""Austin, TX — the original study. Values unchanged from the single-city config."""

CITY = "Austin"
STATE = "TX"
SEASON_START = "2024-06-01"
SEASON_END = "2024-09-30"
SEASON_LABEL = "Summer 2024"

# Confirmed valid via NCEI station search 2026-08-28: "AUSTIN BERGSTROM
# INTERNATIONAL AIRPORT, TX US", period of record covers the season window.
STATION_ID = "USW00013904"
STATION_NAME = "Austin-Bergstrom Intl"
STATION_LAT = 30.1830
STATION_LON = -97.6799

THRESHOLD_F = 100
# Tuned 2026-08-28 against the real station series (122/122 days present):
# Austin-Bergstrom hit >=100F on exactly 11 days of summer 2024. MIN_DAYS=14
# leaves the station 3 days short of firing, while any site running even +1F
# hotter clears it (+1F -> 23 qualifying days, +2F -> 35). The station sits on
# a steep part of the distribution, which is the whole demo: a couple of
# degrees of siting error swings the payout.
MIN_DAYS = 14

# Austin's Socrata portal (dataset 3syk-w9eu) returns a hard 403 to every
# non-browser client, so permits come from the city's own ArcGIS instead —
# same records, richer fields, and it carries point geometry. Layer 0 is
# "Building Permits"; see fetch_permits.py for the query.
PERMITS_SOURCE = "austin_arcgis"
PERMITS_LAYER_URL = (
    "https://maps.austintexas.gov/arcgis/rest/services/Shared/Permits/MapServer/0/query"
)

# lat_min, lat_max, lon_min, lon_max
BBOX = {
    "lat_min": 30.10,
    "lat_max": 30.52,
    "lon_min": -97.95,
    "lon_max": -97.55,
}

SITE_COUNT = 6

DATA_NOTE = (
    "FortyGuard Heatmap API (street-level daily max, 60 m tiles), "
    "NOAA GHCN-Daily station record, City of Austin issued construction permits."
)

SCOPE_NOTE = (
    "All sites fall in lon -97.73 to -97.61, the eastern third of the study area; "
    "Austin's western hills are not represented, so the claim is scoped to "
    "north/central/east Austin rather than the metro as a whole. Sites were taken "
    "as the most recent active permits above the valuation floor, which is a "
    "convenience sample, not a stratified one."
)

# Optional, illustrative only — the scorer has no formula for this (Section 5
# only defines station/site/missed/risk/offset/fix/crossed). Set a real
# figure if a broker/policy gives you one; otherwise leave None and let the
# UI label it illustrative per Section 9.
PAYOUT_USD = None
