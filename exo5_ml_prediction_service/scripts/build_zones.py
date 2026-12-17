"""Build the map file of the app from the official TLC taxi zone outlines.

The result, ``assets/taxi_zones.geojson``, is committed: this script only needs to run again
if the TLC changes its zones. Its libraries are not dependencies of the project:

    uv run --with pyshp --with pyproj --with shapely python scripts/build_zones.py \\
        --shapefile taxi_zones.zip

The shapefile comes from https://d37ci6vzurychx.cloudfront.net/misc/taxi_zones.zip
"""

import argparse
import json
from pathlib import Path

import pyproj
import shapefile
import shapely
from shapely.geometry import mapping, shape

from taxi_fare.zones import ZONES_FILE

# The TLC outlines are in feet, in the New York state plane projection.
SOURCE_CRS = "EPSG:2263"
TOLERANCE_FEET = 100


def main():
    """Convert, simplify and write the outlines."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--shapefile", type=Path, required=True, help="taxi_zones.zip of the TLC")
    args = parser.parse_args()

    outlines, names = {}, {}
    with shapefile.Reader(str(args.shapefile)) as reader:
        for item in reader.iterShapeRecords():
            zone_id = int(item.record["LocationID"])
            # a few zones are split over several records: they are merged
            outlines.setdefault(zone_id, []).append(shapely.make_valid(shape(item.shape)))
            names[zone_id] = (item.record["zone"], item.record["borough"])

    zone_ids = sorted(outlines)
    merged = [shapely.union_all(outlines[zone_id]) for zone_id in zone_ids]
    # simplified together, so that neighbours keep the same border
    simplified = shapely.coverage_simplify(merged, TOLERANCE_FEET)
    to_degrees = pyproj.Transformer.from_crs(SOURCE_CRS, "EPSG:4326", always_xy=True)
    features = []
    for zone_id, outline in zip(zone_ids, simplified):
        outline = shapely.transform(outline, to_degrees.transform, interleaved=False)
        outline = shapely.set_precision(outline, 0.00001)
        center = outline.representative_point()
        name, borough = names[zone_id]
        features.append({
            "type": "Feature",
            "properties": {"zone_id": zone_id, "name": name, "borough": borough,
                           "lon": round(center.x, 5), "lat": round(center.y, 5)},
            "geometry": mapping(outline),
        })
    ZONES_FILE.parent.mkdir(parents=True, exist_ok=True)
    content = {"type": "FeatureCollection", "features": features}
    ZONES_FILE.write_text(json.dumps(content, separators=(",", ":")), encoding="utf-8")
    print(f"{len(features)} zones -> {ZONES_FILE} ({ZONES_FILE.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
