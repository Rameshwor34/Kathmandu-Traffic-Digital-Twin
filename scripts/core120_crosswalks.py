"""Export short, straight, at-grade crossing ways from the local OSM extract."""
import hashlib
import json
from pathlib import Path

import osmium
from pyproj import Transformer
from shapely.geometry import LineString, Point

ROOT = Path(".ktdt_cache/core120")
PBF = Path("datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf")


def acceptable(line, tags):
    if any(tags.get(k, "no") != "no" for k in ("bridge", "tunnel")):
        return False
    if tags.get("layer", "0") != "0" or tags.get("access") in ("private", "no"):
        return False
    if tags.get("crossing") in ("no", "traffic_signals") or tags.get("crossing:signals") == "yes":
        return False
    chord = LineString([line.coords[0], line.coords[-1]])
    return 4 <= line.length <= 24 and all(Point(p).distance(chord) <= .25 for p in line.coords)


def export():
    proj = Transformer.from_crs(4326, 32645, always_xy=True)
    items = []
    nodes = osmium.FileProcessor(PBF, osmium.osm.NODE).with_filter(osmium.filter.TagFilter(
        ("crossing", "traffic_signals"), ("crossing:signals", "yes"), ("highway", "traffic_signals")))
    signal_nodes = {node.id for node in nodes}
    source = osmium.FileProcessor(PBF).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.TagFilter(("footway", "crossing")))
    for way in source:
        if way.tags.get("highway") != "footway" or len(way.nodes) < 2:
            continue
        if any(not n.location.valid() or n.ref in signal_nodes for n in way.nodes):
            continue
        line = LineString([proj.transform(n.lon, n.lat) for n in way.nodes])
        x, y, u, v = line.bounds
        if x < 328665 or y < 3059895 or u > 340665 or v > 3069975 or not acceptable(line, way.tags):
            continue
        a, b = line.coords[0], line.coords[-1]
        items.append(dict(way=way.id, x=a[0]-334488.94, z=a[1]-3066643.29,
                          u=b[0]-334488.94, v=b[1]-3066643.29))
    with PBF.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if not items:
        raise ValueError("No crossings in source")
    out = ROOT/"crossings.tmp"
    out.write_text(json.dumps(dict(sha256=digest, items=items)), encoding="utf8")
    out.replace(ROOT/"crossings.json")
    print("OSM crossing ways", len(items), digest)


if __name__ == "__main__":
    export()
