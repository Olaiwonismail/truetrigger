"""Active-city configuration.

Loads exactly one module from `cities/` and re-exports its constants flat, so
every other pipeline module keeps doing `import config` and reading
`config.THRESHOLD_F` as before. To switch cities, set TT_CITY:

    TT_CITY=la python pipeline/run.py
    python pipeline/run.py                # defaults to austin

Raw caches and processed output are namespaced per city — data/raw/<slug>/
and data/processed/<slug>/results.json. That namespacing is the reason this
indirection exists at all: the pipeline used to write both to a single shared
path, so running a second city would have overwritten the first city's
results.json and, worse, collided with its FortyGuard day-cache, which
represents real spent credits and is not cheaply regenerable.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from cities import available, load_city

CITY_SLUG = os.environ.get("TT_CITY", "austin").strip().lower()
_city = load_city(CITY_SLUG)

CITY = _city.CITY
STATE = _city.STATE
SEASON_START = _city.SEASON_START
SEASON_END = _city.SEASON_END
SEASON_LABEL = _city.SEASON_LABEL

STATION_ID = _city.STATION_ID
STATION_NAME = _city.STATION_NAME
STATION_LAT = _city.STATION_LAT
STATION_LON = _city.STATION_LON

THRESHOLD_F = _city.THRESHOLD_F
MIN_DAYS = _city.MIN_DAYS

PERMITS_SOURCE = _city.PERMITS_SOURCE
PERMITS_LAYER_URL = _city.PERMITS_LAYER_URL

BBOX = _city.BBOX
SITE_COUNT = _city.SITE_COUNT
DATA_NOTE = _city.DATA_NOTE
SCOPE_NOTE = _city.SCOPE_NOTE
PAYOUT_USD = _city.PAYOUT_USD

# Optional, city-specific. Only the stratified permit sources read these.
CAVEAT = getattr(_city, "CAVEAT", None)
ZONES = getattr(_city, "ZONES", None)
ZONE_RADIUS_MI = getattr(_city, "ZONE_RADIUS_MI", None)

RAW_DIR = os.path.join("data", "raw", CITY_SLUG)
PROCESSED_DIR = os.path.join("data", "processed", CITY_SLUG)

CITIES = available()
