"""List mapped places of worship of the core with their footprints, for the tiered temple models.

Position, size and direction come from OpenStreetMap ways. The number of tiers is taken from the
height or level tags when present and is otherwise a guess from the footprint, flagged as such.

    python scripts/core120_temples.py --pbf <nepal.osm.pbf>
"""

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".ktdt_cache/core120"
ORIGIN = (334488.94, 3066643.29)
WEST, NORTH = -5823.94, 3331.71


def box(points):
    """Smallest-area rectangle: centre, half sizes and the direction of its long side."""
    best = None
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        size = math.hypot(bx - ax, by - ay)
        if size < 0.3:
            continue
        ux, uy = (bx - ax) / size, (by - ay) / size
        u = [x * ux + y * uy for x, y in points]
        v = [-x * uy + y * ux for x, y in points]
        w, h = max(u) - min(u), max(v) - min(v)
        if best is None or w * h < best[0]:
            cu, cv = (max(u) + min(u)) / 2, (max(v) + min(v)) / 2
            best = (w * h, cu * ux - cv * uy, cu * uy + cv * ux, w, h, math.degrees(math.atan2(ux, uy)))
    return best


def area(points):
    return abs(sum(a * d - b * c for (a, b), (c, d) in zip(points, points[1:]))) / 2


def metres(text):
    found = re.match(r"\d+(?:[.,]\d+)?", text)
    return float(found[0].replace(",", ".")) if found else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pbf", type=Path, required=True)
    args = parser.parse_args()
    import osmium
    from pyproj import Transformer

    project = Transformer.from_crs(4326, 32645, always_xy=True)
    items, seen = [], Counter()
    reader = osmium.FileProcessor(str(args.pbf)).with_locations().with_filter(osmium.filter.KeyFilter("building"))
    for o in reader:
        if not o.is_way() or len(o.nodes) < 4:
            continue
        t = o.tags
        faith = t.get("religion", "")
        holy = t.get("amenity") == "place_of_worship" or t["building"] in ("temple", "pagoda", "shrine", "stupa")
        if not holy or faith in ("muslim", "christian", "sikh", "jewish") or t["building"] in ("church", "mosque"):
            continue
        try:
            points = [project.transform(n.lon, n.lat) for n in o.nodes]
        except osmium.InvalidLocationError:
            continue
        points = [(x - ORIGIN[0], y - ORIGIN[1]) for x, y in points]
        x = sum(p[0] for p in points[:-1]) / (len(points) - 1)
        z = sum(p[1] for p in points[:-1]) / (len(points) - 1)
        if not (WEST < x < WEST + 12000 and NORTH - 10080 < z < NORTH):
            continue
        found = box(points)
        if not found:
            continue
        _, cx, cz, w, h, yaw = found
        tier = t.get("building:levels") or ""
        name = t.get("name:en") or t.get("name") or ""
        seen[t["building"]] += 1
        items.append(
            dict(
                x=round(cx, 2), z=round(cz, 2), w=round(w, 2), d=round(h, 2), yaw=round(yaw, 1),
                area=round(area(points), 1), fill=round(area(points) / max(0.1, w * h), 2),
                levels=int(float(tier)) if tier.replace(".", "").isdigit() else 0,
                height=metres(t.get("height", "")),
                faith=faith, name=name, osm=f"way/{o.id}",
            )  # fmt: skip
        )
    items.sort(key=lambda i: i["osm"])
    (OUT / "temples.json").write_text(json.dumps({"items": items}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(items), "mapped buildings of worship", dict(seen))


if __name__ == "__main__":
    main()
