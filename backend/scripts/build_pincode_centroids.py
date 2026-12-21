"""
Build a compact, deduplicated Indian 6-digit pincode centroid lookup table
from the open-license GeoNames India postal codes dump (IN.zip, CC BY 4.0).

Source: https://download.geonames.org/export/zip/IN.zip
License: Creative Commons Attribution 4.0 (https://creativecommons.org/licenses/by/4.0/)
"""

from collections import Counter, defaultdict
import csv
import gzip
from pathlib import Path
import sys
import zipfile


DATA_DIR = Path(__file__).resolve().parents[1] / "app" / "data"
OUTPUT_GZ = DATA_DIR / "in_pincodes_geonames.csv.gz"
ATTRIBUTION_FILE = DATA_DIR / "GEONAMES_ATTRIBUTION.txt"

# Geographic bounding box for India (inclusive of island territories)
MIN_LAT, MAX_LAT = 6.0, 38.0
MIN_LNG, MAX_LNG = 68.0, 98.0


def build_centroids(zip_path: Path) -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    coords_by_pin: dict[str, list[tuple[float, float]]] = defaultdict(list)
    districts_by_pin: dict[str, Counter] = defaultdict(Counter)
    places_by_pin: dict[str, Counter] = defaultdict(Counter)
    states_by_pin: dict[str, Counter] = defaultdict(Counter)

    with zipfile.ZipFile(zip_path, "r") as zf:
        raw = zf.read("IN.txt").decode("utf-8", errors="replace")

    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) < 11:
            continue
        code = parts[1].strip()
        if len(code) != 6 or not code.isdigit():
            continue
        try:
            lat = float(parts[9])
            lng = float(parts[10])
        except ValueError:
            continue
        if not (MIN_LAT <= lat <= MAX_LAT and MIN_LNG <= lng <= MAX_LNG):
            continue

        place = parts[2].strip()
        state = parts[3].strip()
        district = parts[5].strip()

        coords_by_pin[code].append((lat, lng))
        if district:
            districts_by_pin[code][district] += 1
        if place:
            places_by_pin[code][place] += 1
        if state:
            states_by_pin[code][state] += 1

    count = 0
    with gzip.open(OUTPUT_GZ, "wt", encoding="utf-8", newline="") as gz:
        writer = csv.writer(gz)
        writer.writerow(["pincode", "city", "state", "lat", "lng"])
        for pin in sorted(coords_by_pin.keys()):
            pts = coords_by_pin[pin]
            avg_lat = round(sum(p[0] for p in pts) / len(pts), 4)
            avg_lng = round(sum(p[1] for p in pts) / len(pts), 4)

            if districts_by_pin[pin]:
                city = districts_by_pin[pin].most_common(1)[0][0]
            elif places_by_pin[pin]:
                city = places_by_pin[pin].most_common(1)[0][0]
            else:
                city = ""

            state = states_by_pin[pin].most_common(1)[0][0] if states_by_pin[pin] else ""
            writer.writerow([pin, city, state, f"{avg_lat:.4f}", f"{avg_lng:.4f}"])
            count += 1

    ATTRIBUTION_FILE.write_text(
        "Indian Pincode Centroid Reference Dataset\n"
        "Source: GeoNames Postal Code Dataset (IN.zip) - https://www.geonames.org/\n"
        "License: Creative Commons Attribution 4.0 International (CC BY 4.0)\n"
        "https://creativecommons.org/licenses/by/4.0/\n\n"
        "Notes:\n"
        "- Coordinates represent averaged post-office centroids per 6-digit Indian pincode.\n"
        "- Used strictly for Leaflet geographic visualization; never used alone to reject orders.\n"
        "- Pincodes absent from this file are returned as unmapped (geocoded=False) without fabrication.\n",
        encoding="utf-8",
    )
    return count


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/geonames_IN.zip")
    total = build_centroids(src)
    print(f"Wrote {total} unique Indian pincodes to {OUTPUT_GZ} ({OUTPUT_GZ.stat().st_size:,} bytes)")
