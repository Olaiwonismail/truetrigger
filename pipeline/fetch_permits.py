"""Pull real, recent, geocodable construction permits from Austin's Socrata portal.

Usage: python fetch_permits.py
Writes: data/raw/permits_raw.json      (full API response, for caching/audit)
        data/raw/permits_selected.json (3-6 clean {"addr", "type"} picks)

NOTE: exact field names below were not verified against a live response —
the sandbox this was built in got a 403 from Socrata's edge network. Run
this once, read the printed column list if the expected fields aren't
found, and adjust CANDIDATE_* below to match.
"""

import json
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(__file__))
import config

CANDIDATE_ADDRESS_FIELDS = ["original_address1", "address", "project_address", "location_address"]
CANDIDATE_DESC_FIELDS = ["description", "permit_type_desc", "work_class", "permit_class"]
CANDIDATE_DATE_FIELDS = ["issue_date", "issued_date", "issuedate"]

# Keywords that suggest real outdoor/structural construction work, as opposed
# to e.g. electrical-only, sign, or sprinkler permits.
INCLUDE_KEYWORDS = ["new construction", "new building", "addition", "structural", "remodel"]
EXCLUDE_KEYWORDS = ["sign", "sprinkler", "electrical", "sidewalk", "demolition only"]


def _first_present(row, candidates):
    for key in candidates:
        if key in row and row[key]:
            return key
    return None


def fetch_raw(limit=200):
    url = f"https://{config.SOCRATA_DOMAIN}/resource/{config.PERMITS_DATASET_ID}.json"
    params = {"$limit": limit, "$order": "issue_date DESC"}
    headers = {}
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if token:
        headers["X-App-Token"] = token
    resp = requests.get(url, params=params, headers=headers, timeout=30)
    if resp.status_code != 200:
        # $order on the wrong field name is the most likely first failure —
        # retry unordered so we still get *something* to inspect.
        print(f"[fetch_permits] ordered query failed ({resp.status_code}), retrying unordered")
        resp = requests.get(url, params={"$limit": limit}, headers=headers, timeout=30)
        resp.raise_for_status()
    return resp.json()


def select_sites(rows, n=6):
    if not rows:
        return []
    print(f"[fetch_permits] columns in first row: {sorted(rows[0].keys())}")

    addr_field = _first_present(rows[0], CANDIDATE_ADDRESS_FIELDS)
    desc_field = _first_present(rows[0], CANDIDATE_DESC_FIELDS)
    if not addr_field:
        raise RuntimeError(
            "No address field found. Inspect the printed columns above and "
            "add the right one to CANDIDATE_ADDRESS_FIELDS."
        )

    picks = []
    for row in rows:
        addr = row.get(addr_field, "").strip()
        if not addr:
            continue
        desc = (row.get(desc_field, "") if desc_field else "").lower()
        if any(bad in desc for bad in EXCLUDE_KEYWORDS):
            continue
        if desc_field and not any(good in desc for good in INCLUDE_KEYWORDS):
            continue
        picks.append({"addr": addr, "type": row.get(desc_field, "Construction permit")})
        if len(picks) >= n:
            break

    if len(picks) < 3:
        print(
            f"[fetch_permits] WARNING: only found {len(picks)} clean sites — "
            "loosen INCLUDE_KEYWORDS or raise the fetch limit."
        )
    return picks


def main():
    os.makedirs(config.RAW_DIR, exist_ok=True)
    rows = fetch_raw()

    raw_path = os.path.join(config.RAW_DIR, "permits_raw.json")
    with open(raw_path, "w") as f:
        json.dump(rows, f, indent=2)
    print(f"[fetch_permits] cached {len(rows)} rows -> {raw_path}")

    picks = select_sites(rows)
    out_path = os.path.join(config.RAW_DIR, "permits_selected.json")
    with open(out_path, "w") as f:
        json.dump(picks, f, indent=2)
    print(f"[fetch_permits] selected {len(picks)} sites -> {out_path}")
    for p in picks:
        print(f"  - {p['addr']} ({p['type']})")


if __name__ == "__main__":
    main()
