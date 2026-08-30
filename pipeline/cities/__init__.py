"""City definitions — one module per city, exactly one loaded per run.

Adding a city means adding a module here that defines every name in
REQUIRED, then running with TT_CITY=<module name>. Nothing else in the
pipeline should need to change; anything that would is a value that belongs
in here rather than in a fetcher.
"""

import importlib
import os
import pkgutil

# Every city module must define all of these. Checked at load time so a
# half-written city fails immediately with a list of what is missing, rather
# than as an AttributeError somewhere deep in a fetcher an hour into a run.
REQUIRED = (
    "CITY", "STATE",
    "SEASON_START", "SEASON_END", "SEASON_LABEL",
    "STATION_ID", "STATION_NAME", "STATION_LAT", "STATION_LON",
    "THRESHOLD_F", "MIN_DAYS",
    "PERMITS_SOURCE", "PERMITS_LAYER_URL",
    "BBOX", "SITE_COUNT", "DATA_NOTE", "SCOPE_NOTE", "PAYOUT_USD",
)


def available():
    return sorted(m.name for m in pkgutil.iter_modules([os.path.dirname(__file__)]))


def load_city(slug):
    try:
        mod = importlib.import_module(f"cities.{slug}")
    except ModuleNotFoundError as exc:
        raise SystemExit(
            f"Unknown city {slug!r}. Available: {', '.join(available())}. "
            f"Set the TT_CITY environment variable to one of those."
        ) from exc

    missing = [name for name in REQUIRED if not hasattr(mod, name)]
    if missing:
        raise SystemExit(f"City module {slug!r} is missing: {', '.join(missing)}")
    return mod
