"""Trees and street objects for the Unity city. Every object is an illustrative generic design.

    python scripts/core120_kit_street.py --out .ktdt_cache/core120/kit
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core120_kit_shapes import (
    Model,
    arrays,
    bake,
    curve,
    save_textures,
    unwrap,
    write,
)
from core120_kit_vehicles import PAINTS, fresh, motorcycle

SIDES = (-1, 1)
# tile: leaf shape, length, width, greens, blossoms
LEAVES = [
    ("broad", 92, 46, ["3E5A26", "4B6B2C", "59772F", "2F4A20", "6A8536"], None),
    ("heart", 84, 66, ["3F6128", "55782F", "688C3A", "35531F", "7C9A45"], None),
    ("narrow", 150, 26, ["2E4F24", "3A5F2A", "4A7030", "274420"], None),
    ("fern", 120, 20, ["4F6F33", "5D7D3B", "6F8B45"], ["7C62B4", "9078C8", "A58FD6", "6A52A0"]),
    ("needle", 130, 5, ["33502A", "3D5C31", "2A4324", "4A6A38"], None),
    ("spray", 88, 34, ["4A6A2C", "5A7A34", "3C5824"], ["B3261E", "C93A2C"]),
]


def rgb(code):
    return tuple(int(code[i : i + 2], 16) for i in (0, 2, 4))


def leaf(draw, at, angle, length, width, tone, shape):
    t = np.linspace(0, 1, 9)
    if shape == "heart":
        w = np.sin(np.pi * np.clip(t * 1.25, 0, 1) ** 0.6) * (1 - t) ** 0.35
    else:
        w = np.sin(np.pi * t**0.8)
    d, n = np.array([np.cos(angle), np.sin(angle)]), np.array([-np.sin(angle), np.cos(angle)])
    left = [tuple(at + d * length * a + n * width / 2 * b) for a, b in zip(t, w)]
    right = [tuple(at + d * length * a - n * width / 2 * b) for a, b in zip(t, w)]
    draw.polygon(left + right[::-1], fill=(*tone, 255))
    half = tuple(int(min(255, c * 1.18)) for c in tone)
    draw.polygon(left + [tuple(at + d * length), tuple(at)], fill=(*half, 255))
    if width > 15:
        draw.line([tuple(at), tuple(at + d * length * 0.92)], fill=(*[int(c * 0.72) for c in tone], 255), width=3)


def cluster(kind, seed):
    """A hanging spray of leaves on twigs, drawn at double size."""
    name, length, width, greens, blossoms = LEAVES[kind]
    rng = np.random.default_rng(seed)
    image = Image.new("RGBA", (1024, 1024), (58, 82, 38, 0))
    draw = ImageDraw.Draw(image)
    twigs = []
    for k in range(9):
        a = np.radians(-90 + (k - 4) * 33 + rng.normal(0, 8))
        p = np.array([512.0, 560.0])
        path = [p.copy()]
        for _ in range(9):
            a += rng.normal(0, 0.16)
            p = p + 44 * np.array([np.cos(a), np.sin(a)])
            path.append(p.copy())
        twigs.append(path)
    for path in twigs:
        draw.line([tuple(q) for q in path], fill=(74, 58, 40, 255), width=7)
    for depth in range(3):
        for path in twigs:
            for i in range(1, len(path)):
                d = path[i] - path[i - 1]
                base = np.arctan2(d[1], d[0])
                count = 7 if name == "needle" else 4 if name in ("fern", "narrow") else 3
                for _ in range(count):
                    side = rng.choice([-1, 1])
                    at = path[i - 1] + d * rng.random()
                    bloom = blossoms and rng.random() < (0.62 if name == "fern" else 0.25) and depth
                    tone = rgb(rng.choice(blossoms if bloom else greens))
                    shade = (0.62 + 0.19 * depth) * rng.uniform(0.88, 1.12)
                    tone = tuple(int(min(255, c * shade)) for c in tone)
                    size = rng.uniform(0.7, 1.15)
                    if bloom:
                        leaf(draw, at, base + side * rng.uniform(0.3, 1.5), 46 * size, 38 * size, tone, "broad")
                    else:
                        leaf(draw, at, base + side * rng.uniform(0.35, 1.2), length * size, width * size, tone, name)
    small = image.resize((512, 512), Image.LANCZOS)
    solid = np.asarray(small, np.float32).copy()
    soft = np.asarray(small.filter(ImageFilter.GaussianBlur(14)), np.float32)
    weight = solid[..., 3:] / 255
    solid[..., :3] = solid[..., :3] * weight + (1 - weight) * np.where(soft[..., 3:] > 4, soft[..., :3], (62, 84, 42))
    return Image.fromarray(solid.clip(0, 255).astype(np.uint8), "RGBA")


def bark(seed, tone):
    rng = np.random.default_rng(seed)
    rough = Image.fromarray((rng.random((64, 512)) * 255).astype(np.uint8)).resize((512, 512), Image.BICUBIC)
    fine = Image.fromarray((rng.random((256, 512)) * 255).astype(np.uint8)).resize((512, 512), Image.BICUBIC)
    a = np.asarray(rough, np.float32) / 255 * 0.65 + np.asarray(fine, np.float32) / 255 * 0.35
    out = np.array(rgb(tone), np.float32) * (0.5 + 0.9 * a[..., None])
    return Image.fromarray(np.dstack([out.clip(0, 255), np.full((512, 512), 255)]).astype(np.uint8), "RGBA")


def leaf_atlas(out):
    sheet = Image.new("RGBA", (2048, 1024), (62, 84, 42, 0))
    for k in range(6):
        sheet.paste(cluster(k, 100 + k), (k % 4 * 512, k // 4 * 512))
    sheet.paste(bark(1, "6A5A48"), (1024, 512))
    sheet.paste(bark(2, "8C8578"), (1536, 512))
    sheet.save(out / "trees.png")


def tile(k):
    return k % 4 * 0.25, 0.5 - k // 4 * 0.5


class Plant:
    def __init__(self, seed):
        self.p, self.n, self.uv, self.t = [], [], [], []
        self.rng = np.random.default_rng(seed)

    def card(self, at, size, kind, centre, along=None):
        rng = self.rng
        out = at - centre
        out = out / (np.linalg.norm(out) + 1e-6)
        face = out + rng.normal(0, 0.55, 3)
        face /= np.linalg.norm(face)
        up = along if along is not None else out * 0.6 + rng.normal(0, 0.6, 3) + [0, 0, 0.3]
        up = up - face * up.dot(face)
        up /= np.linalg.norm(up) + 1e-6
        side = np.cross(face, up)
        u0, v0 = tile(kind)
        base = len(self.p)
        bend = 0.16 * size
        for a, b in ((-1, 0), (1, 0), (-1, 1), (1, 1), (0, 0.5)):
            q = at + side * a * size / 2 + up * (b - 0.5) * size + (face * bend if (a, b) == (0, 0.5) else 0)
            self.p.append(q)
            m = out * 0.85 + face * 0.25 + np.array([0, 0, 0.35])
            self.n.append(m / np.linalg.norm(m))
            self.uv.append((u0 + 0.25 * (0.01 + 0.98 * (a + 1) / 2), v0 + 0.5 * (0.01 + 0.98 * b)))
        self.t += [(base, base + 1, base + 4), (base + 1, base + 3, base + 4), (base + 3, base + 2, base + 4),
                   (base + 2, base, base + 4)]  # fmt: skip

    def limb(self, path, radii, sides, grey):
        u0 = 0.75 if grey else 0.5
        up = None
        start = len(self.p)
        for i, p in enumerate(path):
            d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
            d = d / (np.linalg.norm(d) + 1e-9)
            up = np.cross(d, [0.3, 0.9, 0.1]) if up is None else up - d * up.dot(d)
            up /= np.linalg.norm(up)
            side = np.cross(d, up)
            for k in range(sides + 1):
                t = 2 * np.pi * k / sides
                n = up * np.cos(t) + side * np.sin(t)
                self.p.append(p + n * radii[i])
                self.n.append(n)
                self.uv.append((u0 + 0.25 * (0.02 + 0.96 * k / sides), 0.01 + 0.48 * abs((i * 0.37) % 2 - 1)))
        for i in range(len(path) - 1):
            for k in range(sides):
                a = start + i * (sides + 1) + k
                b = a + sides + 1
                self.t += [(a, a + 1, b + 1), (a, b + 1, b)]

    def done(self):
        p, n = np.array(self.p, np.float32), np.array(self.n, np.float32)
        t = np.array(self.t, np.int32)
        return p[:, [0, 2, 1]], n[:, [0, 2, 1]], np.array(self.uv, np.float32), t[:, ::-1]


def round_tree(kind, grey, crown, seed, level, spread=1.0):
    """Unit-height tree: trunk, limbs and leaf cards placed in clumps around limb ends."""
    pl = Plant(seed)
    rng = pl.rng
    low, high, radius = crown
    top = np.array([rng.normal(0, 0.02), rng.normal(0, 0.02), low + 0.3 * (high - low)])
    trunk = [np.array([0, 0, -0.03]), np.array([0.004, 0, 0.1]), np.array([rng.normal(0, 0.012), 0.008, low * 0.7]), top]
    pl.limb(trunk, [0.036, 0.026, 0.021, 0.014], [9, 6, 4][level], grey)
    ends = []
    for k in range(13):
        a = k * 2.4 + rng.normal(0, 0.25)
        f = (k + 0.5) / 13
        z = low + (high - low) * (0.16 + 0.80 * f)
        r = radius * np.sqrt(max(0.05, 1 - (1.9 * f - 0.85) ** 2)) * rng.uniform(0.62, 0.92) * spread
        end = np.array([np.cos(a) * r, np.sin(a) * r, z])
        root = top * (0.62 + 0.38 * f) if f < 0.7 else top
        mid = (root + end) / 2 + [0, 0, -0.02]
        if level < 2:
            pl.limb([root, mid, end], [0.0115, 0.008, 0.003], [5, 3][level], grey)
        ends.append(end)
    ends.append(np.array([0, 0, high - 0.12 * (high - low)]))
    centre = np.array([0, 0, low + 0.36 * (high - low)])
    count, size = [(46, 0.135), (13, 0.235), (3, 0.42)][level]
    for end in ends:
        for _ in range(count):
            d = rng.normal(0, 1, 3)
            d /= np.linalg.norm(d)
            at = end + d * np.array([1, 1, 0.72]) * radius * 0.42 * rng.random() ** 0.4
            pl.card(at, size * rng.uniform(0.75, 1.25) * radius / 0.33, kind, centre)
    return pl.done()


def column_tree(kind, seed, level):
    """Tall drooping mast tree (the common 'Ashoka' row along Kathmandu walls)."""
    pl = Plant(seed)
    rng = pl.rng
    pl.limb([np.array([0, 0, z]) for z in (-0.02, 0.5, 0.97)], [0.02, 0.013, 0.004], [7, 5, 3][level], False)
    count, size = [(620, 0.105), (180, 0.19), (44, 0.36)][level]
    for _ in range(count):
        z = rng.uniform(0.12, 0.97)
        r = 0.115 * min(1, (1.02 - z) * 3.2) * min(1, z * 4) * rng.uniform(0.5, 1)
        a = rng.uniform(0, 2 * np.pi)
        at = np.array([np.cos(a) * r, np.sin(a) * r, z])
        pl.card(at, size * rng.uniform(0.8, 1.2), kind, np.array([0, 0, z - 0.03]),
                np.array([np.cos(a) * 0.5, np.sin(a) * 0.5, 0.9]))  # fmt: skip
    return pl.done()


def pine(kind, seed, level):
    pl = Plant(seed)
    rng = pl.rng
    pl.limb([np.array([0, 0, z]) for z in (-0.02, 0.5, 0.98)], [0.022, 0.015, 0.003], [7, 5, 3][level], False)
    rings = [22, 13, 6][level]
    for i in range(rings):
        z = 0.2 + 0.78 * i / (rings - 1)
        reach = 0.235 * (1.04 - z) ** 0.8 + 0.015
        for k in range([9, 6, 4][level]):
            a = i * 1.3 + 2 * np.pi * k / [9, 6, 4][level] + rng.normal(0, 0.15)
            d = np.array([np.cos(a), np.sin(a), 0.12])
            for f in ((0.35, 0.8), (0.55,), (0.55,))[level]:
                at = np.array([0, 0, z]) + d * reach * f
                size = [reach * 0.75 + 0.05, reach * 1.15 + 0.06, reach * 1.5 + 0.1][level]
                pl.card(at, size, kind, np.array([0, 0, z - 0.12]), d)
    return pl.done()


def trees(out):
    leaf_atlas(out)
    plans = {
        "tree0": lambda s: round_tree(0, False, (0.36, 1.0, 0.36), 11, s),
        "tree1": lambda s: round_tree(1, True, (0.30, 1.0, 0.46), 12, s, 1.05),
        "tree2": lambda s: column_tree(2, 13, s),
        "tree3": lambda s: round_tree(3, True, (0.40, 1.0, 0.42), 14, s),
        "tree4": lambda s: pine(4, 15, s),
        "tree5": lambda s: round_tree(5, False, (0.34, 1.0, 0.30), 16, s),
    }
    for name, plan in plans.items():
        write(out / f"{name}.kmd", [[plan(0)], [plan(1)], [plan(2)]])


def umbrella(m, x, y, high, r, colours):
    m.tube("steel", [(x, y, 0), (x, y, high)], 0.018, 8)
    n = 8
    for k in range(n):
        a, b = 2 * np.pi * k / n, 2 * np.pi * (k + 1) / n
        pts, faces = [], []
        for i in range(6):
            f = i / 5
            for t in np.linspace(a, b, 5):
                sag = 1 - 0.07 * f * np.sin((t - a) / (b - a) * np.pi)
                pts.append((x + np.cos(t) * r * f * sag, y + np.sin(t) * r * f * sag, high - 0.42 * r * f**1.7))
        for i in range(5):
            for j in range(4):
                faces.append((i * 5 + j, i * 5 + j + 1, (i + 1) * 5 + j + 1, (i + 1) * 5 + j))
        o = m.mesh(colours[k % len(colours)], pts, faces, angle=60)
        if o.data.polygons[-1].normal.z < 0:
            o.data.flip_normals()
        m.tube("steel", [(x, y, high - 0.01), (x + np.cos(a) * r, y + np.sin(a) * r, high - 0.43 * r)], 0.005, 4)


def pile(m, surface, centre, half, r, rng, layers=3):
    for z in range(layers):
        nx, ny = max(1, int(half[0] / r) - z), max(1, int(half[1] / r) - z)
        for i in range(nx):
            for j in range(ny):
                at = (centre[0] + (2 * i - nx + 1) * r + rng.normal(0, r * 0.12),
                      centre[1] + (2 * j - ny + 1) * r + rng.normal(0, r * 0.12), centre[2] + r + z * r * 1.45)  # fmt: skip
                m.ball(surface, at, (r, r, r * 0.95), 9, 6)


def crate(m, x, y, z, w, d, h):
    for s in SIDES:
        for k in range(2):
            m.box("wood", (x, y + s * d / 2, z + h * (0.28 + 0.46 * k)), (w, 0.014, h * 0.36), 0.003, segments=1)
            m.box("wood", (x + s * w / 2, y, z + h * (0.28 + 0.46 * k)), (0.014, d, h * 0.36), 0.003, segments=1)
        for q in SIDES:
            m.box("wood", (x + s * (w / 2 - 0.02), y + q * (d / 2 - 0.02), z + h / 2), (0.03, 0.03, h), 0.003, segments=1)
    m.box("wood", (x, y, z + h * 0.45), (w - 0.02, d - 0.02, 0.02), 0, segments=1)


def stall(m):
    rng = np.random.default_rng(3)
    m.box("wood", (0, 0, 0.68), (1.7, 0.85, 0.04), 0.008)
    for x in SIDES:
        for y in SIDES:
            m.box("wood", (x * 0.78, y * 0.36, 0.34), (0.05, 0.05, 0.68), 0.006)
    m.box("blue", (0, 0.43, 0.46), (1.68, 0.01, 0.42), 0.004)
    for k, fruit in enumerate(("orange", "apple", "banana", "green")):
        x = -0.63 + 0.42 * k
        crate(m, x, 0.02, 0.70, 0.40, 0.66, 0.13)
        pile(m, fruit, (x, 0.02, 0.76), (0.17, 0.29), 0.045 if k != 3 else 0.06, rng)
    umbrella(m, 0.1, -0.42, 2.25, 1.25, ["red", "white"])
    for k in range(3):
        m.ball("sack", (-0.95 - 0.1 * (k % 2), -0.3 + 0.34 * k, 0.24), (0.2, 0.17, 0.26))
    m.box("wood", (0.95, -0.55, 0.38), (0.34, 0.34, 0.04), 0.01)
    for x in SIDES:
        for y in SIDES:
            m.box("wood", (0.95 + x * 0.13, -0.55 + y * 0.13, 0.19), (0.035, 0.035, 0.38), 0.005)


def cart(m):
    """Bicycle fruit cart."""
    rng = np.random.default_rng(5)
    for y, x in ((-0.85, 0), (0.55, -0.46), (0.55, 0.46)):
        m.spin("tyre", [(0.016, 0.30), (0.02, 0.325), (0, 0.34), (-0.02, 0.325), (-0.016, 0.30)], (x, y, 0.34), sides=30)
        m.spin("steel", [(-0.012, 0.30), (0.012, 0.30)], (x, y, 0.34), sides=30)
        for k in range(14):
            t = 2 * np.pi * k / 14
            m.tube("steel", [(x, y, 0.34), (x, y + 0.3 * np.sin(t), 0.34 + 0.3 * np.cos(t))], 0.003, 4, caps=False)
    m.tube("green", [(0, -0.85, 0.34), (0, -0.5, 0.36), (0, -0.05, 0.38)], 0.018, 7)
    m.tube("green", [(0, -0.5, 0.36), (0, -0.62, 0.84)], 0.018, 7)
    m.tube("green", [(0, -0.58, 0.72), (0, 0.0, 0.78)], 0.018, 7)
    m.ball("seat", (0, -0.64, 0.88), (0.09, 0.14, 0.035))
    m.tube("steel", [(-0.26, -0.03, 1.02), (0, 0.02, 0.98), (0.26, -0.03, 1.02)], 0.012, 7)
    m.box("wood", (0, 0.55, 0.62), (1.0, 1.15, 0.05), 0.01)
    for s in SIDES:
        m.box("blue", (s * 0.49, 0.55, 0.72), (0.02, 1.15, 0.16), 0.006)
        m.box("blue", (0, 0.55 + s * 0.57, 0.72), (1.0, 0.02, 0.16), 0.006)
    pile(m, "orange", (-0.22, 0.32, 0.65), (0.22, 0.28), 0.045, rng)
    pile(m, "apple", (0.24, 0.32, 0.65), (0.22, 0.28), 0.045, rng)
    pile(m, "banana", (-0.22, 0.84, 0.65), (0.22, 0.22), 0.045, rng)
    pile(m, "green", (0.24, 0.84, 0.65), (0.22, 0.22), 0.06, rng)
    umbrella(m, 0, 0.55, 2.05, 0.95, ["blue", "gold"])


def tank(m):
    """Polyethylene water tank on a steel stand."""
    for x in SIDES:
        for y in SIDES:
            m.tube("iron", [(x * 0.42, y * 0.42, 0), (x * 0.42, y * 0.42, 0.55)], 0.022, 6)
        m.tube("iron", [(x * 0.42, -0.42, 0.02), (x * 0.42, 0.42, 0.53)], 0.012, 5)
    m.box("iron", (0, 0, 0.56), (0.96, 0.96, 0.05), 0.005)
    wall = [(0.58, 0.001), (0.58, 0.48)]
    for k in range(9):
        wall += [(0.62 + 0.095 * k, 0.505), (0.665 + 0.095 * k, 0.485)]
    wall += [(1.50, 0.49), (1.60, 0.42), (1.68, 0.24), (1.69, 0.19), (1.74, 0.185), (1.75, 0.001)]
    m.spin("tank", wall, (0, 0, 0), "z", 32)
    m.tube("white", [(0.5, 0, 0.66), (0.62, 0, 0.66), (0.62, 0, 0.0)], 0.018, 6)


def solar(m):
    """Roof solar water heater."""
    for k in range(15):
        x = -0.84 + 0.12 * k
        m.tube("panel", [(x, 0.62, 0.16), (x, -0.55, 1.12)], 0.027, 8)
    m.tube("steel", [(-1.0, -0.66, 1.25), (1.0, -0.66, 1.25)], 0.19, 22)
    for s in SIDES:
        m.tube("iron", [(s * 0.9, 0.68, 0), (s * 0.9, 0.62, 0.13), (s * 0.9, -0.6, 1.1)], 0.018, 6)
        m.tube("iron", [(s * 0.9, -0.7, 0), (s * 0.9, -0.66, 1.08)], 0.018, 6)
    m.box("steel", (0, 0.1, 0.52), (1.86, 1.2, 0.006), 0, (-0.69, 0, 0), 1)


def pots(m):
    rng = np.random.default_rng(8)
    for k in range(4):
        x = -0.6 + 0.4 * k + rng.normal(0, 0.03)
        y = rng.normal(0, 0.05)
        r = rng.uniform(0.11, 0.16)
        m.spin("clay", [(0, 0.001), (0, r * 0.7), (r * 1.6, r), (r * 1.6, r * 1.12), (r * 1.85, r * 1.12), (r * 1.85, r * 0.9),
                        (r * 1.6, 0.001)], (x, y, 0), "z", 18)  # fmt: skip
        for _ in range(60):
            d = rng.normal(0, 1, 3)
            d /= np.linalg.norm(d)
            at = np.array([x, y, r * 2 + 0.17]) + d * [0.15, 0.15, 0.19] * rng.random() ** 0.4
            tip = at + d * 0.08 + [0, 0, 0.03]
            side = np.cross(d, [0.2, 0.3, 1]) * 0.025
            m.mesh("leaf", [at, at + d * 0.04 + side, tip, at + d * 0.04 - side], [(0, 1, 2, 3)])
            if k % 2 and rng.random() < 0.3:
                m.ball("marigold", tip, (0.026, 0.026, 0.02), 7, 5)


def tea(m):
    """Low table, stools, kettle and glasses outside a tea shop."""
    m.box("wood", (0, 0, 0.5), (0.8, 0.5, 0.035), 0.01)
    for x in SIDES:
        for y in SIDES:
            m.box("wood", (x * 0.35, y * 0.2, 0.25), (0.04, 0.04, 0.5), 0.006)
    for k, (x, y) in enumerate(((-0.65, 0.25), (0.62, 0.3), (0.1, 0.62), (-0.1, -0.6))):
        surface = ("red", "blue", "green", "red")[k]
        m.spin(surface, [(0, 0.16), (0.37, 0.12), (0.395, 0.125), (0.41, 0.11), (0.412, 0.001)], (x, y, 0), "z", 18)
    m.ball("steel", (0.18, 0.05, 0.62), (0.085, 0.085, 0.085))
    m.tube("steel", [(0.25, 0.05, 0.62), (0.33, 0.05, 0.70)], [0.016, 0.009], 7)
    m.tube("trim", curve([(0.10, 0.05, 0.69), (0.18, 0.05, 0.76), (0.26, 0.05, 0.69)], 5), 0.007, 6)
    for k in range(4):
        m.spin("gold", [(0, 0.001), (0, 0.021), (0.07, 0.025)], (-0.25 + 0.1 * k, -0.08 + 0.05 * (k % 2), 0.518), "z", 10)


def goods(m):
    """Sacks, crates and gas cylinders stacked outside a shop."""
    rng = np.random.default_rng(9)
    for k in range(3):
        m.ball("sack", (-0.55 + 0.33 * k, 0.05 * (k % 2), 0.27), (0.18, 0.2, 0.28), 14, 9)
        m.spin("sack", [(0, 0.03), (0.05, 0.09), (0.04, 0.001)], (-0.55 + 0.33 * k, 0.05 * (k % 2), 0.53), "z", 10)
    crate(m, 0.55, 0, 0, 0.48, 0.34, 0.27)
    crate(m, 0.56, 0.01, 0.28, 0.48, 0.34, 0.27)
    pile(m, "apple", (0.56, 0.01, 0.42), (0.2, 0.13), 0.045, rng, 2)
    m.spin("red", [(0.02, 0.001), (0.02, 0.15), (0.07, 0.165), (0.47, 0.165), (0.57, 0.10), (0.58, 0.001)],
           (0.97, 0.02, 0), "z", 20)  # fmt: skip
    m.spin("red", [(0.55, 0.085), (0.69, 0.085), (0.69, 0.075), (0.55, 0.075)], (0.97, 0.02, 0), "z", 18)


def parked(m):
    made = motorcycle()
    m.parts = made.parts
    m.tube("iron", [(-0.1, -1.02, 0.25), (-0.24, -0.98, 0.0)], 0.012, 7)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", default="trees,parked,stall,cart,tank,solar,pots,tea,goods")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    wanted = args.only.split(",")
    if "trees" in wanted:
        trees(args.out)
    # name: builder, texture size, share kept near, share kept far
    props = {
        "parked": (parked, 1024, 0.35, 0.07), "stall": (stall, 1024, 0.6, 0.12), "cart": (cart, 1024, 0.6, 0.12),
        "tank": (tank, 512, 0.9, 0.2), "solar": (solar, 512, 0.8, 0.2), "pots": (pots, 512, 1, 0.3),
        "tea": (tea, 512, 0.8, 0.2), "goods": (goods, 512, 0.8, 0.2),
    }  # fmt: skip
    for name, (build, size, near, far) in props.items():
        if name not in wanted:
            continue
        fresh()
        m = Model()
        build(m)
        obj = m.join(name)
        unwrap(obj)
        save_textures(args.out, name, bake(obj, size), PAINTS[:5] if name == "parked" else None)
        write(args.out / f"{name}.kmd", [[arrays(obj, near)], [arrays(obj, far)]])
    bpy.ops.wm.read_factory_settings(use_empty=True)


if __name__ == "__main__":
    main()
