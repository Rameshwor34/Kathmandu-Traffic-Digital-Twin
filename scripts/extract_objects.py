"""Cache every mapped OSM object in the explorer rectangle that is neither a building nor a road surface.

Writes one JSON line per object: id, shape (point, line or area), tags and lon/lat coordinates.
Bridges are kept as lines with their road tags.

    python scripts/extract_objects.py NEPAL.osm.pbf TARGET.jsonl
"""
from collections import Counter
import json
import sys
from pathlib import Path

import osmium

BOX = (85.165, 27.495, 85.590, 27.850)  # the 40.32 x 36.48 km rectangle with a small margin
KEYS = ("aerialway", "aeroway", "amenity", "barrier", "emergency", "golf", "historic", "landuse", "leisure", "man_made",
        "natural", "power", "public_transport", "railway", "sport", "tourism", "waterway")
KEEP = {*KEYS, "bridge", "highway", "layer", "height", "width", "lanes", "name", "name:en", "surface", "material", "voltage",
        "tower:type", "tower:construction", "bridge:structure", "bridge:support", "swimming_pool", "location", "covered",
        "building", "tunnel", "content", "species", "leaf_type", "generator:source", "religion", "memorial", "area", "access",
        "intermittent", "artwork_type", "support", "fence_type", "wall", "diameter", "cables", "oneway", "water", "roof:material"}


def inside(points):
    return any(BOX[0] < x < BOX[2] and BOX[1] < y < BOX[3] for x, y in points)


def main():
    source, target = map(Path, sys.argv[1:3])
    counts = Counter()
    processor = (osmium.FileProcessor(str(source)).with_locations("sparse_file_array")
                 .with_areas(osmium.filter.KeyFilter(*KEYS))
                 .with_filter(osmium.filter.KeyFilter(*KEYS, "bridge")))
    with target.open("w", encoding="utf-8") as out:
        for o in processor:
            tags = {t.k: t.v for t in o.tags if t.k in KEEP}
            bridge = tags.get("bridge", "no") not in ("no", "") and "highway" in tags
            if not bridge and not any(k in tags for k in KEYS):
                continue
            if tags.get("building", "no") != "no":
                continue
            rings = []
            if o.is_node():
                shape, points = "point", [(o.location.lon, o.location.lat)]
            elif o.is_way():
                points = [(n.lon, n.lat) for n in o.nodes if n.location.valid()]
                if len(points) < 2 or (o.is_closed() and not bridge and "barrier" not in tags):
                    continue  # closed ways come again as areas
                shape = "line"
            elif o.is_area():
                if "barrier" in tags and len(set(KEYS) & set(tags)) == 1:
                    continue  # a wall is a line, not a filled area
                shape, points = "area", []
                for ring in o.outer_rings():
                    outer = [(n.lon, n.lat) for n in ring if n.location.valid()]
                    holes = [[(n.lon, n.lat) for n in hole if n.location.valid()] for hole in o.inner_rings(ring)]
                    rings.append([outer, *holes])
                    points += outer
            else:
                continue
            if not inside(points):
                continue
            geometry = rings if shape == "area" else points
            geometry = json.loads(json.dumps(geometry), parse_float=lambda s: round(float(s), 7))
            print(json.dumps([o.id, shape, tags, geometry], ensure_ascii=False), file=out)
            for k in KEYS:
                if k in tags:
                    counts[shape, k, tags[k]] += 1
            counts["bridges", tags.get("highway"), tags.get("bridge")] += bridge
    for key, n in sorted(counts.items(), key=lambda x: -x[1]):
        if n >= 5:
            print(n, *key)


if __name__ == "__main__":
    main()
