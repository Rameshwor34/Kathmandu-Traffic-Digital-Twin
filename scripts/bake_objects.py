"""Turn mapped OSM objects into streamed geometry for the Unity explorer.

Positions, footprints and lines come from OpenStreetMap. Heights use tags where mapped and assumed values elsewhere, and
the shapes are simple stand-ins (see docs/M20-M21.md). Needs numpy, shapely and pyproj.

    python scripts/bake_objects.py OBJECTS.jsonl VALLEY_FOLDER REPORT.json
"""
from collections import Counter, defaultdict
import json
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np
from pyproj import Transformer
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box as rectangle
from shapely.ops import linemerge

ORIGIN = (334488.94, 3066643.29)
SIZE, COLUMNS, ROWS = 480, 84, 76
PALETTE = {  # name: sRGB
    "concrete": (176, 172, 164), "asphalt": (62, 64, 68), "white": (238, 238, 232), "brick": (158, 84, 60), "steel": (150, 156, 160),
    "dark": (44, 46, 50), "tank": (28, 30, 33), "panel": (28, 52, 96), "grass": (92, 122, 62), "leaf": (66, 102, 48), "bark": (92, 70, 50),
    "gold": (212, 168, 60), "red": (176, 44, 40), "stone": (150, 144, 134), "timber": (104, 66, 42), "tile": (146, 82, 58),
    "tile_blue": (120, 170, 196), "court": (62, 116, 92), "clay": (176, 98, 62), "sand": (196, 180, 144), "play": (198, 134, 74),
    "yellow": (226, 186, 52), "plaster": (222, 212, 192), "blue": (52, 104, 168), "gravel": (140, 136, 128), "bronze": (112, 88, 56),
    "water": (58, 106, 112), "pool": (72, 176, 200),
}
COLOR = {name: i for i, name in enumerate(PALETTE)}
WATERS = ("water", "pool")
WIDTHS = dict(motorway=10, trunk=9, primary=8, secondary=7, tertiary=6, residential=4.5, service=3.5, unclassified=4,
              living_street=4, road=4, track=3, pedestrian=4)


def number(raw, default, low, high):
    found = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:m|metres|meters)?\s*", raw or "")
    return min(high, max(low, float(found[1]))) if found else default


class Ground:
    def __init__(self, folder):
        with (folder / "surface.bin").open("rb") as f:
            magic, self.nx, self.nz, self.west, self.north = struct.unpack("<4s2i2f", f.read(20))
            if magic != b"KTV1":
                raise ValueError("terrain version")
            self.h = np.fromfile(f, "<f4", (self.nx + 1) * (self.nz + 1)).reshape(self.nz + 1, self.nx + 1)

    def __call__(self, x, z):
        """Same triangles as RegionalWorld.Height."""
        u, v = (np.asarray(x, float) - self.west) / 30, (self.north - np.asarray(z, float)) / 30
        i = np.clip(np.floor(u), 0, self.nx - 1).astype(int)
        j = np.clip(np.floor(v), 0, self.nz - 1).astype(int)
        a, b, h = u - i, v - j, self.h
        return np.where(a + b <= 1, h[j, i] * (1 - a - b) + h[j, i + 1] * a + h[j + 1, i] * b,
                        h[j + 1, i + 1] * (a + b - 1) + h[j + 1, i] * (1 - a) + h[j, i + 1] * (1 - b))

    def pieces(self, shape):
        """Cut a polygon along the terrain's own triangles, so a draped surface cannot cut through the ground."""
        x0, z0, x1, z1 = shape.bounds
        for i in range(int((x0 - self.west) // 30), int((x1 - self.west) // 30) + 1):
            for j in range(int((self.north - z1) // 30), int((self.north - z0) // 30) + 1):
                a, b = self.west + 30 * i, self.north - 30 * j
                for corners in (((a, b), (a + 30, b), (a, b - 30)), ((a + 30, b), (a + 30, b - 30), (a, b - 30))):
                    yield from polygons(shape.intersection(Polygon(corners)))


def polygons(shape, smallest=.01):
    if isinstance(shape, Polygon):
        shape = [shape]
    else:
        shape = getattr(shape, "geoms", [])
    return [p for p in shape if isinstance(p, Polygon) and p.area > smallest]


def flat_triangles(polygon):
    mesh = shapely.constrained_delaunay_triangles(polygon)
    return np.array([list(t.exterior.coords)[:3] for t in mesh.geoms if t.area > 1e-6]).reshape(-1, 3, 2)


def face(triangles, outward):
    """Wind triangles so that Unity sees them from the outward side (cross product of the edges points outward)."""
    t = np.asarray(triangles, float).reshape(-1, 3, 3).copy()
    normal = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    turn = np.einsum("ij,ij->i", normal, np.broadcast_to(outward, normal.shape)) < 0
    t[turn] = t[turn][:, ::-1]
    return t


def solid(triangles):
    """Wind the faces of a convex solid outward."""
    t = np.asarray(triangles, float).reshape(-1, 3, 3)
    return face(t, t.mean(axis=1) - t.reshape(-1, 3).mean(axis=0))


def quad(a, b, c, d):
    return [[a, b, c], [a, c, d]]


def rings(lower, upper, caps=True):
    """Solid between two rings with the same number of points."""
    n, out = len(lower), []
    for i in range(n):
        out += quad(lower[i], upper[i], upper[(i + 1) % n], lower[(i + 1) % n])
    if caps:
        for ring in (lower, upper):
            out += [[ring[0], ring[i], ring[i + 1]] for i in range(1, n - 1)]
    out = np.array(out, float)
    area = np.linalg.norm(np.cross(out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]), axis=1)
    return solid(out[area > 1e-9])


def disc(x, z, y, r, n, turn=0.):
    a = np.arange(n) * 2 * np.pi / n + turn
    return np.column_stack([x + r * np.cos(a), np.full(n, y), z + r * np.sin(a)])


def cone(x, z, y0, y1, r0, r1=None, n=10, turn=0.):
    return rings(disc(x, z, y0, r0, n, turn), disc(x, z, y1, r0 if r1 is None else r1, n, turn))


def ellipsoid(x, y, z, r, tall, n=8, m=5, half=False):
    levels = np.linspace(0 if half else -np.pi / 2, np.pi / 2, m + 1)
    out = [rings(disc(x, z, y + tall * np.sin(a), max(.001, r * np.cos(a)), n), disc(x, z, y + tall * np.sin(b), max(.001, r * np.cos(b)), n),
                 caps=False) for a, b in zip(levels, levels[1:])]
    t = np.concatenate(out)
    return face(t, t.mean(axis=1) - [x, y, z])


def block(x, y, z, wide, tall, deep, yaw=0.):
    """Box standing on y. Yaw is clockwise from north, in radians."""
    c, s = math.cos(yaw), math.sin(yaw)
    corners = [(x + a * wide / 2 * c + b * deep / 2 * s, z - a * wide / 2 * s + b * deep / 2 * c) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return rings([(p, y, q) for p, q in corners], [(p, y + tall, q) for p, q in corners])


def beam(p, q, width, sides=4, caps=True):
    p, q = np.asarray(p, float), np.asarray(q, float)
    along = q - p
    length = np.linalg.norm(along)
    if length < 1e-6:
        return np.empty((0, 3, 3))
    along /= length
    u = np.cross(along, [0, 1, 0] if abs(along[1]) < .9 else [1, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(along, u)
    a = np.arange(sides) * 2 * np.pi / sides + np.pi / sides
    ring = (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v) * width / 2 / math.cos(math.pi / sides)
    return rings(p + ring, q + ring, caps)


class Tiles:
    """Roof triangles and road pavement already baked for the explorer, looked up by 480 m cell."""

    def __init__(self, folder):
        self.roofs, self.roads = {}, defaultdict(list)
        self.file = (folder / "buildings.bin").open("rb")
        magic, n = struct.unpack("<4si", self.file.read(8))
        if magic != b"KTB1":
            raise ValueError("building version")
        self.index = {}
        for _ in range(n):
            cell, walls, roofs = struct.unpack("<3i", self.file.read(12))
            self.index[cell] = (self.file.tell() + 32 * walls, roofs)
            self.file.seek(32 * (walls + roofs), 1)
        with (folder / "streets.bin").open("rb") as f:
            magic, n = struct.unpack("<4si", f.read(8))
            if magic != b"KTR1":
                raise ValueError("road version")
            for _ in range(n):
                key, kind, count = struct.unpack("<3i", f.read(12))
                if kind == 0:
                    self.roads[key].append(np.fromfile(f, "<f4", count * 8).reshape(-1, 4, 2))
                else:
                    f.seek(count * 32, 1)
        self.roads = {k: np.concatenate(v) for k, v in self.roads.items()}

    @staticmethod
    def inside(corners, x, z):
        p = np.array([x, z])
        a, b, c = corners[:, 0] - p, corners[:, 1] - p, corners[:, 2] - p
        cross = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]  # noqa: E731
        s = np.array([cross(a, b), cross(b, c), cross(c, a)])
        return (s >= 0).all(axis=0) | (s <= 0).all(axis=0)

    def roof(self, x, z):
        """Height of the roof over a point, or None in the open."""
        cell = cell_of(x, z)
        if cell not in self.index:
            return None
        if cell not in self.roofs:
            if len(self.roofs) > 40:
                self.roofs.clear()
            offset, count = self.index[cell]
            self.file.seek(offset)
            self.roofs[cell] = np.fromfile(self.file, "<f4", count * 8).reshape(-1, 8)
        data = self.roofs[cell]
        hit = self.inside(data[:, :6].reshape(-1, 3, 2), x, z)
        return float(data[hit, 6].max()) if hit.any() else None

    def road(self, x, z):
        """(on the pavement, yaw of the nearest road within 25 m or None)"""
        key = int((x - X0) // 960) + 42 * int((Z0 - z) // 960)
        q = self.roads.get(key)
        if q is None:
            return False, None
        centre = q.mean(axis=1)
        near = q[np.abs(centre - [x, z]).max(axis=1) < 40]
        if not len(near):
            return False, None
        on = (self.inside(near[:, [0, 1, 2]], x, z) | self.inside(near[:, [0, 2, 3]], x, z)
              | self.inside(near[:, [0, 1, 3]], x, z)).any()
        middle = near.mean(axis=1)
        k = np.argmin(np.hypot(*(middle - [x, z]).T))
        if np.hypot(*(middle[k] - [x, z])) > 25:
            return bool(on), None
        edges = [near[k][(i + 1) % 4] - near[k][i] for i in range(4)]
        e = max(edges, key=lambda e: np.hypot(*e))
        return bool(on), math.atan2(e[0], e[1])


X0, Z0 = 320025 - ORIGIN[0], 3081495 - ORIGIN[1]


def cell_of(x, z):
    return int((x - X0) // SIZE) + COLUMNS * int((Z0 - z) // SIZE)


class Baker:
    def __init__(self, folder):
        self.ground, self.tiles = Ground(folder), Tiles(folder)
        self.out = defaultdict(lambda: ([], []))  # cell: (solid, water) lists of (triangles, colour)
        self.bridges, self.drawn, self.skipped = [], Counter(), Counter()
        self.rng = np.random.default_rng(1512)

    def put(self, triangles, color):
        t = np.asarray(triangles, float).reshape(-1, 3, 3)
        if not len(t):
            return
        x, _, z = t.reshape(-1, 3).mean(axis=0)
        cell = cell_of(x, z)
        self.out[cell][color in WATERS].append((t, COLOR[color]))

    def drape(self, shape, lift, color):
        for part in polygons(shape):
            for piece in self.ground.pieces(part):
                t = flat_triangles(piece)
                if len(t):
                    y = self.ground(t[..., 0], t[..., 1]) + lift
                    self.put(face(np.stack([t[..., 0], y, t[..., 1]], axis=-1), [0, 1, 0]), color)

    def slab(self, shape, top, color, bottom=None):
        """Flat top at one height. With a bottom, vertical sides down to it."""
        for part in polygons(shape):
            t = flat_triangles(part)
            if len(t):
                self.put(face(np.stack([t[..., 0], np.full(t.shape[:2], top), t[..., 1]], axis=-1), [0, 1, 0]), color)
            if bottom is None:
                continue
            part = shapely.geometry.polygon.orient(part)
            for ring in (part.exterior, *part.interiors):
                p = np.array(ring.coords)
                for a, b in zip(p, p[1:]):
                    d = b - a
                    self.put(face(quad((*a[:1], bottom, a[1]), (a[0], top, a[1]), (b[0], top, b[1]), (b[0], bottom, b[1])), [d[1], 0, -d[0]]), color)

    def level(self, shape):
        points = np.concatenate([np.array(p.exterior.coords) for p in polygons(shape)])
        return self.ground(points[:, 0], points[:, 1])

    def pool(self, shape, color="pool", rim=.9, edge="tile_blue"):
        y = float(self.level(shape).max())
        low = float(self.level(shape.buffer(rim)).min()) - .3
        self.slab(shape.buffer(rim, join_style="mitre").difference(shape), y + .3, "white" if color == "pool" else "stone", low)
        self.slab(shape, y + .14, color)

    def water(self, shape):
        heights = self.level(shape)
        if np.ptp(heights) < 1.2:
            self.slab(shape, float(np.percentile(heights, 60)) + .12, "water")
        self.drape(shape, .07, "water")

    # Things that stand at a point -------------------------------------------------------------------

    def tree(self, x, z, y, tall):
        self.put(cone(x, z, y - .3, y + tall * .45, .03 * tall, .02 * tall, 6), "bark")
        self.put(ellipsoid(x, y + tall * .66, z, tall * .3, tall * .34), "leaf")
        self.put(ellipsoid(x + tall * .14, y + tall * .52, z + tall * .1, tall * .2, tall * .2, 7, 4), "grass")

    def lattice(self, x, z, y, tall, foot, arms=0, yaw=0., colors=("steel", "steel")):
        c, s = math.cos(yaw), math.sin(yaw)
        turn = lambda a, b: (x + a * c + b * s, z - a * s + b * c)  # noqa: E731
        levels = np.linspace(0, 1, 6)
        half = lambda t: foot / 2 * (1 - t) + .25 * t  # noqa: E731
        for k, (a, b) in enumerate(zip(levels, levels[1:])):
            for i, (u, v) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
                n = ((1, -1), (1, 1), (-1, 1), (-1, -1))[i]
                p, q = turn(u * half(a), v * half(a)), turn(u * half(b), v * half(b))
                r = turn(n[0] * half(b), n[1] * half(b))
                color = colors[k % 2]
                self.put(beam((p[0], y + a * tall, p[1]), (q[0], y + b * tall, q[1]), .16, caps=False), color)
                self.put(beam((p[0], y + a * tall, p[1]), (r[0], y + b * tall, r[1]), .09, caps=False), color)
        for k in range(arms):
            h, reach = y + tall * (.68 + .13 * k), 3.4 - .5 * k
            p, q = turn(-reach, 0), turn(reach, 0)
            self.put(beam((p[0], h, p[1]), (q[0], h, q[1]), .22), colors[0])

    def pole(self, x, z, y, tall=9., yaw=0.):
        self.put(cone(x, z, y - .3, y + tall, .15, .1, 7), "concrete")
        dx, dz = math.cos(yaw), -math.sin(yaw)
        self.put(beam((x - dx, y + tall - .7, z - dz), (x + dx, y + tall - .7, z + dz), .12), "timber")

    def pagoda(self, x, z, y, size, yaw):
        self.put(block(x, y - .3, z, size * 1.5, .75, size * 1.5, yaw), "stone")
        self.put(block(x, y + .45, z, size, size * 1.1, size, yaw), "brick")
        roof = lambda h, r, t: self.put(cone(x, z, h, h + t, r * 1.42, .12, 4, np.pi / 4 - yaw), "tile")  # noqa: E731
        roof(y + .4 + size * 1.05, size * .95, size * .6)
        self.put(block(x, y + .4 + size * 1.4, z, size * .5, size * .6, size * .5, yaw), "timber")
        roof(y + .4 + size * 1.95, size * .6, size * .55)
        self.put(cone(x, z, y + .35 + size * 2.45, y + .4 + size * 2.95, .14, .02, 6), "gold")

    def stupa(self, x, z, y, r):
        self.put(block(x, y - .3, z, r * 2.6, .3 + r * .3, r * 2.6), "white")
        self.put(ellipsoid(x, y + r * .3, z, r, r * .82, 14, 5, half=True), "white")
        self.put(block(x, y + r * 1.08, z, r * .42, r * .36, r * .42), "gold")
        self.put(cone(x, z, y + r * 1.44, y + r * 2.25, r * .26, .03, 8), "gold")

    def person(self, x, z, y):
        self.put(block(x, y - .3, z, 1.6, 1.7, 1.6), "stone")
        self.put(cone(x, z, y + 1.4, y + 2.6, .38, .26, 8), "bronze")
        self.put(ellipsoid(x, y + 2.8, z, .2, .24, 7, 4), "bronze")

    def shelter(self, x, z, y, wide, deep, tall, yaw, roof):
        c, s = math.cos(yaw), math.sin(yaw)
        for a in (-1, 1):
            for b in (-1, 1):
                u, v = a * (wide / 2 - .2), b * (deep / 2 - .2)
                self.put(block(x + u * c + v * s, y - .2, z - u * s + v * c, .16, tall + .2, .16, yaw), "steel")
        self.put(block(x, y + tall, z, wide, .18, deep, yaw), roof)

    def watertower(self, x, z, y, tall, r):
        for i in range(4):
            a = i * math.pi / 2 + .78
            self.put(beam((x + r * math.cos(a), y - .3, z + r * math.sin(a)), (x + r * .8 * math.cos(a), y + tall, z + r * .8 * math.sin(a)), .4), "concrete")
        self.put(cone(x, z, y + tall, y + tall + 1.3 * r, r, None, 14), "concrete")
        self.put(cone(x, z, y + tall + 1.3 * r, y + tall + 1.7 * r, r * 1.05, .2, 14), "concrete")


POINTS = {}


def point(*names):
    def register(function):
        for name in names:
            POINTS[name] = function
        return function
    return register


@point("natural=tree")
def _(b, x, z, y, yaw, t):
    b.tree(x, z, y, number(t.get("height"), float(b.rng.uniform(6, 11)), 2, 40))


@point("natural=spring")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .2, y + .12, .9, None, 9), "stone")
    b.put(cone(x, z, y + .1, y + .15, .7, None, 9), "water")


@point("amenity=place_of_worship", "historic=wayside_shrine", "amenity=temple", "amenity=Temple", "amenity=monastery", "man_made=stupa")
def _(b, x, z, y, yaw, t):
    faith = t.get("religion", "")
    if faith in ("christian", "muslim", "sikh", "jewish", "bahai"):
        return False  # these are buildings, and the map gives no building here
    if faith == "buddhist" or t.get("man_made") == "stupa" or t.get("amenity") == "monastery":
        b.stupa(x, z, y, 1.6)
    else:
        b.pagoda(x, z, y, 1.3 if t.get("historic") else 2.2, yaw)


@point("power=tower")
def _(b, x, z, y, yaw, t):
    b.lattice(x, z, y, number(t.get("height"), 26, 10, 80), 5, 3, yaw)


@point("power=pole", "man_made=utility_pole", "power=portal")
def _(b, x, z, y, yaw, t):
    b.pole(x, z, y, number(t.get("height"), 9, 4, 25), yaw)


@point("power=transformer")
def _(b, x, z, y, yaw, t):
    dx, dz = math.cos(yaw), -math.sin(yaw)
    for s in (-1, 1):
        b.put(cone(x + s * dx, z + s * dz, y - .3, y + 8, .15, .1, 7), "concrete")
    b.put(block(x, y + 3, z, 2.2, .15, 1, yaw), "steel")
    b.put(block(x, y + 3.15, z, 1.1, 1.3, .8, yaw), "steel")


@point("man_made=communications_tower", "man_made=mast", "man_made=antenna")
def _(b, x, z, y, yaw, t):
    b.lattice(x, z, y, number(t.get("height"), 32, 8, 120), 3, 0, yaw, ("red", "white"))


@point("man_made=tower")
def _(b, x, z, y, yaw, t):
    if t.get("tower:type", "communication") == "communication":
        b.lattice(x, z, y, number(t.get("height"), 32, 8, 120), 3, 0, yaw, ("red", "white"))
    else:
        tall = number(t.get("height"), 12, 4, 80)
        b.put(block(x, y - .3, z, 3.5, tall, 3.5, yaw), "brick")
        b.put(cone(x, z, y + tall - .3, y + tall + 1.8, 2.9, .1, 4, np.pi / 4 - yaw), "tile")


@point("man_made=chimney")
def _(b, x, z, y, yaw, t):
    tall = number(t.get("height"), 33, 5, 120)
    b.put(cone(x, z, y - .5, y + tall * .82, 1.9, 1.2, 12), "brick")
    b.put(cone(x, z, y + tall * .82, y + tall, 1.22, 1.05, 12), "dark")


@point("man_made=storage_tank", "emergency=water_tank")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .1, y + 1.5, .7, None, 10), "tank")
    b.put(cone(x, z, y + 1.5, y + 1.75, .7, .25, 10), "tank")


@point("man_made=water_tower")
def _(b, x, z, y, yaw, t):
    b.watertower(x, z, y, number(t.get("height"), 14, 5, 40), 3)


@point("man_made=flagpole")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .3, y + 12, .09, .05, 6), "steel")
    b.put(block(x + .75, y + 10.6, z, 1.4, 1.2, .04), "red")


@point("man_made=water_well")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .3, y + .8, .9, None, 12), "brick")
    b.put(cone(x, z, y + .8, y + .84, .7, None, 12), "dark")


@point("man_made=water_tap", "amenity=drinking_water", "amenity=water_point", "historic=stone_tap")
def _(b, x, z, y, yaw, t):
    if t.get("historic") == "stone_tap" or t.get("man_made") == "water_tap":
        b.put(block(x, y - .3, z, 3, .45, 2.2, yaw), "stone")
        dx, dz = math.sin(yaw), math.cos(yaw)
        b.put(block(x - dx, y, z - dz, 3, 1.5, .35, yaw), "stone")
        b.put(block(x + .25 * dx, y + .14, z + .25 * dz, 2.2, .05, 1, yaw), "water")
    else:
        b.put(block(x, y - .2, z, .5, 1.3, .4, yaw), "tile_blue")
        b.put(block(x, y + 1.1, z, .7, .1, .6, yaw), "steel")


@point("amenity=fountain")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .3, y + .5, 2.6, None, 16), "stone")
    b.put(cone(x, z, y + .5, y + .54, 2.3, None, 16), "water")
    b.put(cone(x, z, y + .5, y + 1.7, .3, .2, 8), "stone")
    b.put(cone(x, z, y + 1.7, y + 1.85, .8, None, 12), "stone")


@point("historic=monument", "historic=memorial", "historic=boundary_stone")
def _(b, x, z, y, yaw, t):
    if t.get("memorial") in ("statue", "bust"):
        b.person(x, z, y)
        return
    b.put(block(x, y - .3, z, 2, 1.1, 2, yaw), "stone")
    b.put(cone(x, z, y + .8, y + 4, .62, .3, 4, np.pi / 4 - yaw), "stone")
    b.put(cone(x, z, y + 4, y + 4.5, .3, .01, 4, np.pi / 4 - yaw), "stone")


@point("tourism=artwork")
def _(b, x, z, y, yaw, t):
    if t.get("artwork_type") in ("mural", "graffiti", "painting", "mosaic"):
        return False  # flat work on a wall that the map does not place
    b.person(x, z, y)


@point("historic=city_gate", "barrier=gate", "barrier=entrance")
def _(b, x, z, y, yaw, t):
    big = t.get("historic") == "city_gate"
    reach, tall, thick = (3.2, 5.5, 1.2) if big else (1.9, 2.2, .35)
    dx, dz = math.cos(yaw), -math.sin(yaw)
    for s in (-1, 1):
        b.put(block(x + s * reach * dx, y - .3, z + s * reach * dz, thick, tall + .3, thick, yaw), "brick")
    if big:
        b.put(block(x, y + tall, z, 2 * reach + 2, .8, 1.6, yaw), "timber")
        b.put(cone(x, z, y + tall + .8, y + tall + 2.4, 3, .2, 4, np.pi / 4 - yaw), "tile")


@point("barrier=bollard", "barrier=block")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .2, y + .9, .13, None, 8), "yellow")


@point("barrier=lift_gate")
def _(b, x, z, y, yaw, t):
    dx, dz = math.cos(yaw), -math.sin(yaw)
    b.put(block(x - 2.4 * dx, y - .2, z - 2.4 * dz, .4, 1.3, .4, yaw), "yellow")
    b.put(beam((x - 2.4 * dx, y + 1, z - 2.4 * dz), (x + 2.4 * dx, y + 1, z + 2.4 * dz), .1), "red")


@point("amenity=bench")
def _(b, x, z, y, yaw, t):
    b.put(block(x, y + .4, z, 1.6, .08, .45, yaw), "timber")
    for s in (-.6, .6):
        b.put(block(x + s * math.cos(yaw), y - .1, z - s * math.sin(yaw), .08, .5, .4, yaw), "dark")


@point("amenity=waste_basket", "amenity=waste_disposal", "amenity=recycling", "amenity=post_box", "emergency=fire_hydrant")
def _(b, x, z, y, yaw, t):
    color = "red" if t.get("amenity") == "post_box" or "emergency" in t else "grass"
    b.put(cone(x, z, y - .1, y + 1, .3, None, 9), color)


@point("amenity=shelter", "public_transport=platform", "tourism=picnic_site", "amenity=bus_station")
def _(b, x, z, y, yaw, t):
    b.shelter(x, z, y, 4, 2.2, 2.6, yaw, "blue" if "public_transport" in t else "tile")
    b.put(block(x, y + .4, z, 2.6, .08, .5, yaw), "timber")


@point("amenity=fuel")
def _(b, x, z, y, yaw, t):
    b.shelter(x, z, y, 11, 7, 4.8, yaw, "red")
    for s in (-2.6, 2.6):
        b.put(block(x + s * math.cos(yaw), y, z - s * math.sin(yaw), .9, 1.7, .6, yaw), "white")


@point("leisure=swimming_pool")
def _(b, x, z, y, yaw, t):
    b.pool(shapely.affinity.rotate(rectangle(x - 6, z - 3, x + 6, z + 3), -math.degrees(yaw), origin=(x, z)))


@point("leisure=playground")
def _(b, x, z, y, yaw, t):
    b.drape(Point(x, z).buffer(5), .06, "play")
    playground(b, x, z, y, yaw)


@point("aeroway=helipad")
def _(b, x, z, y, yaw, t):
    helipad(b, x, z)


@point("aerialway=pylon")
def _(b, x, z, y, yaw, t):
    b.put(cone(x, z, y - .5, y + 14, .6, .4, 10), "steel")
    b.put(block(x, y + 14, z, 5, .4, .6, yaw), "steel")


@point("natural=peak", "tourism=viewpoint")
def _(b, x, z, y, yaw, t):
    if "tourism" in t:
        b.shelter(x, z, y, 4, 4, 2.8, yaw, "tile")
    else:
        b.put(cone(x, z, y - .3, y + 1.4, .9, .15, 7), "stone")


def playground(b, x, z, y, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    at = lambda u, v, h: (x + u * c + v * s, y + h, z - u * s + v * c)  # noqa: E731
    b.put(beam(at(-2, -1.5, 2), at(1.2, -1.5, .3), .5), "yellow")  # slide
    b.put(beam(at(-2, -1.5, 0), at(-2, -1.5, 2.6), .12), "red")
    for u in (-1.8, 1.8):  # swings
        b.put(beam(at(u, .9, 0), at(u, 1.6, 2.4), .1), "blue")
        b.put(beam(at(u, 2.3, 0), at(u, 1.6, 2.4), .1), "blue")
    b.put(beam(at(-1.8, 1.6, 2.4), at(1.8, 1.6, 2.4), .1), "blue")
    for u in (-.7, .7):
        b.put(beam(at(u, 1.6, .5), at(u, 1.6, 2.4), .04, caps=False), "dark")
        b.put(block(*at(u, 1.6, .45), .45, .06, .25, yaw), "red")


def helipad(b, x, z):
    b.drape(Point(x, z).buffer(8.5), .1, "concrete")
    b.drape(Point(x, z).buffer(7.6).difference(Point(x, z).buffer(7)), .14, "yellow")
    for part in (rectangle(x - 2.2, z - 3, x - 1.4, z + 3), rectangle(x + 1.4, z - 3, x + 2.2, z + 3), rectangle(x - 1.4, z - .4, x + 1.4, z + .4)):
        b.drape(part, .14, "white")


def sides(shape):
    """Centre, long axis, short axis and half lengths of the tightest rectangle round a shape."""
    r = shape.minimum_rotated_rectangle
    if not isinstance(r, Polygon):
        return None
    p = np.array(r.exterior.coords)[:4]
    u, v = p[1] - p[0], p[2] - p[1]
    if np.hypot(*u) < np.hypot(*v):
        u, v = v, u
    a, w = np.hypot(*u), np.hypot(*v)
    return p.mean(axis=0), u / a, v / w, a / 2, w / 2


def stripe(p, q, width):
    return LineString([p, q]).buffer(width / 2, cap_style="flat")


def pitch(b, shape, t):
    sport = t.get("sport", "")
    hard = any(s in sport for s in ("tennis", "basketball", "badminton", "volleyball", "futsal", "skat"))
    b.drape(shape, .08, "court" if hard else "clay" if "table" in sport else "grass")
    frame = sides(shape)
    if not frame:
        return
    c, u, v, a, w = frame
    line = .08 if hard else .12
    edge = shape.buffer(-.4)
    b.drape(edge.difference(edge.buffer(-line)), .13, "white")
    b.drape(stripe(c - v * w, c + v * w, line).intersection(edge), .13, "white")
    y = lambda p: float(b.ground(*p))  # noqa: E731
    if "tennis" in sport or "badminton" in sport or "volleyball" in sport:
        for s in (-1, 1):
            p = c + s * v * (w - .8)
            b.put(cone(*p, y(p), y(p) + (1.1 if "tennis" in sport else 2), .05, None, 6), "dark")
        p, q = c - v * (w - .8), c + v * (w - .8)
        b.put(beam((p[0], y(p) + .95, p[1]), (q[0], y(q) + .95, q[1]), .06), "white")
    elif "basketball" in sport:
        for s in (-1, 1):
            p = c + s * u * (a - .8)
            b.put(beam((p[0], y(p), p[1]), (p[0], y(p) + 3.4, p[1]), .16), "dark")
            b.put(block(p[0] - s * u[0] * .6, y(p) + 2.9, p[1] - s * u[1] * .6, 1.8, 1.05, .06, math.atan2(u[0], u[1])), "white")
    elif sport == "" or any(s in sport for s in ("soccer", "football", "futsal")):
        b.drape(Point(c).buffer(min(9.15, w * .35)).boundary.buffer(line / 2).intersection(edge), .13, "white")
        reach = min(3.66, w * .3)
        for s in (-1, 1):
            p = c + s * u * (a - .5)
            corners = [p - v * reach, p + v * reach]
            tops = [(q[0], y(q) + 2.4, q[1]) for q in corners]
            for q, top in zip(corners, tops):
                b.put(beam((q[0], y(q), q[1]), top, .12), "white")
            b.put(beam(*tops, .12), "white")


def parking(b, shape):
    b.drape(shape, .07, "asphalt")
    frame = sides(shape)
    if not frame or shape.area < 60:
        return
    c, u, v, a, w = frame
    for s in (-1, 1):
        for k in np.arange(-a + 1.5, a - 1, 2.5):
            p = c + u * k + s * v * (w - .5)
            b.drape(stripe(p, p - s * v * min(4.5, w * .7), .1).intersection(shape.buffer(-.3)), .11, "white")


def tank(b, shape):
    x, z = shape.centroid.x, shape.centroid.y
    r = math.sqrt(shape.area / math.pi)
    roof = b.tiles.roof(x, z)
    y = float(b.ground(x, z)) if roof is None else roof
    if r < 1.6:
        tall, color = max(1., min(1.9, 1.7 * r)), "tank"
    else:
        tall, color = min(9., max(2.2, 1.1 * r)), "steel"
    b.put(cone(x, z, y - (.4 if roof is None else 0), y + tall, r, None, 12), color)
    b.put(cone(x, z, y + tall, y + tall + .22 * min(r, 3), r, r * .3, 12), color)


def solar(b, shape):
    x, z = shape.centroid.x, shape.centroid.y
    roof = b.tiles.roof(x, z)
    y = (float(b.level(shape).max()) if roof is None else roof) + .7
    frame = sides(shape)
    if not frame or min(frame[3:]) < .2:
        return False
    c, u, v, a, w = frame
    south = v if v[1] < 0 else -v
    rows = max(1, int(2 * w // 2.6))
    depth = 2 * w / rows
    for k in range(rows):
        m = c + v * (-w + depth * (k + .5))
        lo, hi = m + south * depth * .4, m - south * depth * .4
        p = [(*(lo - u * a)[:1], y - .3, (lo - u * a)[1]), ((lo + u * a)[0], y - .3, (lo + u * a)[1]),
             ((hi + u * a)[0], y + .35, (hi + u * a)[1]), ((hi - u * a)[0], y + .35, (hi - u * a)[1])]
        q = [(i, h - .07, j) for i, h, j in p]
        b.put(rings(q, p), "panel")
        for s in (-.8, .8):
            i, j = hi + u * a * s
            b.put(beam((i, y - .75, j), (i, y + .3, j), .07, caps=False), "steel")


SURFACES = {"natural=sand": "sand", "natural=shingle": "gravel", "natural=bare_rock": "stone", "landuse=quarry": "sand", "leisure=garden": "grass",
            "golf=bunker": "sand", "landuse=cemetery": "grass", "natural=wetland": "grass", "aeroway=apron": "concrete", "amenity=motorcycle_parking": "asphalt",
            "amenity=parking_space": "asphalt", "amenity=marketplace": "concrete", "landuse=garages": "concrete", "leisure=resort": "grass",
            "tourism=camp_site": "grass", "leisure=water_park": "tile_blue"}
LAKES = {"natural=water", "landuse=basin", "landuse=reservoir", "man_made=pond", "emergency=fire_water_pond", "water=pond", "waterway=riverbank"}


def area(b, shape, kinds, t):
    """Draw a mapped area. Returns the name it was drawn as, or None."""
    big = shape.area
    for kind in kinds:
        if kind == "leisure=swimming_pool" or (kind == "sport=swimming" and "leisure=swimming_pool" not in kinds and big < 1500):
            b.pool(shape)
        elif kind == "amenity=fountain":
            b.pool(shape, "water", .4)
        elif kind in LAKES:
            b.water(shape)
        elif kind == "leisure=pitch":
            pitch(b, shape, t)
        elif kind == "leisure=track":
            b.drape(shape, .07, "clay")
        elif kind == "amenity=parking":
            parking(b, shape)
        elif kind == "leisure=playground":
            b.drape(shape, .06, "play")
            p = shape.representative_point()
            playground(b, p.x, p.y, float(b.ground(p.x, p.y)), 0)
        elif kind == "aeroway=helipad":
            helipad(b, shape.centroid.x, shape.centroid.y)
        elif kind in ("man_made=storage_tank", "emergency=water_tank"):
            tank(b, shape)
        elif kind == "power=generator":
            if t.get("generator:source", "solar") != "solar" or solar(b, shape) is False:
                continue
        elif kind == "man_made=water_tower":
            p = shape.centroid
            b.watertower(p.x, p.y, float(b.ground(p.x, p.y)), number(t.get("height"), 14, 5, 40), max(1.5, min(6, math.sqrt(big / math.pi))))
        elif kind == "man_made=kiln":
            top = float(b.level(shape).max())
            b.slab(shape, top + 2.4, "brick", float(b.level(shape).min()) - .5)
        elif kind == "man_made=stupa":
            p = shape.centroid
            b.stupa(p.x, p.y, float(b.ground(p.x, p.y)), max(1, min(18, math.sqrt(big / math.pi) * .75)))
        elif kind == "man_made=water_well":
            POINTS[kind](b, shape.centroid.x, shape.centroid.y, float(b.ground(shape.centroid.x, shape.centroid.y)), 0, t)
        elif kind == "power=substation":
            b.drape(shape, .07, "gravel")
            c, u, v, a, w = sides(shape)
            for k in np.arange(-a + 4, a - 3, 7):
                p = c + u * k
                if shape.contains(Point(p)):
                    y = float(b.ground(*p))
                    b.put(block(p[0], y - .2, p[1], 2.2, 2.6, 3, math.atan2(u[0], u[1])), "steel")
                    b.put(cone(p[0], p[1], y + 2.4, y + 3.8, .18, .1, 6), "brick")
        elif kind == "amenity=shelter":
            c, u, v, a, w = sides(shape)
            if a > 25:
                continue
            b.shelter(c[0], c[1], float(b.ground(*c)), 2 * a, 2 * w, 2.8, math.atan2(u[0], u[1]) - math.pi / 2, "tile")
        elif kind in SURFACES:
            b.drape(shape, .05, SURFACES[kind])
            if kind == "leisure=garden" and big > 25:
                x0, z0, x1, z1 = shape.bounds
                for _ in range(min(8, int(big // 60) + 1)):
                    x, z = b.rng.uniform(x0, x1), b.rng.uniform(z0, z1)
                    if shape.buffer(-.6).contains(Point(x, z)):
                        y, r = float(b.ground(x, z)), b.rng.uniform(.4, .9)
                        b.put(ellipsoid(x, y + r * .6, z, r, r * .8, 7, 4), "leaf")
        else:
            continue
        return kind
    return None


def follow(b, p, lift, spacing=8.):
    """Points along a line with ground heights."""
    line = LineString(p)
    n = max(1, int(line.length // spacing))
    s = sorted({*np.linspace(0, line.length, n + 1), *(line.project(Point(q)) for q in p)})
    q = np.array([line.interpolate(d).coords[0] for d in s])
    keep = np.r_[True, np.hypot(*np.diff(q, axis=0).T) > .02]
    q = q[keep]
    return np.column_stack([q[:, 0], b.ground(q[:, 0], q[:, 1]) + lift, q[:, 1]])


def wall(b, p, kind, t):
    tall = number(t.get("height"), {"fence": 1.6, "hedge": 1.3, "retaining_wall": 1.8, "kerb": .15}.get(kind, 1.9), .1, 12)
    thick, color = {"fence": (.05, "steel"), "hedge": (.7, "leaf"), "retaining_wall": (.4, "stone"), "kerb": (.2, "concrete")}.get(
        kind, (.24, "brick" if t.get("material", "brick") == "brick" else "concrete"))
    q = follow(b, p, 0, 3 if kind == "fence" else 10)
    if kind == "fence":
        for a, c in zip(q, q[1:]):
            for h in (tall * .45, tall - .05):
                b.put(beam(a + [0, h, 0], c + [0, h, 0], .05, caps=False), color)
        for a in q:
            b.put(beam(a - [0, .2, 0], a + [0, tall, 0], .08), color)
        return
    for a, c in zip(q, q[1:]):
        d = np.array([c[2] - a[2], 0, a[0] - c[0]])
        d *= thick / 2 / max(1e-6, np.hypot(d[0], d[2]))
        ring = [a - d, a + d, c + d, c - d]
        b.put(rings([r - [0, .4, 0] for r in ring], [r + [0, tall, 0] for r in ring]), color)
        if kind in ("wall", "city_wall"):
            d *= 1.5
            ring = [a - d, a + d, c + d, c - d]
            b.put(rings([r + [0, tall, 0] for r in ring], [r + [0, tall + .1, 0] for r in ring]), "concrete")


def wires(b, p, t):
    big = t.get("power") == "line"
    aerial = "aerialway" in t
    base = 26 * .72 if big else 14 if aerial else 8.2
    for a, c in zip(p, p[1:]):
        a, c = np.array(a), np.array(c)
        d = c - a
        length = np.hypot(*d)
        if length < 2 or length > 1500:
            continue
        side = np.array([d[1], -d[0]]) / length
        for offset in ((-3.2, 0, 3.2) if big else (-2, 2) if aerial else (-.8, .8)):
            p0, p1 = a + side * offset, c + side * offset
            y0, y1 = float(b.ground(*a)) + base, float(b.ground(*c)) + base
            f = np.linspace(0, 1, 9 if length > 60 else 5)
            sag = min(8, .022 * length)
            q = np.column_stack([p0[0] + (p1 - p0)[0] * f, y0 + (y1 - y0) * f - 4 * sag * f * (1 - f), p0[1] + (p1 - p0)[1] * f])
            for m, n in zip(q, q[1:]):
                b.put(beam(m, n, .07 if big or aerial else .04, 3, caps=False), "dark")


def upper_hull(s, h):
    """Taut string over a profile, from its first point to its last."""
    keep = []
    for p in zip(s, h):
        while len(keep) > 1 and (keep[-1][0] - keep[-2][0]) * (p[1] - keep[-2][1]) >= (keep[-1][1] - keep[-2][1]) * (p[0] - keep[-2][0]):
            keep.pop()
        keep.append(p)
    return np.interp(s, *zip(*keep))


def bridge(b, line, t):
    kind = t["highway"].removesuffix("_link")
    walkway = kind in ("footway", "path", "steps", "cycleway", "bridleway", "corridor")
    hanging = "suspension" in (t["bridge"], t.get("bridge:structure"))
    lanes = int(t["lanes"]) if t.get("lanes", "").isdigit() else 0
    width = number(t.get("width"), (1.6 if hanging else 2.2) if walkway else lanes * 3.2 if lanes else WIDTHS.get(kind, 4), 1.2, 32)
    length = line.length
    n = max(2, int(math.ceil(length / 2)))
    s = np.linspace(0, length, n + 1)
    q = np.array([line.interpolate(d).coords[0] for d in s])
    ground = b.ground(q[:, 0], q[:, 1])
    # The surface model is too coarse to hold most river beds, so a slight arch keeps the deck clear of the water.
    top = upper_hull(s, ground + .25) + min(1.6, .03 * length) * np.sin(np.pi * s / length)
    if hanging:
        top = np.maximum(ground + .4, top - min(1.2, .015 * length) * np.sin(np.pi * s / length))
    d = np.gradient(q, axis=0)
    side = np.column_stack([d[:, 1], -d[:, 0]]) / np.maximum(1e-9, np.hypot(*d.T))[:, None]
    half = width / 2 + (.15 if walkway else .5)
    at = lambda k, off, y: (q[k][0] + side[k][0] * off, y, q[k][1] + side[k][1] * off)  # noqa: E731
    thick = .15 if hanging else .25 if walkway else .7
    road = "timber" if hanging else "concrete" if walkway else "asphalt"
    for k in range(n):
        lower = [at(k, -half, top[k] - thick), at(k, half, top[k] - thick), at(k + 1, half, top[k + 1] - thick), at(k + 1, -half, top[k + 1] - thick)]
        b.put(rings(lower, [at(k, -half, top[k] - .02), at(k, half, top[k] - .02), at(k + 1, half, top[k + 1] - .02), at(k + 1, -half, top[k + 1] - .02)]), "concrete")
        w = width / 2
        b.put(face(quad(at(k, -w, top[k]), at(k, w, top[k]), at(k + 1, w, top[k + 1]), at(k + 1, -w, top[k + 1])), [0, 1, 0]), road)
        for e in (-1, 1):
            if walkway:
                b.put(beam(at(k, e * (half - .05), top[k] + 1.05), at(k + 1, e * (half - .05), top[k + 1] + 1.05), .06, caps=False), "steel")
                b.put(beam(at(k, e * (half - .05), top[k]), at(k, e * (half - .05), top[k] + 1.05), .05, caps=False), "steel")
            else:
                i, o = half - .22, half
                ring = [at(k, e * i, 0), at(k, e * o, 0), at(k + 1, e * o, 0), at(k + 1, e * i, 0)]
                y = [top[k], top[k], top[k + 1], top[k + 1]]
                b.put(rings([(p[0], h - .02, p[2]) for p, h in zip(ring, y)], [(p[0], h + .9, p[2]) for p, h in zip(ring, y)]), "plaster")
        if not walkway and lanes != 1 and width >= 6 and k % 3 == 0:
            b.put(face(quad(at(k, -.07, top[k] + .02), at(k, .07, top[k] + .02), at(k + 1, .07, top[k + 1] + .02), at(k + 1, -.07, top[k + 1] + .02)), [0, 1, 0]), "white")
    if hanging:
        for k in (0, n):
            for e in (-1, 1):
                foot = at(k, e * half, ground[k] - .5)
                b.put(beam(foot, (foot[0], top[k] + 1.5 + .08 * length, foot[2]), .4), "concrete")
        for e in (-1, 1):
            cable = [at(k, e * half, top[k] + 1.2 + .08 * length * (2 * s[k] / length - 1) ** 2) for k in range(n + 1)]
            for k in range(n):
                b.put(beam(cable[k], cable[k + 1], .09, caps=False), "dark")
                b.put(beam(cable[k], at(k, e * half, top[k]), .03, 3, caps=False), "dark")
    elif length > 24:
        for m in np.linspace(0, length, max(2, round(length / 18)) + 1)[1:-1]:
            k = int(round(m / length * n))
            if top[k] - thick - ground[k] > .6:
                yaw = math.atan2(d[k][0], d[k][1])
                b.put(block(q[k][0], ground[k] - 1.5, q[k][1], width * .8, top[k] - thick - ground[k] + 1.5, .9, yaw), "concrete")
    b.bridges.append((width / 2 + .6, walkway, np.column_stack([q[:, 0], top, q[:, 1]])))


def line(b, p, kinds, t):
    for kind in kinds:
        key, value = kind.split("=", 1)
        if key == "barrier" and value in ("wall", "fence", "hedge", "retaining_wall", "city_wall", "kerb"):
            wall(b, p, value, t)
        elif kind in ("power=line", "power=minor_line") or key == "aerialway":
            wires(b, p, t)
        elif key == "waterway" and value in ("stream", "canal", "drain", "ditch", "fish_pass") and t.get("tunnel", "no") == "no":
            width = number(t.get("width"), {"stream": 2.4, "canal": 4}.get(value, 1.2), .5, 30)
            b.drape(LineString(p).buffer(width / 2, cap_style="flat"), .06, "water")
        elif key == "waterway" and value in ("dam", "weir"):
            wall(b, p, "retaining_wall", {"height": t.get("height", "2.5")})
        elif kind == "natural=tree_row":
            for x, y, z in follow(b, p, 0, 7):
                b.tree(x, z, y, b.rng.uniform(6, 9))
        elif key == "aeroway" and value in ("runway", "taxiway", "parking_position"):
            whole = LineString(p)
            if value != "parking_position":
                width = number(t.get("width"), 45 if value == "runway" else 18, 5, 80)
                b.drape(whole.buffer(width / 2, cap_style="flat"), .1 if value == "runway" else .08, "asphalt")
            color, paint = ("white", .9) if value == "runway" else ("yellow", .25)
            step, dash = (60, 30) if value == "runway" else (whole.length + 1, whole.length)
            for a in np.arange(0, whole.length, step):
                b.drape(shapely.ops.substring(whole, a, min(whole.length, a + dash)).buffer(paint / 2, cap_style="flat"), .16, color)
        elif kind == "man_made=pier":
            b.drape(LineString(p).buffer(1, cap_style="flat"), .5, "timber")
        else:
            continue
        return kind
    return None


GEOMETRIC = ("power", "barrier", "leisure", "natural", "man_made", "waterway", "aeroway", "aerialway", "historic", "golf", "amenity",
             "tourism", "landuse", "emergency", "sport", "public_transport", "water")


def bake(b, source):
    project = Transformer.from_crs(4326, 32645, always_xy=True)

    def local(points):
        x, z = project.transform(*np.array(points).T)
        return np.column_stack([np.asarray(x) - ORIGIN[0], np.asarray(z) - ORIGIN[1]])
    region = rectangle(X0 + 60, Z0 - ROWS * SIZE + 60, X0 + COLUMNS * SIZE - 60, Z0 - 60)
    decks = defaultdict(list)
    for raw in source.open(encoding="utf-8"):
        _, shape, t, geometry = json.loads(raw)
        kinds = [f"{k}={t[k]}" for k in GEOMETRIC if k in t]
        if shape == "line" and t.get("bridge", "no") != "no" and "highway" in t:
            p = local(geometry)
            if region.contains(LineString(p)) and t["highway"] not in ("proposed", "construction", "abandoned"):
                look = tuple((k, t.get(k)) for k in ("highway", "bridge", "bridge:structure", "lanes", "width", "layer"))
                decks[look].append(LineString(p))
            continue
        done = None
        if shape == "point":
            (x, z), = local(geometry)
            kind = next((k for k in kinds if k in POINTS), None)
            if kind and region.contains(Point(x, z)):
                roof = b.tiles.roof(x, z)
                on_road, yaw = b.tiles.road(x, z)
                high = kind in ("man_made=storage_tank", "emergency=water_tank", "man_made=antenna", "man_made=mast", "man_made=communications_tower",
                                "man_made=tower", "man_made=flagpole")
                if roof is not None and not high:
                    b.skipped[kind + " (inside a drawn building)"] += 1
                    continue
                if on_road and not kind.startswith("barrier"):
                    b.skipped[kind + " (on a drawn road)"] += 1
                    continue
                y = float(b.ground(x, z)) if roof is None else roof
                if POINTS[kind](b, x, z, y, yaw or 0., t) is not False:
                    done = kind
        elif shape == "line":
            p = local(geometry)
            if region.contains(LineString(p)):
                done = line(b, p, kinds, t)
        else:
            shapes = [Polygon(local(rings[0]), [local(h) for h in rings[1:] if len(h) > 3]) for rings in geometry if len(rings[0]) > 3]
            whole = shapely.make_valid(MultiPolygon(polygons(MultiPolygon([s for s in shapes if s.is_valid]))) if all(s.is_valid for s in shapes)
                                       else shapely.union_all([shapely.make_valid(s) for s in shapes]))
            for part in polygons(whole, .2):
                part = part.intersection(region)
                for piece in polygons(part, .2):
                    done = area(b, piece, kinds, t) or done
        if done:
            b.drawn[done] += 1
        elif kinds:
            b.skipped[kinds[0]] += 1
    for look, parts in decks.items():
        merged = linemerge(parts)
        for deck in getattr(merged, "geoms", [merged]):
            if deck.length > 1.5:
                bridge(b, deck, {k: v for k, v in look if v})
                b.drawn["bridge"] += 1


def save(b, folder):
    total = 0
    with (folder / "objects.bin").open("wb") as f:
        cells = sorted(b.out)
        f.write(struct.pack("<4si", b"KTO1", len(cells)))
        f.write(struct.pack("<i", len(PALETTE)))
        f.write(bytes(c for color in PALETTE.values() for c in (*color, 255)))
        for cell in cells:
            blocks = []
            for parts in b.out[cell]:
                n = sum(len(t) for t, _ in parts)
                rows = np.zeros(n, dtype=[("p", "<f4", 9), ("c", "<i4")])
                k = 0
                for t, color in parts:
                    rows["p"][k:k + len(t)] = t.reshape(-1, 9)
                    rows["c"][k:k + len(t)] = color
                    k += len(t)
                blocks.append(rows)
            f.write(struct.pack("<3i", cell, len(blocks[0]), len(blocks[1])))
            for rows in blocks:
                f.write(rows.tobytes())
                total += len(rows)
    with (folder / "bridges.bin").open("wb") as f:
        f.write(struct.pack("<4si", b"KTP1", len(b.bridges)))
        for half, walkway, p in b.bridges:
            f.write(struct.pack("<ifi", len(p), half, walkway))
            f.write(p.astype("<f4").tobytes())
    return total


def main():
    source, folder, report = map(Path, sys.argv[1:4])
    b = Baker(folder)
    bake(b, source)
    total = save(b, folder)
    lengths = [float(np.hypot(*np.diff(p[:, [0, 2]], axis=0).T).sum()) for _, _, p in b.bridges]
    report.write_text(json.dumps(dict(
        source="OpenStreetMap contributors, ODbL 1.0, Geofabrik Nepal extract", triangles=total, tiles=len(b.out),
        bytes=(folder / "objects.bin").stat().st_size, bridges=len(lengths), bridge_length_m=round(sum(lengths)), longest_bridge_m=round(max(lengths, default=0)),
        drawn=dict(b.drawn.most_common()), drawn_total=sum(b.drawn.values()), 
        not_drawn={k: n for k, n in b.skipped.most_common() if n >= 5},
        not_drawn_rare=sum(n for n in b.skipped.values() if n < 5)), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("drawn", sum(b.drawn.values()), "triangles", total, "bridges", len(lengths))
    print(b.drawn.most_common(60))
    print(b.skipped.most_common(40))


if __name__ == "__main__":
    main()
