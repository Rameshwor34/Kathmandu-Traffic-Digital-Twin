"""Pack the 120 km2 core and the country east of it to Bhaktapur as small streamed tiles for the browser ride (viewer/ride).

python scripts/pack_ride_web.py <folder> <site/ride>
<folder> holds the Core120 bake (tiles/, exposure.bin, temples.json, places.json) and ride/ with the regional
streets.bin, objects.bin, details.bin, surface.bin, street-names.bin and satellite.jpg, plus navigation.bin.gz.
east/ holds the same regional files cut to columns 43-55 of the 480 m grid, buildings.bin, gables.bin (whole valley),
the Core120 ridges.bin, and roads.jsonl, named.jsonl and holy.jsonl (mapped roads, names and temple footprints).
Lanes of the core come from the project's SUMO network; lanes further east are built here from OpenStreetMap ways.

Positions in a tile are int16 steps of 2 cm from the tile's centre, x east and z south. Outlines and road surfaces
come from OpenStreetMap. Heights are mostly estimated, and wall finishes, shops and trees along roads are illustrative.
"""
import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw
from pyproj import Transformer
from ride_lanes import east_lanes
from scipy.spatial import cKDTree

STEP = 0.02
SIDE = 480.0
COLUMNS, ROWS, CORE = 38, 21, 25
WEST, NORTH = -5823.94, 3331.71  # corner of the core, in the project's local metres
SQUARES = np.array([[-1420, -1075, 1], [318, -4500, 1], [10490, -4790, 1], [11150, -4600, 1], [2703, -422, 2.2]], float)  # old durbar squares: more brick and timber around them, within a smaller circle at Pashupatinath
PROXIES = [(4031.07, 778.49, 49.2), (-911.0, -1472.73, 8.0), (-3036.56, 151.74, 14.0), (2702.9, -422.4, 27.0)]  # the last is the court of Pashupatinath
PALACES = [(10502.2, -4757.4, 81.5, 19, -6.1), (279.9, -1776.1, 112, 106, 76.6), (-633.3, -670.6, 74, 6, -1.9)]  # long landmarks: x, z, width, depth, degrees
GRASS, LEAF, BARK = 8, 9, 10
EAST = [  # mapped places beyond the core: name, Nepali name, kind, longitude, latitude (OpenStreetMap)
    ("Nyatapola Temple", "न्यातपोल मन्दिर", "Temple", 85.42935, 27.67138),
    ("Bhaktapur Durbar Square", "भक्तपुर दरबार क्षेत्र", "Square", 85.4282, 27.67213),
    ("55 Window Palace", "पचपन्न झ्याले दरबार", "Heritage", 85.42862, 27.67217),
    ("Pottery Square", "", "Market", 85.42774, 27.6699),
    ("Dattatreya Square", "दत्तात्रेय", "Square", 85.43481, 27.67347),
    ("Woodcarving Museum", "", "Museum", 85.43557, 27.67339),
    ("Siddha Pokhari", "सिद्धपोखरी", "Pond", 85.41954, 27.67158),
    ("Kamal Vinayak Pond", "", "Pond", 85.43787, 27.67728),
    ("Suryabinayak Temple", "सूर्यविनायक", "Temple", 85.42349, 27.65631),
    ("Changu Narayan", "चाँगुनारायण", "Temple", 85.42836, 27.71623),
    ("Balkumari Temple, Thimi", "बालकुमारी", "Temple", 85.38531, 27.67595),
    ("Nagadesh", "", "District", 85.38438, 27.68421),
    ("Bode", "बोडे", "District", 85.39044, 27.68987),
    ("Saraswatikhel", "", "District", 85.39951, 27.69489),
    ("Duwakot", "", "District", 85.42585, 27.71227),
    ("Bhaktapur Hospital", "", "Civic", 85.42209, 27.67208),
]


def origin(tile):
    """Centre of a tile, x east and z north. Tiles run west to east in 38 columns, then north to south."""
    return WEST + SIDE*(tile % COLUMNS + .5), NORTH - SIDE*(tile//COLUMNS + .5)


def decode(blob):
    walls, roofs, pos = [], [], 0
    while pos < len(blob):
        nw, nr = struct.unpack_from("<2i", blob, pos)
        data = np.frombuffer(blob, "<f4", (nw + nr)*8, pos + 8).reshape(-1, 8)
        walls.append(data[:nw])
        roofs.append(data[nw:])
        pos += 8 + 32*(nw + nr)
    return np.vstack(walls).astype(float), np.vstack(roofs).astype(float)


def spread(*values):
    """A repeatable number from 0 to 1 for each row."""
    total = np.zeros(len(values[0]))
    for value, k in zip(values, (12.9898, 78.233, 37.719)):
        total = total + np.round(value, 2)*k
    return np.modf(np.abs(np.sin(total)*43758.5453))[0]


def outdoors(walls, tree):
    """Which side of each wall is open air: 1 or 2, or 3 where houses stand on both (as in core120_exposure.py)."""
    a = walls[:, :2]
    d = walls[:, 2:4] - a
    n = d[:, ::-1]*[1, -1]/np.maximum(np.linalg.norm(d, axis=1), 1e-6)[:, None]
    probes = (a[:, None] + d[:, None]*np.array([.15, .5, .85])[None, :, None])[:, :, None] + n[:, None, None]*np.array([.18, -.18, .68, -.68])[None, None, :, None]
    full = np.zeros(probes.size//2, bool)
    full[tree.query(shapely.points(probes.reshape(-1, 2)), predicate="intersects")[0]] = True
    p, m, far_p, far_m = full.reshape(-1, 3, 4).transpose(2, 0, 1)
    flags = np.zeros(len(a), np.uint8)
    flags[(~p & ~far_p & m).all(1)] = 1
    flags[(~m & ~far_m & p).all(1)] = 2
    flags[(p & m).all(1)] = 3
    return flags


def steps_between(walls, tops, face):
    """Where a house stands higher than the one it touches, its wall shows above the neighbour's roof. Returns the
    rows to keep, the height from which each shows, and its open side (1 or 2)."""
    rows = np.flatnonzero((face == 3) | (face == 0))
    rows = rows[np.hypot(walls[rows, 2] - walls[rows, 0], walls[rows, 3] - walls[rows, 1]) > .3]
    if not len(rows):
        return rows, np.zeros(0), np.zeros(0, int)
    w = walls[rows]
    d = w[:, 2:4] - w[:, :2]
    n = d[:, ::-1]*[1, -1]/np.linalg.norm(d, axis=1)[:, None]
    probes = (w[:, None, :2] + d[:, None]*np.array([.15, .5, .85])[None, :, None])[:, :, None] + n[:, None, None]*np.array([.2, -.2])[None, None, :, None]
    tree = shapely.STRtree(shapely.polygons(tops[:, :6].reshape(-1, 3, 2)))
    at, roof = tree.query(shapely.points(probes.reshape(-1, 2)), predicate="intersects")
    height, same = tops[roof, 6], np.abs(tops[roof, 6] - w[at//6, 6]) < .02
    own, other = np.zeros(len(w)*6, bool), np.zeros(len(w)*6)
    own[at[same]] = True
    np.maximum.at(other, at[~same], height[~same])
    own, other = own.reshape(-1, 3, 2), other.reshape(-1, 3, 2).min(1)
    mine = own.sum(1) >= 2
    side = np.where(mine[:, 1] & ~mine[:, 0], 1, np.where(mine[:, 0] & ~mine[:, 1], 2, 0))
    beside = np.where(side == 1, other[:, 0], other[:, 1])
    ok = (side > 0) & (w[:, 6] - beside > .4)
    return rows[ok], beside[ok], side[ok]


def fold(tops, taken):
    """Give the plain oblong houses of the old towns the tiled two-sided roofs that most of them have. This is a
    guess from the outline: the map rarely says what a roof looks like. Returns the flat triangles to leave out and the new ones."""
    mid = tops[:, :6].reshape(-1, 3, 2).mean(1)
    gap = np.min(np.hypot(mid[:, :1] - SQUARES[:, 0], mid[:, 1:] - SQUARES[:, 1])*SQUARES[:, 2], axis=1)
    drop, out = np.zeros(len(tops), bool), []
    for top in np.unique(tops[(gap < 700) & ~taken, 6]):
        who = np.flatnonzero(np.abs(tops[:, 6] - top) < .005)
        shape = shapely.union_all(shapely.polygons(tops[who, :6].reshape(-1, 3, 2)))
        if taken[who].any() or shape.geom_type != "Polygon" or not 16 < shape.area < 260:
            continue
        box = shapely.oriented_envelope(shape)
        if shape.area < .86*box.area or spread(np.array([top]))[0] > .84:
            continue
        p = shapely.get_coordinates(box)[:4]
        if np.hypot(*(p[1] - p[0])) < np.hypot(*(p[2] - p[1])):
            p = np.roll(p, -1, axis=0)
        long, wide = p[1] - p[0], p[3] - p[0]
        ll, lw = np.hypot(*long), np.hypot(*wide)
        if lw < 2.5 or lw > 12:
            continue
        rise, out_eave, out_end = min(.29*lw, 2.5), .55, .3
        a, b = long/ll, wide/lw
        low = top - out_eave*rise/(lw/2)
        eaves = [p[0] - a*out_end - b*out_eave, p[1] + a*out_end - b*out_eave, p[2] + a*out_end + b*out_eave, p[3] - a*out_end + b*out_eave]
        ridge = [p[0] + wide/2 - a*out_end, p[1] + wide/2 + a*out_end]
        v = lambda q, y: [q[0], y, q[1]]
        e, r, high = [v(q, low) for q in eaves], [v(q, top + rise) for q in ridge], top + rise
        faces = [e[0] + e[1] + r[1], e[0] + r[1] + r[0], e[2] + e[3] + r[0], e[2] + r[0] + r[1],
                 v(p[0], top) + v(p[3], top) + v(p[0] + wide/2, high), v(p[1], top) + v(p[2], top) + v(p[1] + wide/2, high)]
        drop[who] = True
        out += [f + [tops[who[0], 7]] for f in faces]
    return drop, np.array(out, float).reshape(-1, 10)


def bridges(blob, lanes, tree):
    """Decks from the object bake. It lays footbridges a little above the ground; one that crosses a road goes up
    to 5.2 m here, with a climb at each end. The height is made up: only the place of the bridge is mapped."""
    decks, raised, pos = [], [], 8
    way = np.vstack([np.gradient(p, axis=0) if len(p) > 1 else np.zeros_like(p) for p in lanes])
    way /= np.maximum(np.hypot(*way.T), 1e-6)[:, None]
    for _ in range(struct.unpack_from("<i", blob, 4)[0]):
        n, half, walkway = struct.unpack_from("<ifi", blob, pos)
        p = np.frombuffer(blob, "<f4", 3*n, pos + 12).reshape(-1, 3).astype(float)
        pos += 12 + 12*n
        if abs(p[:, 0].mean() - WEST - SIDE*COLUMNS/2) > SIDE*COLUMNS/2 or abs(p[:, 2].mean() - NORTH + SIDE*ROWS/2) > SIDE*ROWS/2:
            continue
        run = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p[:, [0, 2]], axis=0).T))])
        if walkway and run[-1] > 9:
            along = np.gradient(p[:, [0, 2]], axis=0)*[1, 1]
            along /= np.maximum(np.hypot(*along.T), 1e-6)[:, None]
            over = [abs(way[j] @ along[i]) < .6 for i, near in enumerate(tree.query_ball_point(p[:, [0, 2]], 1.2)) for j in near]
            if any(over):
                climb = min(4., .22*run[-1])
                lift = 5.2*np.clip(np.minimum(run, run[-1] - run)/climb, 0, 1)
                raised.append((half, p.copy(), lift))
                p[:, 1] += lift
        decks.append((half, walkway, p))
    return decks, raised


def lifted(xyz, half, p, lift):
    """Move the drawn deck and rails of a raised footbridge up with it; its posts stretch."""
    v = xyz.reshape(-1, 3).copy()
    ab = np.diff(p[:, [0, 2]], axis=0)
    size = np.maximum(np.hypot(*ab.T), 1e-6)
    rel = v[:, None, [0, 2]] - p[None, :-1, [0, 2]]
    t = np.clip((rel*ab).sum(2)/size**2, 0, 1)
    off = np.hypot(*np.moveaxis(rel - t[..., None]*ab, 2, 0))
    k = off.argmin(1)
    i = np.arange(len(v))
    top = p[k, 1] + t[i, k]*(p[k + 1, 1] - p[k, 1])
    hit = (off[i, k] < half + .3) & (v[:, 1] > top - .45) & (v[:, 1] < top + 1.6)
    v[hit, 1] += (lift[k] + t[i, k]*(lift[k + 1] - lift[k]))[hit]
    return v.reshape(-1, 3, 3)


def pitched(blob, where):
    """Pitched roofs (KTG1): for each tile the flat roof centres that they replace, and triangles with their finish."""
    out, pos = {}, 8
    for _ in range(struct.unpack_from("<i", blob, 4)[0]):
        cell, count = struct.unpack_from("<2i", blob, pos)
        pos += 8
        tile, flat, shapes = where(cell), [], []
        for _ in range(count):
            edges, tops, faces, style = struct.unpack_from("<4i", blob, pos)
            pos += 16 + 8*edges
            flat.append(np.frombuffer(blob, "<f4", 2*tops, pos).reshape(-1, 2))
            pos += 8*tops
            t = np.frombuffer(blob, "<f4", 9*faces, pos).reshape(-1, 9)
            pos += 36*faces
            shapes.append(np.column_stack([t, np.full(faces, style)]))
        if tile is not None and shapes:
            out[tile] = np.vstack(flat).astype(float), np.vstack(shapes).astype(float)
    return out


def built(x, z):
    """Points where a landmark model of the ride stands in place of the mapped house."""
    out = np.zeros(len(x), bool)
    for px, pz, w, d, turn in PALACES:
        a, dx, dz = np.radians(turn), x - px, z - pz
        out |= (abs(dx*np.cos(a) + dz*np.sin(a)) < w/2) & (abs(dz*np.cos(a) - dx*np.sin(a)) < d/2)
    return out


def finish(x, z, top, style):
    """One of sixteen painted fronts for a house; the same for all its walls because they share their top."""
    gap = np.min(np.hypot(x[:, None] - SQUARES[:, 0], z[:, None] - SQUARES[:, 1])*SQUARES[:, 2], axis=1)
    pick, other = spread(top, np.floor(gap/400))*10, spread(top)
    base = style % 8
    near, mid = gap < 260, (gap >= 260) & (gap < 620)
    base = np.where(near, np.where(pick < 7, 5, np.where(pick < 9, 0, 1)), base)
    base = np.where(mid & (pick < 6), np.where(pick < 4, 5, 0), base)
    return (base + 8*(other > .5)).astype(np.uint8)


class Temples:
    def __init__(self, items):
        self.items = [t for t in items if t["fill"] > .5 and min(t["w"], t["d"]) > 2.2]
        self.tree = cKDTree([(t["x"], t["z"]) for t in self.items])

    def inside(self, x, z, margin):
        out = np.zeros(len(x), bool)
        for i, near in enumerate(self.tree.query_ball_point(np.column_stack([x, z]), 30)):
            for k in near:
                t = self.items[k]
                a = np.radians(t["yaw"])
                dx, dz = x[i] - t["x"], z[i] - t["z"]
                if (abs(dx*np.cos(a) - dz*np.sin(a)) < t["w"]/2 + margin
                        and abs(dx*np.sin(a) + dz*np.cos(a)) < t["d"]/2 + margin):
                    out[i] = True
        return out


def trees(paint, xyz):
    """Mapped trees arrive as a bark cone and two crowns; return their spots and the triangles left over."""
    keep, found, i, n = np.ones(len(paint), bool), [], 0, len(paint)

    def run(at, colour, most):
        end = at
        while end < n and end - at < most and paint[end] == colour:
            end += 1
        return end

    for start in np.flatnonzero(paint == BARK):
        if start < i:
            continue
        a = run(start, BARK, 40)
        b = run(a, LEAF, 80)
        c = run(b, GRASS, 56)
        i = a
        if b - a < 40 or c - b < 20:
            continue
        cone = xyz[start:a].reshape(-1, 3)
        tall = np.clip((np.ptp(cone[:, 1]) - .3)/.45, 3, 24)
        found.append((cone[:, 0].mean(), cone[:, 1].min() + .25, cone[:, 2].mean(), tall))
        keep[start:c] = False
        i = c
    return found, keep


def steps(values):
    out = np.round(np.asarray(values)/STEP)
    if out.size and np.abs(out).max() > 32767:
        raise ValueError("position outside the tile's range")
    return out.astype("<i2")


def planes(array):
    """Store column by column: neighbouring numbers are alike and compress better."""
    array = np.ascontiguousarray(array)
    return array.T.tobytes()


def write_tile(path, parts):
    """KRT1: count of parts, then name (4 bytes), type letter, columns, rows for each, then their data."""
    head, body = b"", b""
    for name, array in parts.items():
        array = np.asarray(array)
        array = array.reshape(len(array), -1)
        raw = planes(array)
        raw += bytes(-len(raw) % 4)
        head += struct.pack("<4sccHI", name.encode().ljust(4), {"int16": b"h", "uint8": b"B"}[array.dtype.name], b"\0",
                            array.shape[1], len(array))
        body += raw
    path.write_bytes(gzip.compress(struct.pack("<4sI", b"KRT1", len(parts)) + head + body, 9, mtime=0))


def draw_map(path, quads, objects, palette, roofs, main):
    """The game's own map: 5 m a pixel, houses, water, green and roads from the same data as the city."""
    px = lambda p: [tuple(v) for v in (np.asarray(p).reshape(-1, 2)*[1, -1] + [-WEST, NORTH])/2.5]
    image = Image.new("RGB", (round(COLUMNS*SIDE/2.5), round(ROWS*SIDE/2.5)), "#16242f")
    pen = ImageDraw.Draw(image)
    for xyz, paint, dry in objects.values():
        for i, t in enumerate(xyz[:, [0, 2, 3, 5, 6, 8]]):
            r, g, b = (int(v) for v in palette[paint[i]][:3])
            if b > r + 25 and b >= g:
                pen.polygon(px(t), fill="#2f6f97")
            elif g > r + 8 and g > b + 8:
                pen.polygon(px(t), fill="#20503f")
    for t in roofs:
        pen.polygon(px(t), fill="#2b4253")
    for kind in (0, 1):
        for q in quads[kind]:
            big = kind == 0 and main.query(q.reshape(4, 2).mean(0))[0] < 9
            pen.polygon([px(q)[k] for k in (0, 1, 3, 2)], fill="#e3c27e" if big else "#8fa5b3")
    image.resize((image.width//2, image.height//2), Image.LANCZOS).save(path, quality=72, method=6)


def pack_models(street, out):
    """Copy the repeated models (trees, tanks, temples, parked and moving vehicles) out of the walkable squares."""
    data, models, paints = b"", [], {}
    wanted = {**{k: (0, 1) for k in (0, 1, 2, 4, 5)}, **{k: (1,) for k in (6, 7, 8, 9, 12, 13, 14, 15, 22, 23, 24, 26, 27, 28)},
              19: (0,), 20: (0,), 21: (1,), 52: (0,)}
    fleet = None
    for name in ("tridevi", "basantapur", "patan", "boudha", "swayambhu"):
        raw = gzip.decompress((street/f"{name}.kts.gz").read_bytes())
        n = struct.unpack_from("<i", raw, 4)[0]
        head, base = json.loads(raw[8:8 + n]), (8 + n + 3)//4*4

        def part(p):
            nonlocal data
            paint = json.dumps(head["materials"][p["m"]])
            new = {"m": paints.setdefault(paint, len(paints))}
            for key, size in (("p", 4), ("n", 1), ("uv", 4), ("i", 4)):
                at, count = p[key]
                new[key] = [len(data), count]
                data += raw[base + at:base + at + count*size]
                data += bytes(-len(data) % 4)
            return new

        if fleet is None:
            fleet = [[[part(p) for p in look] for look in kind] for kind in head["fleet"]]
        have = {}
        for m in head["models"]:
            have.setdefault(m["kind"], []).append(m)
        for kind, levels in list(wanted.items()):
            if kind not in have or len(have[kind]) < len(levels):
                continue
            order = sorted(have[kind], key=lambda m: -sum(p["i"][1] for p in m["parts"]))
            pick = order if len(levels) == 2 else order[-1:] if levels == (1,) else order[:1]
            if levels == (1,) and len(order) < 2 and name != "swayambhu" and kind not in (23, 26, 28):
                continue
            row = np.frombuffer(raw, "<f4", 7, base + pick[0]["at"][0])
            points = np.vstack([np.frombuffer(raw, "<f4", p["p"][1], base + p["p"][0]).reshape(-1, 3) for p in pick[0]["parts"]])
            models.append({"kind": kind, "lods": [[part(p) for p in m["parts"]] for m in pick],
                           "low": points.min(0).round(3).tolist(), "high": points.max(0).round(3).tolist(), "scale": row[4:].round(3).tolist()})
            del wanted[kind]
    if wanted:
        raise ValueError(f"models not found: {sorted(wanted)}")
    head = json.dumps({"materials": [json.loads(p) for p in paints], "models": models, "fleet": fleet}).encode()
    head += b" "*(-len(head) % 4)
    (out/"models.bin.gz").write_bytes(gzip.compress(struct.pack("<4si", b"KTS1", len(head)) + head + data, 9, mtime=0))
    for m in models:
        print(m["kind"], m["low"], m["high"], m["scale"], [sum(p["i"][1] for p in l)//3 for l in m["lods"]])


def main(source, out):
    source, out = Path(source), Path(out)
    (out/"tiles").mkdir(parents=True, exist_ok=True)
    region = source/"ride"
    east = source/"east"
    project = Transformer.from_crs(4326, 32645, always_xy=True)
    local = lambda p: np.column_stack(project.transform(*np.asarray(p, float)[:, :2].T)) - [334488.94, 3066643.29]
    holy = json.loads((source/"temples.json").read_text(encoding="utf-8"))["items"]
    for line in (east/"holy.jsonl").open():
        ident, _, levels, _, ring = json.loads(line)
        shape = shapely.Polygon(local(ring))
        if shape.centroid.x < 6176 or not shape.is_valid:
            continue
        box = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shape))
        u, v = box[1] - box[0], box[2] - box[1]
        holy.append({"x": shape.centroid.x, "z": shape.centroid.y, "w": float(np.hypot(*u)), "d": float(np.hypot(*v)), "yaw": float(np.degrees(np.arctan2(-u[1], u[0]))),
                     "area": shape.area, "fill": shape.area/max(1, np.hypot(*u)*np.hypot(*v)), "levels": float(levels) if levels and levels.replace(".", "").isdigit() else 0, "osm": ident})
    temples = Temples(holy)

    blob, exposure, pos = (source/"exposure.bin").read_bytes(), {}, 36
    while pos < len(blob) - 32:
        tile, n = struct.unpack_from("<2i", blob, pos)
        exposure[tile//CORE*COLUMNS + tile % CORE] = np.frombuffer(blob, np.uint8, n, pos + 8)
        pos += 8 + n

    quads = {0: [], 1: [], 2: []}
    blob, pos, had = b"".join((f/"streets.bin").read_bytes() for f in (region, east)), 0, set()
    while pos < len(blob):
        cell, kind, n = struct.unpack_from("<3i", blob, pos)
        if (cell, kind) in had:
            pos += 12 + 32*n
            continue
        had.add((cell, kind))
        quads[kind].append(np.frombuffer(blob, "<f4", n*8, pos + 12).reshape(n, 8).astype(float))
        pos += 12 + 32*n
    roads = {}
    for kind, list_ in quads.items():
        q = np.vstack(list_)
        mid = q.reshape(-1, 4, 2).mean(1)
        col = np.floor((mid[:, 0] - WEST)/SIDE).astype(int)
        row = np.floor((NORTH - mid[:, 1])/SIDE).astype(int)
        ok = (col >= 0) & (col < COLUMNS) & (row >= 0) & (row < ROWS)
        tile = np.where(ok, row*COLUMNS + col, -1)
        order = np.argsort(tile, kind="stable")
        cuts = np.searchsorted(tile[order], np.arange(COLUMNS*ROWS + 1))
        for t in range(COLUMNS*ROWS):
            roads[kind, t] = q[order[cuts[t]:cuts[t + 1]]]
    markings = np.vstack(quads[2]).reshape(-1, 4, 2).mean(1)

    objects = {}
    for folder in (region, east):
      blob = (folder/"objects.bin").read_bytes()
      colours = struct.unpack_from("<i", blob)[0]
      palette = np.frombuffer(blob, np.uint8, colours*4, 4).reshape(-1, 4)
      pos = 4 + 4*colours
      while pos < len(blob):
          cell, dry, wet = struct.unpack_from("<3i", blob, pos)
          raw = np.frombuffer(blob, "<f4", (dry + wet)*10, pos + 12).reshape(-1, 10)
          objects[(cell//84 - 24)*COLUMNS + cell % 84 - 18] = raw[:, :9].astype(float), raw[:, 9].copy().view("<i4"), dry
          pos += 12 + 40*(dry + wet)

    details, blob, pos = {}, (region/"details.bin").read_bytes() + (east/"details.bin").read_bytes(), 0
    while pos < len(blob):
        cell, n = struct.unpack_from("<2i", blob, pos)
        row, col = divmod(cell, 168)
        details.setdefault((row//2 - 24)*COLUMNS + col//2 - 18, []).append(np.frombuffer(blob, "<f4", 8*n, pos + 8).reshape(n, 8))
        pos += 8 + 32*n

    houses, blob, pos = {}, (east/"buildings.bin").read_bytes(), 0
    while pos < len(blob):
        cell, nw, nr = struct.unpack_from("<3i", blob, pos)
        raw = np.frombuffer(blob, "<f4", 8*(nw + nr), pos + 12).reshape(-1, 8).astype(float)
        houses[(cell//84 - 24)*COLUMNS + cell % 84 - 18] = raw[:nw].copy(), raw[nw:].copy()
        pos += 12 + 32*(nw + nr)
    covered = shapely.STRtree(shapely.polygons(np.vstack([r[:, :6] for _, r in houses.values()]).reshape(-1, 3, 2)))
    for tile in houses:
        exposure[tile] = outdoors(houses[tile][0], covered)
    slopes = pitched((east/"ridges.bin").read_bytes(), lambda cell: cell//CORE*COLUMNS + cell % CORE)
    slopes |= {k: v for k, v in pitched((east/"gables.bin").read_bytes(), lambda cell: (cell//84 - 24)*COLUMNS + cell % 84 - 18
               if 43 <= cell % 84 < 56 and 24 <= cell//84 < 45 else None).items()}

    blob = (region/"surface.bin").read_bytes()
    nx, nz, x0, z0 = struct.unpack_from("<2i2f", blob, 4)
    dem = np.frombuffer(blob, "<f4", (nx + 1)*(nz + 1), 20).reshape(nz + 1, nx + 1).astype(float)
    print("surface", nx, nz, x0, z0, dem.min(), dem.max())

    blob = gzip.decompress((source/"navigation.bin.gz").read_bytes())
    n, pos, lanes, lines, follow = struct.unpack_from("<i", blob, 4)[0], 8, [], [], []
    for _ in range(n):
        inner_, k, e = struct.unpack_from("<BHH", blob, pos)
        pts = np.frombuffer(blob, "<f4", 2*k, pos + 5).reshape(k, 2)*[1, -1]
        lines.append(pts)
        follow.append(np.frombuffer(blob, "<i4", e, pos + 5 + 8*k))
        lanes.append((inner_, k, e))
        pos += 5 + 8*k + 4*e
    wide = lines[0].shape  # every lane is a list of points, x east and z south
    lines, lanes, follow, grade = east_lanes(east/"roads.jsonl", local, lines, lanes, follow, 6176 + SIDE*13)
    print("lanes with the east", len(lines), wide)
    # Some outlines cross a mapped lane: passages under houses, and small errors. Such walls start above the lane.
    dense = []
    for p in lines:
        length = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        at = np.arange(0, length[-1] + .5, .5)
        dense.append(np.column_stack([np.interp(at, length, p[:, 0]), -np.interp(at, length, p[:, 1])]))
    lane_points = cKDTree(np.vstack(dense))

    decks, raised = bridges((east/"bridges.bin").read_bytes(), dense, lane_points)
    tops_seen = []
    total, count = 0, dict(walls=0, roofs=0, roads=0, things=0, trees=0, houses=0)
    for tile in range(COLUMNS*ROWS):
        cx, cz = origin(tile)
        west = int((cx - x0)/30)
        base = float(np.round(dem[int((z0 - cz)/30), west]))
        place = lambda x, z: np.column_stack([steps(x - cx), steps(cz - z)])
        parts = {"base": np.array([[base]]).astype("<i2")}
        file = source/"tiles"/f"{tile//COLUMNS*CORE + tile % COLUMNS}.bin"
        if tile in houses or tile % COLUMNS < CORE and file.exists():
            walls, tops = houses[tile] if tile in houses else decode(file.read_bytes())
            face = exposure[tile]
            if len(face) != len(walls):
                raise ValueError(f"stale exposure for tile {tile}")
            count["houses"] += len(np.unique(walls[:, 6]))
            mx, mz = (walls[:, 0] + walls[:, 2])/2, (walls[:, 1] + walls[:, 3])/2
            drop = (face == 3) | (face == 0) | (np.hypot(walls[:, 2] - walls[:, 0], walls[:, 3] - walls[:, 1]) < .06)
            kept, foot, side = steps_between(walls, tops, face)
            walls, face = walls.copy(), face.copy()
            drop[kept], face[kept] = False, side
            walls[kept, 4] = np.maximum(walls[kept, 4], foot)
            walls[kept, 5] = np.maximum(walls[kept, 5], foot)
            count["walls above a neighbour"] = count.get("walls above a neighbour", 0) + len(kept)
            drop |= temples.inside(mx, mz, .35) | built(mx, mz)
            for x, z, r in PROXIES:
                drop |= np.hypot(mx - x, mz - z) < r
            w = walls[~drop]
            flip = face[~drop] == 2  # from left to right as seen from outside
            a, b = np.where(flip[:, None], w[:, [2, 3]], w[:, :2]), np.where(flip[:, None], w[:, :2], w[:, [2, 3]])
            look = finish(w[:, 0], w[:, 1], w[:, 6], w[:, 7].astype(int))
            parts["wall"] = np.column_stack([place(a[:, 0], a[:, 1]), place(b[:, 0], b[:, 1]),
                                             steps(np.minimum(w[:, 4], w[:, 5]) - base), steps(w[:, 6] - base)])
            over = np.zeros(len(w), bool)
            long = np.hypot(*(b - a).T)
            for bits in np.unique(np.ceil(long/.5).astype(int)):  # walls of like length together
                who = np.flatnonzero(np.ceil(long/.5).astype(int) == bits)
                share = np.linspace(0, 1, bits + 1)[None, :, None]
                points = a[who][:, None]*(1 - share) + b[who][:, None]*share
                far = lane_points.query(points.reshape(-1, 2), distance_upper_bound=.85, workers=-1)[0]
                over[who] = (far.reshape(len(who), -1) < .85).any(1)
            parts["look"] = (look + 32*over).astype(np.uint8)[:, None]
            count["over lanes"] = count.get("over lanes", 0) + int(over.sum())
            x, z = tops[:, [0, 2, 4]], tops[:, [1, 3, 5]]
            drop = temples.inside(x.mean(1), z.mean(1), .1) | built(x.mean(1), z.mean(1))
            for px, pz, r in PROXIES:
                drop |= np.hypot(x.mean(1) - px, z.mean(1) - pz) < r
            shapes = np.zeros((0, 10))
            if tile in slopes:  # flat roofs that a pitched one replaces
                flat, shapes = slopes[tile]
                drop |= cKDTree(flat).query(np.column_stack([x.mean(1), z.mean(1)]))[0] < .02
            folded, more = fold(tops, drop)
            count["folded roofs"] = count.get("folded roofs", 0) + len(more)//6
            drop |= folded
            shapes = np.vstack([shapes, more])
            if len(shapes):
                keep = ~temples.inside(shapes[:, [0, 3, 6]].mean(1), shapes[:, [2, 5, 8]].mean(1), .4)
                for px, pz, r in PROXIES:
                    keep &= np.hypot(shapes[:, 0] - px, shapes[:, 2] - pz) > r
                shapes = shapes[keep]
                parts["rid"] = np.hstack([np.column_stack([place(shapes[:, 3*i], shapes[:, 3*i + 2]), steps(shapes[:, 3*i + 1] - base)]) for i in range(3)])
                parts["sty"] = np.column_stack([finish(shapes[:, 0], shapes[:, 2], shapes[:, [1, 4, 7]].min(1), shapes[:, 9].astype(int)), shapes[:, 9].astype(int)//8]).astype(np.uint8)
                if not len(shapes):
                    del parts["rid"], parts["sty"]
                count["slopes"] = count.get("slopes", 0) + len(shapes)
            x, z, tops = x[~drop], z[~drop], tops[~drop]
            turn = (x[:, 1] - x[:, 0])*(z[:, 2] - z[:, 0]) - (z[:, 1] - z[:, 0])*(x[:, 2] - x[:, 0]) < 0
            x[turn], z[turn] = x[turn][:, [0, 2, 1]], z[turn][:, [0, 2, 1]]  # anticlockwise from above
            parts["roof"] = np.column_stack([np.hstack([place(x[:, i], z[:, i]) for i in range(3)]), steps(tops[:, 6] - base)])
            parts["tile"] = (tops[:, 7].astype(int)//8).astype(np.uint8)[:, None]
            count["walls"] += len(w)
            count["roofs"] += len(x)
            tops_seen.append(tops[:, :6])
        for kind, name in ((0, "road"), (1, "path"), (2, "line")):
            q = roads[kind, tile]
            if not len(q):
                continue
            s = np.hstack([place(q[:, 2*i], q[:, 2*i + 1]) for i in range(4)]).astype(int)
            ends = np.zeros_like(s[:, :4])
            ends[1:] = s[:-1, 4:]
            s = np.hstack([s[:, :4] - ends, s[:, 4:] - s[:, :4]])  # a strip mostly starts where the last quad ended
            parts[name] = ((s + 32768) % 65536 - 32768).astype("<i2")
            count["roads"] += len(q)
        green = []
        if tile in objects:
            xyz, paint, dry = objects[tile]
            found, keep = trees(paint[:dry], xyz[:dry].reshape(-1, 3, 3))
            green += [(x, z, y, t) for x, y, z, t in found]
            keep = np.concatenate([keep, np.ones(len(paint) - dry, bool)])
            wet = np.arange(len(paint)) >= dry
            xyz, paint, wet = xyz[keep].reshape(-1, 3, 3), paint[keep], wet[keep]
            inside = (np.abs(xyz[:, :, 0] - cx).max(1) < 640) & (np.abs(xyz[:, :, 2] - cz).max(1) < 640)
            xyz, paint, wet = xyz[inside], paint[inside], wet[inside]
            for half, p, lift in raised:
                if np.hypot(p[:, 0].mean() - cx, p[:, 2].mean() - cz) < 700:
                    xyz = lifted(xyz, half, p, lift)
            if len(xyz):
                parts["obj"] = np.hstack([np.column_stack([place(xyz[:, i, 0], xyz[:, i, 2]), steps(np.clip(xyz[:, i, 1] - base, -600, 600))]) for i in range(3)])
                parts["dye"] = np.column_stack([paint, wet]).astype(np.uint8)
                count["things"] += len(xyz)
        if green:
            g = np.array(green)
            parts["tree"] = np.column_stack([place(g[:, 0], g[:, 1]), steps(g[:, 2] - base), steps(g[:, 3])])
            count["trees"] += len(g)
        if tile in details:
            d = np.vstack(details[tile]).astype(float)
            d = d[(np.abs(d[:, 1] - cx) < 600) & (np.abs(d[:, 2] - cz) < 600)]
            parts["side"] = np.column_stack([place(d[:, 1], d[:, 2]), steps(d[:, 3]*100), steps(-d[:, 4]*100), d[:, 0].astype("<i2")])
        write_tile(out/"tiles"/f"{tile}.bin.gz", parts)
        total += (out/"tiles"/f"{tile}.bin.gz").stat().st_size
    (out/"bridges.bin.gz").write_bytes(gzip.compress(struct.pack("<4si", b"KRB1", len(decks)) + b"".join(
        struct.pack("<ifi", len(p), half, walkway) + np.round(p*[1, 1, -1], 2).astype("<f4").tobytes() for half, walkway, p in decks), 9, mtime=0))
    print("bridges", len(decks), "footbridges raised over roads", len(raised))
    print(count, "tiles MB", round(total/1e6, 1))

    draw_map(out/"map.webp", {k: np.vstack(v) for k, v in quads.items()}, objects, palette, np.vstack(tops_seen), cKDTree(markings))

    # Land heights: 30 m over the core and 120 m further out, in steps of 2 cm and 20 cm.
    i0, j0 = round((WEST - x0)/30) - 2, round((z0 - NORTH)/30) - 2
    ni, nj = COLUMNS*16 + 5, ROWS*16 + 5
    inner = dem[j0:j0 + nj, i0:i0 + ni]
    outer = dem[::4, ::4]
    low = float(np.floor(dem.min()))
    flat = lambda g, s: np.diff(np.round((g - low)/s).astype(int), axis=1, prepend=0).astype("<i4")
    fine, rough = flat(inner, STEP), flat(outer, .2)
    fine[1:, 0] = np.diff(np.cumsum(fine, 1)[:, 0])
    rough[1:, 0] = np.diff(np.cumsum(rough, 1)[:, 0])
    land = struct.pack("<4s4i3f2i3f", b"KRL1", ni, nj, 30, 0, x0 + 30*i0, z0 - 30*j0, low, outer.shape[1], outer.shape[0], 120., x0, z0)
    (out/"land.bin.gz").write_bytes(gzip.compress(land + planes(fine.reshape(-1, 1)) + planes(rough.reshape(-1, 1)), 9, mtime=0))

    Image.MAX_IMAGE_PIXELS = None
    photo = Image.open(region/"satellite.jpg").convert("RGB")
    sx, sz = photo.width/(30*nx), photo.height/(30*nz)
    box = [30*i0*sx, 30*j0*sz, 30*(i0 + ni - 1)*sx, 30*(j0 + nj - 1)*sz]
    photo.crop([round(v) for v in box]).resize((3072, 1704), Image.LANCZOS).save(out/"ground.webp", quality=80)
    photo.resize((1344, 1216), Image.LANCZOS).save(out/"far.webp", quality=80)

    # Lanes with their street's name, from the same graph as the route map.
    blob = (region/"street-names.bin").read_bytes()
    n, m = struct.unpack_from("<2i", blob, 4)
    names, pos = [], 12
    for _ in range(n):
        names.append(blob[pos + 1:pos + 1 + blob[pos]].decode("ascii"))
        pos += 1 + blob[pos]
    seg = np.frombuffer(blob, np.dtype([("id", "<i4"), ("p", "<f4", 4)]), m, pos)
    spots, labels = [], []
    for s in seg:
        x, z, u, v = s["p"]
        if max(x, u) < -6400 or min(x, u) > 13000 or max(z, v) < -7000 or min(z, v) > 4000:
            continue
        k = max(2, int(np.hypot(u - x, v - z)/8) + 1)
        spots.append(np.column_stack([np.linspace(x, u, k), np.linspace(z, v, k)]))
        labels += [s["id"]]*k
    n = len(lines)
    near, labels, lined = cKDTree(np.vstack(spots)), np.array(labels), cKDTree(markings)
    mid = np.array([p[len(p)//2 - 1:len(p)//2 + 1].mean(0) for p in lines])*[1, -1]
    far, who = near.query(mid)
    used = {}
    name = np.array([used.setdefault(int(labels[w]), len(used) + 1) if f < 9 else 0 for f, w in zip(far, who)])
    main_road = (lined.query(mid)[0] < 7) | (grade > 0)
    points = np.round(np.vstack(lines)/.05).astype(int)
    first = np.cumsum([0] + [k for _, k, _ in lanes[:-1]])
    delta = np.diff(points, axis=0, prepend=np.zeros((1, 2), int))
    head = json.dumps({"lanes": n, "points": len(points), "links": sum(e for *_, e in lanes), "names": [names[k] for k in used]}).encode()
    head += b" "*(-len(head) % 4)
    lanes = np.array(lanes)
    body = planes(lanes[:, 1:].astype("<u2")) + planes(name.astype("<u2").reshape(-1, 1))
    body += bytes(-len(body) % 4) + planes(delta.astype("<i4")) + (np.concatenate(follow) - np.repeat(np.arange(n), lanes[:, 2])).astype("<i4").tobytes()
    body += (lanes[:, 0] + 2*main_road).astype(np.uint8).tobytes()
    (out/"lanes.bin.gz").write_bytes(gzip.compress(struct.pack("<4sI", b"KRN1", len(head)) + head + body, 9, mtime=0))
    print("lanes", n, "points", len(points), "named", int((name > 0).sum()), "main", int(main_road.sum()), first[-1])

    places = json.loads((source/"places.json").read_text(encoding="utf-8"))["places"]
    keep = [[p["name"], p["ne"], p["category"], round(p["x"], 1), round(-p["z"], 1), p.get("aliases", "")] for p in places]
    extra = local([e[3:] for e in EAST])
    keep = [k for k in keep if k[2] != "Street"] + [[*e[:3], round(x, 1), round(-z, 1), ""] for e, (x, z) in zip(EAST, extra)] + [k for k in keep if k[2] == "Street"]
    known = {k[0] for k in keep}
    streets = {}
    for s in seg:
        x, z, u, v = s["p"]
        if 6176 < (x + u)/2 < WEST + SIDE*COLUMNS and NORTH - SIDE*ROWS < (z + v)/2 < NORTH and names[s["id"]] not in known:
            streets.setdefault(names[s["id"]], []).append((np.hypot(u - x, v - z), (x + u)/2, (z + v)/2))
    keep += [[k, "", "Street", round(float(max(v)[1]), 1), round(-float(max(v)[2]), 1), ""] for k, v in sorted(streets.items())]
    print("places", sum(k[2] != "Street" for k in keep), "streets", sum(k[2] == "Street" for k in keep))
    (out/"places.json.gz").write_bytes(gzip.compress(json.dumps({
        "places": keep, "colours": [[int(v) for v in c[:3]] for c in palette],
        "temples": [[round(t["x"], 2), round(-t["z"], 2), round(t["w"], 2), round(t["d"], 2), round(t["yaw"], 1), t["levels"], round(t["area"])] for t in temples.items],
        "tile": {"side": SIDE, "columns": COLUMNS, "rows": ROWS, "west": origin(0)[0], "north": -origin(0)[1],
                 "ids": sorted(int(p.name.split(".")[0]) for p in (out/"tiles").glob("*.bin.gz"))}}, ensure_ascii=False).encode(), 9, mtime=0))
    pack_models(out.parent/"street", out)
    for f in sorted(out.glob("*")):
        if f.is_file():
            print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main(*sys.argv[1:])
