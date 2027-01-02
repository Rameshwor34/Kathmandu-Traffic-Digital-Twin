"""Palace buildings of the Kathmandu and Patan durbar squares on their mapped OpenStreetMap outlines.

Outlines, courtyards and positions are mapped. Everything above the outline is an interpretation:
storey counts come from tags where present, and wall heights, roofs, windows, doors and towers are
generic Newar (or, for Gaddi Baithak, neoclassical) elements placed by rule. Nothing is measured.

    python scripts/core120_palaces.py --pbf <nepal.osm.pbf>      read the outlines (palace_plan.json)
    python scripts/core120_palaces.py --kit .ktdt_cache/core120/kit   build walls, roofs and placements
"""

import argparse
import json
import math
import struct
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/core120"
ORIGIN = (334488.94, 3066643.29)
# id: (name, kind, storeys, wall height). Relations carry mapped courtyards.
PALACES = {
    12339739: ("Hanuman Dhoka, Mohan Chowk", "brick", 3, 9.3),
    12339740: ("Hanuman Dhoka, Mul Chowk", "brick", 3, 8.7),
    12314010: ("Hanuman Dhoka, Lohan Chowk", "brick", 3, 9.9),
    420797415: ("Hanuman Dhoka, Nasal Chowk", "brick", 3, 9.6),
    907080042: ("Hanuman Dhoka, entrance wing", "brick", 2, 6.6),
    910121099: ("Hanuman Dhoka, Dahk Chok", "brick", 3, 9.0),
    910121098: ("Hanuman Dhoka, south wing", "brick", 3, 9.0),
    906935471: ("Hanuman Dhoka, south-east wing", "brick", 3, 9.0),
    906985354: ("Hanuman Dhoka, Lohan Chowk west", "brick", 3, 8.7),
    247501389: ("Gaddi Baithak", "white", 3, 12.6),
    2688997: ("Kumari House", "brick", 3, 8.4),
    1652064: ("Patan palace, Mani Keshar Chowk", "gilt", 3, 8.4),
    4604134: ("Patan palace, Mul and Sundari Chowk", "brick", 3, 8.1),
    328584977: ("Patan palace, Taleju wing", "brick", 3, 8.1),
    328563818: ("Bahadur Shah Baithak", "brick", 3, 9.0),
}
# x, z, half width, palace wall height, tiers, yaw. Generic tiered towers near the corners of mapped courtyards.
TOWERS = {
    12314010: [(-1351.0, -1098.6, 4.3, 9.9, 4, 11), (-1353.0, -1071.0, 3.0, 9.9, 2, 11),
               (-1324.5, -1078.5, 3.0, 9.9, 2, 11), (-1329.5, -1104.0, 3.0, 9.9, 2, 11)],
    4604134: [(330.8, -4561.5, 3.2, 8.1, 3, 15), (349.0, -4549.0, 2.6, 8.1, 2, 15)],
}  # fmt: skip
TILES = {"brick": 4.0, "tile": 9.0, "stone": 6.0, "wood": 1.0, "white": 4.0}


def read(pbf):
    import osmium
    from pyproj import Transformer

    project = Transformer.from_crs(4326, 32645, always_xy=True)
    back = Transformer.from_crs(32645, 4326, always_xy=True)
    west, south = back.transform(ORIGIN[0] - 1700, ORIGIN[1] - 4850)
    east, north = back.transform(ORIGIN[0] + 700, ORIGIN[1] - 700)
    members, need = {}, set()
    for o in osmium.FileProcessor(str(pbf), osmium.osm.RELATION):
        if o.id in PALACES and "building" in o.tags:
            members[o.id] = [(m.ref, m.role) for m in o.members if m.type == "w"]
            need |= {ref for ref, _ in members[o.id]}
    ways, others = {}, []
    for o in osmium.FileProcessor(str(pbf), osmium.osm.NODE | osmium.osm.WAY).with_locations():
        if not o.is_way() or len(o.nodes) < 4 or not (o.id in need or "building" in o.tags):
            continue
        try:
            if not (west < o.nodes[0].lon < east and south < o.nodes[0].lat < north):
                continue
            ring = [project.transform(n.lon, n.lat) for n in o.nodes]
        except osmium.InvalidLocationError:
            continue
        ways[o.id] = [[round(x - ORIGIN[0], 3), round(y - ORIGIN[1], 3)] for x, y in ring]
        if o.id not in PALACES and o.id not in need:
            others.append(ways[o.id])
    items = []
    for key in PALACES:
        rings = [(ways[r], role) for r, role in members[key]] if key in members else [(ways[key], "outer")]
        items.append({"id": key, "outer": next(r for r, k in rings if k == "outer"),
                      "inner": [r for r, k in rings if k == "inner"]})  # fmt: skip
    near = [r for r in others if min(math.dist(r[0], i["outer"][0]) for i in items) < 90]
    return {"items": items, "others": near}


class Shell:
    """Flat-shaded triangles sorted by surface; x east, y up, z north, relative to the palace centre."""

    def __init__(self, centre):
        self.centre = centre
        self.faces = {k: [] for k in TILES}

    def face(self, surface, points, towards=None):
        p = np.array(points, float)
        p[:, 0] -= self.centre[0]
        p[:, 2] -= self.centre[1]
        for i in range(1, len(p) - 1):
            t = p[[0, i, i + 1]]
            n = np.cross(t[1] - t[0], t[2] - t[0])
            size = np.linalg.norm(n)
            if size < 1e-7:
                continue
            n /= size
            if towards is not None and np.dot(n, towards) < 0:
                t, n = t[::-1], -n
            self.faces[surface].append((t, n))

    def arrays(self):
        parts = []
        for surface, size in TILES.items():
            faces = self.faces[surface] or [(np.zeros((3, 3)) + np.eye(3) * 1e-3, np.array([0, 1.0, 0]))]
            p, n, uv = [], [], []
            for t, normal in faces:
                if abs(normal[1]) > 0.96:
                    u, v = np.array([1, 0, 0.0]), np.array([0, 0, 1.0])
                else:
                    u = np.array([-normal[2], 0, normal[0]])
                    u /= np.linalg.norm(u)
                    v = np.cross(normal, u)
                    v = v if v[1] > 0 else -v
                p += list(t)
                n += [normal] * 3
                uv += [(q @ u / size, q @ v / size) for q in t]
            parts.append((np.array(p), np.array(n), np.array(uv), np.arange(len(p)).reshape(-1, 3)))
        return parts


def write(path, levels):
    """KMD1, the same layout as core120_kit_shapes.write, without needing Blender."""
    data = b"KMD1" + struct.pack("<I", len(levels))
    for parts in levels:
        data += struct.pack("<I", len(parts))
        for p, n, uv, tri in parts:
            data += struct.pack("<II", len(p), len(tri))
            data += p.astype("<f4").tobytes() + n.astype("<f4").tobytes()
            data += uv.astype("<f4").tobytes() + tri.astype("<i4").tobytes()
    path.write_bytes(data)


def rings(shape):
    for part in getattr(shape, "geoms", [shape]):
        if part.geom_type == "Polygon" and not part.is_empty:
            yield from [part.exterior, *part.interiors]


def edges(shape):
    """Boundary segments with the outward normal of the solid."""
    from shapely.geometry.polygon import orient

    for part in getattr(shape, "geoms", [shape]):
        if part.geom_type != "Polygon" or part.is_empty:
            continue
        for ring in rings(orient(part)):
            c = np.array(ring.coords)
            for a, b in zip(c, c[1:]):
                d = b - a
                size = np.hypot(*d)
                if size > 0.02:
                    yield a, b, np.array([d[1], -d[0]]) / size, size


def extrude(shell, surface, shape, low, high, cap=True, floor=False):
    from shapely import constrained_delaunay_triangles as split

    for a, b, n, _ in edges(shape):
        shell.face(surface, [(a[0], low, a[1]), (b[0], low, b[1]), (b[0], high, b[1]), (a[0], high, a[1])], (n[0], 0, n[1]))
    for on, y, up in ((cap, high, 1), (floor, low, -1)):
        if on:
            for t in split(shape).geoms:
                shell.face(surface, [(x, y, z) for x, z in t.exterior.coords[:3]], (0, up, 0))


def pent(shell, shape, top, over=1.05, slope=0.62, stop=99, thick=0.10):
    """Tiled roof as a stack of mitred offsets, so every slope is flat and hips meet exactly."""
    from shapely import constrained_delaunay_triangles as split

    def inset(d):
        return shape.buffer(-d, join_style="mitre", mitre_limit=3)

    eave = top - over * slope
    d, step, last = -over, 0.55, inset(-over)
    extrude(shell, "wood", last, eave - thick, eave, False)
    for t in split(last.difference(inset(0.0))).geoms:
        shell.face("wood", [(x, eave - thick, z) for x, z in t.exterior.coords[:3]], (0, -1, 0))
    peak = eave
    while d + step < stop and not last.is_empty:
        after = inset(d + step)
        band = last.difference(after.buffer(-1e-6)) if not after.is_empty else last
        border = last.boundary
        from shapely import Point

        for t in split(band).geoms if not band.is_empty else []:
            pts = []
            for x, z in t.exterior.coords[:3]:
                outer = border.distance(Point(x, z)) < 1e-3
                up = 0 if outer else (step if not after.is_empty else step * 0.5)
                pts.append((x, eave + (d + over + up) * slope, z))
            shell.face("tile", pts, (0, 1, 0))
        d += step
        last = after
        peak = eave + (d + over) * slope
    if not last.is_empty:
        for t in split(last).geoms:
            shell.face("tile", [(x, peak, z) for x, z in t.exterior.coords[:3]], (0, 1, 0))
    return peak


def square(x, z, half, yaw):
    from shapely import Polygon

    a = math.radians(-yaw)
    c, s = math.cos(a), math.sin(a)
    return Polygon([(x + (u * c - v * s) * half, z + (u * s + v * c) * half) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def build(plan, out):
    from shapely import Point, Polygon
    from shapely.ops import unary_union

    solids = {i["id"]: Polygon(i["outer"], i["inner"]).buffer(0) for i in plan["items"]}
    others = [Polygon(r).buffer(0) for r in plan["others"]]
    result = []
    for item in plan["items"]:
        key = item["id"]
        name, kind, floors, height = PALACES[key]
        body = solids[key]
        for other, shape in solids.items():  # shared mapped corners may overlap by centimetres
            if other != key and body.intersects(shape) and body.intersection(shape).area > 0.5:
                body = body.difference(shape.buffer(0.01)) if other < key else body
        rest = unary_union([s for k, s in solids.items() if k != key] + [o for o in others if not body.buffer(-0.3).contains(o.centroid)])
        x0, z0, x1, z1 = body.bounds
        centre = ((x0 + x1) / 2, (z0 + z1) / 2)
        shell, placed = Shell(centre), []
        wall = "white" if kind == "white" else "brick"
        extrude(shell, wall, body, -3.0, height, kind == "white")
        extrude(shell, "stone", body.buffer(0.16, join_style="mitre"), -3.0, 0.45)
        storey = height / floors

        def put(model, at, n, y, wide=1.0, tall=1.0, placed=placed):
            placed.append({"k": model, "x": round(float(at[0]), 3), "y": round(float(y), 3), "z": round(float(at[1]), 3),
                           "yaw": round(math.degrees(math.atan2(-n[0], -n[1])), 2), "w": round(wide, 3), "h": round(tall, 3)})  # fmt: skip

        def open_at(p, n, reach=1.6, rest=rest):
            return not rest.contains(Point(p[0] + n[0] * reach, p[1] + n[1] * reach))

        for f in range(1, floors + 1):
            y = storey * f
            if f == floors and kind != "white":
                y -= 0.16
            for grow, thick, surface in ((0.13, 0.17, "wood"), (0.20, 0.07, "wood")) if kind != "white" else ((0.22, 0.24, "white"), (0.34, 0.09, "white")):
                extrude(shell, surface, body.buffer(grow, join_style="mitre").difference(body), y - thick, y, True, True)
                y += 0.07
        longest = max((s for a, b, n, s in edges(body) if open_at((a + b) / 2, n)), default=0)
        for a, b, n, size in edges(body):
            d = (b - a) / size
            if size < 1.7 or not open_at((a + b) / 2, n, 0.8):
                continue
            pitch = 2.75 if kind != "white" else 3.3
            count = max(1, round((size - 0.5) / pitch))
            gap = size / count
            fit = min(1.0, gap / pitch * 1.02)
            for i in range(count):
                p = a + d * gap * (i + 0.5)
                if not open_at(p, n):
                    continue
                middle = count % 2 == 1 and i == count // 2
                for f in range(floors):
                    y = storey * f
                    if kind == "white":
                        put("gdoor" if f == 0 else "gbay", p, n, y, gap / 3.3, storey / 4.2)
                    elif f == 0:
                        door = middle or (count > 4 and i % 4 == 2)
                        put("pdoor" if door else "pwin", p, n, 0.45 if door else 0.95, fit, min(1, storey / 3.0))
                    elif middle and size > 6.5 and f == floors - 1:
                        put("pgold" if kind == "gilt" and size > longest - 0.1 else "pbay", p, n, y + 0.52, min(1.0, size / 9 + 0.35), storey / 3.0)
                    elif middle and size > 6.5 and count > 2:
                        put("pwin", p, n, y + 0.72, 1.25 * fit, storey / 3.0)
                    elif not (middle or (count > 2 and f == floors - 1 and abs(i - count // 2) == 1 and size > 6.5 and gap < 2.3)):
                        put("pwin", p, n, y + 0.72, fit, storey / 3.0)
            if kind != "white":
                struts = max(2, round(size / 1.35))
                for i in range(struts):
                    p = a + d * size * (i + 0.5) / struts
                    if open_at(p, n):
                        put("pstrut", p, n, height - 1.95)
        if kind == "white":
            rim = body.difference(body.buffer(-0.35, join_style="mitre"))
            extrude(shell, "white", rim, height, height + 0.95)
            extrude(shell, "white", body.buffer(0.10, join_style="mitre").difference(body.buffer(-0.45, join_style="mitre")), height + 0.95, height + 1.1, True, True)
        else:
            pent(shell, body, height + 0.15)
        for x, z, half, base, tiers, yaw in TOWERS.get(key, []):
            low = base - 0.2
            for t in range(tiers):
                core = square(x, z, half, yaw)
                tall = (3.3 if t == 0 else 2.7) + (1.6 if t == 0 else 0.5)
                top = low + tall
                extrude(shell, "brick", core, low, top, False)
                for grow, y in ((0.14, top - 0.12), (0.10, top - 2.35)):
                    extrude(shell, "wood", core.buffer(grow, join_style="mitre").difference(core), y - 0.16, y, True, True)
                for a, b, n, size in edges(core):
                    d = (b - a) / size
                    put("pbay", (a + b) / 2, n, top - 2.2, size / 4.6, 0.92)
                    for i in range(max(3, round(size / 1.1))):
                        m = max(3, round(size / 1.1))
                        put("pstrut", a + d * size * (i + 0.5) / m, n, top - 1.95)
                last = t == tiers - 1
                peak = pent(shell, core, top + 0.12, 1.35 if t == 0 else 1.15, 0.66, 99 if last else 0.85)
                low, half = peak - 0.35, half - 0.85
                if last:
                    put("pfinial", (x, z), (0, 1), peak - 0.2)
        write(out / f"palace{key}.kmd", [shell.arrays()])
        print(name, {k: len(v) for k, v in shell.faces.items()}, len(placed), "placed", round(body.area), "m2")
        result.append({"id": str(key), "name": name, "x": centre[0], "z": centre[1], "top": height,
                       "rings": [{"p": [c for q in r.coords for c in q]} for r in rings(body)], "parts": placed})  # fmt: skip
    return {"items": result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pbf", type=Path)
    parser.add_argument("--kit", type=Path)
    parser.add_argument("--plan", type=Path, default=CACHE / "palace_plan.json")
    args = parser.parse_args()
    if args.pbf:
        args.plan.write_text(json.dumps(read(args.pbf)))
    if args.kit:
        done = build(json.loads(args.plan.read_text()), args.kit)
        (args.kit / "palaces.json").write_text(json.dumps(done, separators=(",", ":")))


if __name__ == "__main__":
    main()
