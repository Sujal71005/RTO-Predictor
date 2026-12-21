"""
Offline Indian 6-digit pincode centroid lookup backed by the open-license
GeoNames India Postal Code dataset (Creative Commons Attribution 4.0).

Pincodes absent from the dataset return None so callers always report honest
unmapped status (geocoded=False) and never fabricate coordinates.
"""

import csv
import gzip
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional


GEONAMES_DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "in_pincodes_geonames.csv.gz"
GEONAMES_SOURCE_ID = "geonames_in_cc_by_4"
GEONAMES_SOURCE_LABEL = "GeoNames India Postal Codes (CC BY 4.0)"
GEONAMES_ATTRIBUTION_URL = "https://www.geonames.org/"


@lru_cache(maxsize=1)
def _load_pincode_index() -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    if not GEONAMES_DATA_FILE.exists():
        return index

    with gzip.open(GEONAMES_DATA_FILE, "rt", encoding="utf-8", newline="") as gz:
        reader = csv.DictReader(gz)
        for row in reader:
            pin = (row.get("pincode") or "").strip()
            if not pin:
                continue
            try:
                lat = float(row["lat"])
                lng = float(row["lng"])
            except (KeyError, TypeError, ValueError):
                continue
            index[pin] = {
                "city": (row.get("city") or "").strip(),
                "state": (row.get("state") or "").strip(),
                "lat": lat,
                "lng": lng,
                "geocoding_source": GEONAMES_SOURCE_ID,
            }
    return index


def lookup_pincode(pincode: Optional[str]) -> Optional[Dict[str, Any]]:
    """Return verified centroid info for a 6-digit Indian pincode, or None if unmapped."""
    if not pincode:
        return None
    normalized = str(pincode).strip()
    if len(normalized) != 6 or not normalized.isdigit():
        return None
    return _load_pincode_index().get(normalized)


def get_geocoder_metadata() -> Dict[str, Any]:
    index = _load_pincode_index()
    return {
        "source_id": GEONAMES_SOURCE_ID,
        "source_label": GEONAMES_SOURCE_LABEL,
        "attribution_url": GEONAMES_ATTRIBUTION_URL,
        "license": "CC BY 4.0",
        "indexed_pincodes": len(index),
    }
