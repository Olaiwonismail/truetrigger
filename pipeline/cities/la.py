"""Los Angeles, CA — coast-to-Valley study against the Downtown/USC station.

Why this station and not LAX
----------------------------
LAX (USW00023174) was the other candidate and would have produced a cleaner
one-directional story, but two things ruled it out, both measured before any
site data was pulled:

  * Its summer 2024 is one freak day (6 Sep, 102F) and then nothing above
    92F. At a 95F trigger it records ONE qualifying day, and shifting the
    whole series +5F still only reaches two. There is no steep shoulder to
    tune MIN_DAYS against, so the Austin method does not transfer.
  * FortyGuard sampled at LAX's own coordinates runs +3.8 to +5.3F warm on
    ordinary hot days (see README). A uniform warm bias of that size would by
    itself manufacture a "station under-reports" result at every site, which
    is exactly the finding LAX would have produced — instrument bias and
    conclusion pointing the same way, with no way to separate them.

Downtown/USC records 6 qualifying days over the window and sits on a steep
part of the distribution, and sites on both sides of it run hotter AND cooler
than it does. A two-directional result is self-controlling against that bias:
no uniform offset produces opposite signs at coastal and Valley sites.
"""

CITY = "Los Angeles"
STATE = "CA"

# The 46-day peak window, not the full Jun-Sep season. FortyGuard credits
# only cover ~194 activities this cycle and a 4-site full season needs 488.
# This window is not cherry-picked to the result: it contains ALL SIX of the
# station's >=95F days from the whole of summer 2024 (verified against the
# full Jun 1 - Sep 30 series), so nothing that could trigger the policy is
# excluded. It does exclude cooler June/July days, which if anything works
# against the finding by removing days where every location agrees.
SEASON_START = "2024-08-01"
SEASON_END = "2024-09-15"
SEASON_LABEL = "1 Aug - 15 Sep 2024"

# "LOS ANGELES DOWNTOWN USC, CA US". 46/46 days present with TMAX over the
# window, confirmed against NCEI 2026-08-30.
STATION_ID = "USW00093134"
STATION_NAME = "Los Angeles Downtown/USC"
STATION_LAT = 34.0511
STATION_LON = -118.2353

THRESHOLD_F = 95
# Derived from the real station series over the window, same method as Austin:
# USC crossed 95F on exactly 6 days, so 9 leaves it 3 days short of firing.
# The station sits on the steep part of the distribution, which is what makes
# the trigger sensitive: +1F -> 8 days (still short), +2F -> 11 days (fires),
# +5F -> 19. Re-derive this if THRESHOLD_F changes; do not keep 9.
MIN_DAYS = 9

# The spec's dataset (pi9x-tg5x on data.lacity.org) is unreachable: every
# Socrata host 403s from this network, including data.cityofnewyork.us and
# api.us.socrata.com, so it is not an LA-specific block and no request shape
# gets around it. There is no citywide ArcGIS mirror of LADBS 2020-present
# either — the only official one covers Council Districts 8/9 (South LA), and
# the citywide LA Hub layer stops at Feb 2020.
#
# This layer is LADBS permit records (same Bldg-new / Bldg-addition /
# Bldg-alter/repair / Grading vocabulary) redistributed by Shovels via the
# Esri Living Atlas. Third-party, and the trade-off is real: JOB_VALUE, FEES
# and building area are 100% empty for the LA-city rows, so Austin's
# ">$250k job" scale filter has no equivalent here. See fetch_permits.py.
PERMITS_SOURCE = "la_shovels"
PERMITS_LAYER_URL = (
    "https://services5.arcgis.com/ygiShlCiglrHaijs/arcgis/rest/services/"
    "Esri_Living_Atlas___LA_2025_09_05_1310/FeatureServer/0/query"
)

# lat_min, lat_max, lon_min, lon_max — Venice/San Pedro north to Sylmar,
# Woodland Hills east to Eagle Rock.
BBOX = {
    "lat_min": 33.90,
    "lat_max": 34.34,
    "lon_min": -118.67,
    "lon_max": -118.15,
}

SITE_COUNT = 4

# Sites are drawn one per zone rather than "nearest N active permits", which
# is what Austin did. Austin's convenience sample accidentally missed the
# western hills entirely and the README had to scope the claim to the eastern
# third of the metro; LA's whole premise is the coast-to-Valley gradient, so
# leaving the spread to chance would risk four sites in one thermal regime.
#
# These centroids were fixed on geography alone, BEFORE any FortyGuard data
# was pulled. Zone 3 is deliberately ~1.5 mi from the station itself: it is a
# control, and if the pipeline is sound its gap should be near zero.
ZONES = {
    "coastal": (33.995, -118.450),        # Venice / Playa del Rey, ocean-cooled
    "mid_basin": (34.030, -118.380),      # Palms / Mar Vista, inland of the marine layer
    "near_station": (34.040, -118.250),   # downtown-adjacent control, ~1.5 mi from USC
    "valley": (34.200, -118.450),         # Van Nuys / Panorama City, over the mountains
}
ZONE_RADIUS_MI = 3.0

DATA_NOTE = (
    "FortyGuard Heatmap API (street-level daily max, 60 m tiles), "
    "NOAA GHCN-Daily station record, active City of Los Angeles building "
    "permits (LADBS records via the Shovels / Esri Living Atlas LA County layer)."
)

SCOPE_NOTE = (
    "Four sites, one per thermal zone, drawn from active City of Los Angeles "
    "building permits. Zone centroids were fixed on geography before any "
    "temperature data was pulled, so the sample is stratified rather than "
    "selected on the result. The permit source publishes no job valuation for "
    "LA-city rows, so unlike the Austin study there is no scale floor: sites "
    "are real active construction, but smaller on average than Austin's "
    "$250k-plus jobs. Four sites is a demonstration of the method across a "
    "known thermal gradient, not a survey of the city."
)

# Rendered as a caution banner on the dashboard. This is not boilerplate: the
# control site failed, and anyone reading the station-vs-site day counts
# without knowing that will overstate what the data shows.
CAVEAT = (
    "Calibration caveat. The control site 2.0 mi from the station reads "
    "+5.1 F hotter than it, but FortyGuard returns the same value at the "
    "station's own coordinates as it does at that site, and two points 2 mi "
    "apart come back identical on a quarter of days in Austin too. Its "
    "effective resolution is coarser than ~2 mi, so that +5.1 F is a "
    "FortyGuard-minus-NOAA offset common to every site, not siting. The "
    "coast-to-Valley spread below is real and large; the absolute "
    "station-vs-site day counts are inflated by that offset and should not "
    "be read as a repricing figure until a full-window baseline at the "
    "station's coordinates is measured."
)

PAYOUT_USD = None
