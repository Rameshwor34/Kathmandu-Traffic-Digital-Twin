"""Pack the 120 km2 core as small streamed tiles for the browser ride (viewer/ride).

python scripts/pack_ride_web.py <folder> <site/ride>
<folder> holds the Core120 bake (tiles/, exposure.bin, temples.json, places.json) and ride/ with the regional
streets.bin, objects.bin, details.bin, surface.bin, street-names.bin and satellite.jpg, plus navigation.bin.gz.

Positions in a tile are int16 steps of 2 cm from the tile's centre, x east and z south. Outlines and road surfaces
come from OpenStreetMap. Heights are mostly estimated, and wall finishes, shops and trees along roads are illustrative.
"""
import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

STEP = 0.02
SIDE = 480.0
WEST, NORTH = -5823.94, 3331.71  # corner of the core, in the project's local metres
SQUARES = np.array([[-1420, -1075], [318, -4500]], float)  # old durbar squares: more brick and timber around them
PROXIES = [(4031.07, 778.49, 49.2), (-911.0, -1472.73, 8.0), (-3036.56, 151.74, 14.0)]
GRASS, LEAF, BARK = 8, 9, 10


def origin(tile):
    """Centre of a tile, x east and z north. Tiles run west to east in 25 columns, then north to south."""
    return WEST + SIDE*(tile % 25 + .5), NORTH - SIDE*(tile//25 + .5)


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


def finish(x, z, top, style):
    """One of sixteen painted fronts for a house; the same for all its walls because they share their top."""
    gap = np.min(np.hypot(x[:, None] - SQUARES[:, 0], z[:, None] - SQUARES[:, 1]), axis=1)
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
    temples = Temples(json.loads((source/"temples.json").read_text(encoding="utf-8"))["items"])

    blob, exposure, pos = (source/"exposure.bin").read_bytes(), {}, 36
    while pos < len(blob) - 32:
        tile, n = struct.unpack_from("<2i", blob, pos)
        exposure[tile] = np.frombuffer(blob, np.uint8, n, pos + 8)
        pos += 8 + n

    quads = {0: [], 1: [], 2: []}
    blob, pos = (region/"streets.bin").read_bytes(), 0
    while pos < len(blob):
        _, kind, n = struct.unpack_from("<3i", blob, pos)
        quads[kind].append(np.frombuffer(blob, "<f4", n*8, pos + 12).reshape(n, 8).astype(float))
        pos += 12 + 32*n
    roads = {}
    for kind, list_ in quads.items():
        q = np.vstack(list_)
        mid = q.reshape(-1, 4, 2).mean(1)
        col = np.floor((mid[:, 0] - WEST)/SIDE).astype(int)
        row = np.floor((NORTH - mid[:, 1])/SIDE).astype(int)
        ok = (col >= 0) & (col < 25) & (row >= 0) & (row < 21)
        tile = np.where(ok, row*25 + col, -1)
        order = np.argsort(tile, kind="stable")
        cuts = np.searchsorted(tile[order], np.arange(526))
        for t in range(525):
            roads[kind, t] = q[order[cuts[t]:cuts[t + 1]]]
    markings = np.vstack(quads[2]).reshape(-1, 4, 2).mean(1)

    objects, blob = {}, (region/"objects.bin").read_bytes()
    colours = struct.unpack_from("<i", blob)[0]
    palette = np.frombuffer(blob, np.uint8, colours*4, 4).reshape(-1, 4)
    pos = 4 + 4*colours
    while pos < len(blob):
        cell, dry, wet = struct.unpack_from("<3i", blob, pos)
        raw = np.frombuffer(blob, "<f4", (dry + wet)*10, pos + 12).reshape(-1, 10)
        objects[(cell//84 - 24)*25 + cell % 84 - 18] = raw[:, :9].astype(float), raw[:, 9].copy().view("<i4"), dry
        pos += 12 + 40*(dry + wet)

    details, blob, pos = {}, (region/"details.bin").read_bytes(), 0
    while pos < len(blob):
        cell, n = struct.unpack_from("<2i", blob, pos)
        row, col = divmod(cell, 168)
        details.setdefault((row//2 - 24)*25 + col//2 - 18, []).append(np.frombuffer(blob, "<f4", 8*n, pos + 8).reshape(n, 8))
        pos += 8 + 32*n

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
    # Some outlines cross a mapped lane: passages under houses, and small errors. Such walls start above the lane.
    dense = []
    for p in lines:
        length = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
        at = np.arange(0, length[-1] + .5, .5)
        dense.append(np.column_stack([np.interp(at, length, p[:, 0]), -np.interp(at, length, p[:, 1])]))
    lane_points = cKDTree(np.vstack(dense))

    total, count = 0, dict(walls=0, roofs=0, roads=0, things=0, trees=0, houses=0)
    for tile in range(525):
        cx, cz = origin(tile)
        west = int((cx - x0)/30)
        base = float(np.round(dem[int((z0 - cz)/30), west]))
        place = lambda x, z: np.column_stack([steps(x - cx), steps(cz - z)])
        parts = {"base": np.array([[base]]).astype("<i2")}
        file = source/"tiles"/f"{tile}.bin"
        if file.exists():
            walls, tops = decode(file.read_bytes())
            face = exposure[tile]
            if len(face) != len(walls):
                raise ValueError(f"stale exposure for tile {tile}")
            count["houses"] += len(np.unique(walls[:, 6]))
            mx, mz = (walls[:, 0] + walls[:, 2])/2, (walls[:, 1] + walls[:, 3])/2
            drop = (face == 3) | (face == 0) | (np.hypot(walls[:, 2] - walls[:, 0], walls[:, 3] - walls[:, 1]) < .06)
            drop |= temples.inside(mx, mz, .35)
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
            drop = temples.inside(x.mean(1), z.mean(1), .1)
            for px, pz, r in PROXIES:
                drop |= np.hypot(x.mean(1) - px, z.mean(1) - pz) < r
            x, z, tops = x[~drop], z[~drop], tops[~drop]
            turn = (x[:, 1] - x[:, 0])*(z[:, 2] - z[:, 0]) - (z[:, 1] - z[:, 0])*(x[:, 2] - x[:, 0]) < 0
            x[turn], z[turn] = x[turn][:, [0, 2, 1]], z[turn][:, [0, 2, 1]]  # anticlockwise from above
            parts["roof"] = np.column_stack([np.hstack([place(x[:, i], z[:, i]) for i in range(3)]), steps(tops[:, 6] - base)])
            parts["tile"] = (tops[:, 7].astype(int)//8).astype(np.uint8)[:, None]
            count["walls"] += len(w)
            count["roofs"] += len(x)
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
    print(count, "tiles MB", round(total/1e6, 1))

    # Land heights: 30 m over the core and 120 m further out, in steps of 2 cm and 20 cm.
    i0, j0 = round((WEST - x0)/30) - 2, round((z0 - NORTH)/30) - 2
    ni, nj = 25*16 + 5, 21*16 + 5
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
    photo.crop([round(v) for v in box]).resize((2048, 1704), Image.LANCZOS).save(out/"ground.webp", quality=80)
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
        if max(x, u) < -6400 or min(x, u) > 6400 or max(z, v) < -7000 or min(z, v) > 4000:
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
    main_road = lined.query(mid)[0] < 7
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
    (out/"places.json.gz").write_bytes(gzip.compress(json.dumps({
        "places": keep, "colours": [[int(v) for v in c[:3]] for c in palette],
        "temples": [[round(t["x"], 2), round(-t["z"], 2), round(t["w"], 2), round(t["d"], 2), round(t["yaw"], 1), t["levels"], round(t["area"])] for t in temples.items],
        "tile": {"side": SIDE, "columns": 25, "rows": 21, "west": origin(0)[0], "north": -origin(0)[1]}}, ensure_ascii=False).encode(), 9, mtime=0))
    pack_models(out.parent/"street", out)
    for f in sorted(out.glob("*")):
        if f.is_file():
            print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main(*sys.argv[1:])
