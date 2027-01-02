"""Model generic Newar temples for mapped footprints: tiered roofs, a stone spire, shrines and chaityas.

No monument is copied or measured. Each model fills a 10 m by 10 m base and is stretched to the
mapped footprint in the viewer. Brick, tile and stone use the city's tiling textures in metres.

    python scripts/core120_kit_temples.py --out .ktdt_cache/core120/kit
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core120_kit_shapes as kit
from core120_kit_shapes import (
    Model,
    arrays,
    bake,
    curve,
    save_textures,
    unwrap,
    write,
)

SIDES = (-1, 1)
TILED = {"brick": 4.0, "rooftile": 9.0, "slabstone": 6.0}
kit.SURFACES.update(
    {
        "brick": ("8A4630", 0, 0.15, 0, 0), "rooftile": ("7A4030", 0, 0.15, 0, 0), "slabstone": ("8C857A", 0, 0.15, 0, 0),
        "carved": ("3B2417", 0, 0.34, 0, 0.25), "gilt": ("C98F2B", 0.85, 0.72, 0, 0.12), "void": ("0C0806", 0, 0.1, 0, 0),
        "ochre": ("B4532A", 0, 0.25, 0, 0.2), "plaster": ("E9E5DA", 0, 0.2, 0, 0.35), "greystone": ("7F7A72", 0, 0.2, 0, 0.45),
        "cloth5": ("B3261E", 0, 0.1, 0, 0.1),
    }  # fmt: skip
)


def ring(half, z):
    return [(-half, -half, z), (half, -half, z), (half, half, z), (-half, half, z)]


def frustum(m, surface, low, high, z0, z1, cap=True):
    pts = ring(low, z0) + ring(high, z1)
    faces = [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)]
    if cap:
        faces += [(4, 5, 6, 7)]
    return m.mesh(surface, pts, faces, smooth=False)


def lion(m, x, y, z):
    """Seated stone guardian facing the front."""
    stone = "greystone"
    m.box(stone, (x, y, z + 0.05), (0.34, 0.50, 0.10), 0.015, segments=1)
    m.ball(stone, (x, y + 0.10, z + 0.26), (0.14, 0.17, 0.17), 12, 8)
    m.tube(stone, [(x, y + 0.08, z + 0.24), (x, y - 0.02, z + 0.42), (x, y - 0.07, z + 0.58)], [0.13, 0.13, 0.10], 9)
    for s in SIDES:
        m.tube(stone, [(x + s * 0.08, y - 0.08, z + 0.46), (x + s * 0.085, y - 0.14, z + 0.26), (x + s * 0.085, y - 0.15, z + 0.12)], [0.05, 0.04, 0.045], 7)
        m.ball(stone, (x + s * 0.085, y - 0.18, z + 0.125), (0.05, 0.07, 0.035), 8, 5)
        m.ball(stone, (x + s * 0.13, y + 0.06, z + 0.20), (0.06, 0.13, 0.10), 9, 6)
        m.ball(stone, (x + s * 0.085, y - 0.05, z + 0.79), (0.03, 0.02, 0.045), 7, 5)
        m.ball("void", (x + s * 0.045, y - 0.178, z + 0.70), (0.014, 0.012, 0.014), 6, 4)
    for i in range(11):
        t = np.radians(-50 + 280 * i / 10)
        m.ball(stone, (x + np.cos(t) * 0.125, y - 0.04, z + 0.66 + np.sin(t) * 0.125), (0.045, 0.06, 0.045), 7, 5)
    m.ball(stone, (x, y - 0.08, z + 0.67), (0.105, 0.11, 0.11), 12, 8)
    m.ball(stone, (x, y - 0.185, z + 0.635), (0.06, 0.06, 0.05), 9, 6)
    m.tube(stone, curve([(x, y + 0.24, z + 0.16), (x, y + 0.30, z + 0.36), (x, y + 0.20, z + 0.52)], 4), 0.03, 6)


def steps(m, half, count, rise, back):
    """Stone plinth with a flight of steps and guardians on the front (south) side."""
    z = 0.0
    for _ in range(count):
        frustum(m, "slabstone", half, half, z - (0.6 if z == 0 else 0), z + rise)
        frustum(m, "slabstone", half + 0.05, half + 0.05, z + rise - 0.10, z + rise)
        z += rise
        half -= back
    top = half + back
    run = count * back
    for i in range(count * 2):
        depth = run * (1 - i / (count * 2)) + 0.25
        high = rise / 2 * (i + 1)
        m.box("slabstone", (0, -top - depth / 2 + 0.1, high - rise / 4), (1.5, depth, rise / 2), 0)
    for i in range(count):
        for s in SIDES:
            y = -top - back * (count - 1 - i) - 0.28 + back * 0.2
            lion(m, s * 1.0, y, rise * (i + 1))
    return z, top


def roof(m, half, z, over, rise, collar, gilt=False):
    """One pent roof with upturned corners, rafters, struts and hanging bells; z is the wall top."""
    surface = "gilt" if gilt else "rooftile"
    eave, low = half + over, z - over * 0.34
    n = 12
    for side in range(4):
        pts, faces = [], []
        for j in range(5):
            f = j / 4
            reach = eave + (collar - eave) * f
            high = low + (rise + over * 0.34) * (f**1.12)
            for i in range(n + 1):
                a = -1 + 2 * i / n
                lift = 0.22 * over * abs(a) ** 6 * (1 - f) ** 1.5
                p = Vector((a * reach, -reach, high + lift))
                for _ in range(side):
                    p = Vector((-p.y, p.x, p.z))
                pts.append(p)
        for j in range(4):
            for i in range(n):
                a = j * (n + 1) + i
                faces.append((a, a + 1, a + n + 2, a + n + 1))
        obj = m.mesh(surface, pts, faces, angle=50)
        if obj.data.polygons[0].normal.z < 0:
            obj.data.flip_normals()
        under = m.mesh("carved", [p - Vector((0, 0, 0.09)) for p in pts], faces, angle=50)
        if under.data.polygons[0].normal.z > 0:
            under.data.flip_normals()

        def spin(p, side=side):
            p = Vector(p)
            for _ in range(side):
                p = Vector((-p.y, p.x, p.z))
            return p

        edge = []
        for i in range(n + 1):
            a = -1 + 2 * i / n
            edge.append(spin((a * eave, -eave, low + 0.22 * over * abs(a) ** 6 - 0.05)))
        m.tube("gilt" if gilt else "ochre", edge, 0.055, 5)
        count = max(5, int(eave * 2 / 0.42))
        for i in range(count):  # rafter ends and bells
            x = (i + 0.5) / count * 2 - 1
            lift = 0.22 * over * abs(x) ** 6
            m.tube("carved", [spin((x * half * 0.98, -half, z + 0.02)), spin((x * eave * 0.99, -eave + 0.04, low + lift - 0.13))],
                   0.035, 4, caps=False)  # fmt: skip
            if i % 2 == 0:
                c = spin((x * eave, -eave, low + lift - 0.17))
                m.spin("gilt", [(0, 0.001), (-0.02, 0.022), (-0.09, 0.035), (-0.09, 0.001)], c, "z", 7)
        struts = max(3, int(half * 2 / 0.95))
        for i in range(struts):  # carved struts lean out under the eaves
            x = ((i + 0.5) / struts * 2 - 1) * half * 0.94
            a, b = spin((x, -half - 0.02, z - over * 0.85)), spin((x * 1.05, -half - over * 0.70, low + over * 0.18))
            m.tube("carved", [a, (a + b) / 2, b], [0.05, 0.075, 0.05], 5)
        hip = [spin((-eave * (1 - f) - collar * f, -eave * (1 - f) - collar * f,
                     low + (rise + over * 0.34) * f**1.12 + 0.22 * over * (1 - f) ** 1.5 + 0.03)) for f in np.linspace(0, 1, 6)]  # fmt: skip
        m.tube("gilt" if gilt else "ochre", hip, 0.06, 6)
        tip = hip[0]
        m.tube("gilt", curve([tip, tip + (tip - hip[1]).normalized() * 0.16 + Vector((0, 0, 0.07)),
                              tip + (tip - hip[1]).normalized() * 0.22 + Vector((0, 0, 0.24))], 4), [0.045] * 8 + [0.01], 6)  # fmt: skip
    return z + rise


def cella(m, half, z, high, doors=True):
    """Brick core with cornices, carved doors and side lattices."""
    frustum(m, "brick", half, half, z, z + high, False)
    for at, out, h in ((0.02, 0.07, 0.16), (high - 0.20, 0.12, 0.20), (high - 0.42, 0.06, 0.08)):
        frustum(m, "carved", half + out, half + out, z + at, z + at + h)
    w = min(1.15, half * 0.62)
    tall = min(high * 0.66, 2.1)
    for side in range(4):

        def spin(p, side=side):
            p = Vector(p)
            for _ in range(side):
                p = Vector((-p.y, p.x, p.z))
            return p

        def block(surface, x, y, zc, sx, sy, sz):
            size = (sx, sy, sz) if side % 2 == 0 else (sy, sx, sz)
            m.box(surface, spin((x, -half - y, zc)), size, 0.008, segments=1)

        if doors:
            block("void", 0, 0.0, z + 0.2 + tall / 2, w, 0.04, tall)
            for s in SIDES:
                for k in range(3):
                    block("carved", s * (w / 2 + 0.06 + 0.09 * k), 0.10 - 0.03 * k, z + 0.2 + tall / 2, 0.08, 0.12, tall + 0.1)
            block("carved", 0, 0.10, z + 0.27 + tall, w + 1.1, 0.20, 0.16)
            block("carved", 0, 0.08, z + 0.20, w + 0.8, 0.22, 0.12)
            pts = [spin((np.cos(t) * (w * 0.62), -half - 0.16, z + 0.36 + tall + np.sin(t) * w * 0.55))
                   for t in np.linspace(0, np.pi, 13)]  # fmt: skip
            centre = spin((0, -half - 0.24, z + 0.40 + tall))
            obj = m.mesh("gilt", [centre, *pts], [(0, i, i + 1) for i in range(1, 13)], angle=60)
            if obj.data.polygons[0].normal.dot(Vector((centre.x, centre.y, 0))) < 0:
                obj.data.flip_normals()
            m.tube("gilt", pts, 0.05, 6)
            if half > 2.0:
                for s in SIDES:
                    x = s * (w / 2 + (half - w / 2) * 0.60)
                    wide = min(0.85, half * 0.28)
                    block("void", x, 0.0, z + high * 0.48, wide, 0.03, wide * 1.05)
                    for k in range(7):
                        block("carved", x - wide / 2 + wide * (k + 0.5) / 7, 0.03, z + high * 0.48, 0.028, 0.03, wide)
                        block("carved", x, 0.035, z + high * 0.48 - wide / 2 + wide * (k + 0.5) / 7, wide, 0.03, 0.028)
                    block("carved", x, 0.07, z + high * 0.48 + wide * 0.62, wide + 0.55, 0.14, 0.12)
                    block("carved", x, 0.07, z + high * 0.48 - wide * 0.62, wide + 0.55, 0.14, 0.12)


def finial(m, z, size):
    m.spin("gilt", [(0, 0.001), (0, 0.34), (0.10, 0.36), (0.16, 0.22), (0.34, 0.30), (0.50, 0.27), (0.62, 0.12), (0.70, 0.17),
                    (0.78, 0.09), (1.05, 0.05), (1.30, 0.001)], (0, 0, 0), "z", 16).data.transform(Matrix.Translation((0, 0, z)) @ Matrix.Scale(size, 4))  # fmt: skip
    for s in SIDES:
        m.tube("gilt", [(0, 0, z + 0.5 * size), (s * 0.34 * size, 0, z + 0.62 * size), (s * 0.36 * size, 0, z + 0.9 * size)],
               0.018 * size, 5)  # fmt: skip


def pagoda(tiers, plinth, rise, back, body, gilt=False):
    m = Model()
    z, top = steps(m, 5.0, plinth, rise, back)
    half = top - 1.0
    for s in SIDES:
        for q in SIDES:  # colonnade posts
            m.box("carved", (s * (half + 0.62), q * (half + 0.62), z + body * 0.45), (0.17, 0.17, body * 0.9), 0.02)
    high = body
    for k in range(tiers):
        cella(m, half, z, high, k == 0)
        over = 1.55 * (0.84**k) * (top / 3.6) ** 0.35
        last = k == tiers - 1
        collar = half * 0.62 if not last else 0.14
        lift = (half + over - collar) * (0.50 if not last else 0.74)
        z = roof(m, half, z + high, over, lift, collar, gilt) - 0.06
        half = collar
        high = max(0.95, body * 0.46)
    finial(m, z - 0.05, 1.15)
    m.tube("gilt", curve([(0.10, -0.12, z), (0.16, -half - 1.2, z - 1.0), (0.18, -half - 2.3, z - 2.6)], 6), 0.02, 4)
    return m


def spire(_=0):
    """Stone temple: arcaded storeys with corner pavilions below a curved tower."""
    m = Model()
    z, top = steps(m, 5.0, 3, 0.55, 0.55)
    half = top - 0.55
    for k in range(3):
        h = 1.9 - 0.3 * k
        frustum(m, "slabstone", half * 0.62, half * 0.62, z, z + h)
        frustum(m, "slabstone", half + 0.14, half + 0.14, z + h - 0.16, z + h)
        n = 5 - k
        for side in range(4):
            for i in range(n + 1):
                p = Vector((-half + 2 * half * i / n, -half, 0))
                for _ in range(side):
                    p = Vector((-p.y, p.x, 0))
                m.tube("greystone", [p + Vector((0, 0, z)), p + Vector((0, 0, z + 0.2)), p + Vector((0, 0, z + h - 0.35)),
                                     p + Vector((0, 0, z + h - 0.12))], [0.16, 0.10, 0.10, 0.19], 8)  # fmt: skip
        z += h
        for s in SIDES:
            for q in (*SIDES, 0):
                for x, y in ((s * half * 0.86, q * half * 0.86), (q * half * 0.86, s * half * 0.86)):
                    frustum(m, "slabstone", 0.30, 0.30, 0, 0.4)
                    m.parts[-1].data.transform(Matrix.Translation((x, y, z)))
                    m.spin("greystone", [(0.4, 0.34), (0.55, 0.27), (0.85, 0.12), (1.0, 0.001)], (x, y, z), "z", 10)
                    m.ball("gilt", (x, y, z + 1.03), (0.05, 0.05, 0.1), 7, 5)
        half *= 0.72
    rows = [(0, 1.0), (0.18, 1.0), (0.40, 0.92), (0.62, 0.74), (0.80, 0.52), (0.92, 0.32), (1.0, 0.20)]
    tall, wide = 5.2, half * 0.95
    for a, b in zip(rows, rows[1:]):
        for w, d in ((1.0, 0.62), (0.62, 1.0), (0.84, 0.84)):
            pts = [(s * wide * r[1] * w, q * wide * r[1] * d, z + tall * r[0]) for r in (a, b) for s, q in
                   ((-1, -1), (1, -1), (1, 1), (-1, 1))]  # fmt: skip
            obj = m.mesh("slabstone", pts, [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)] + [(4, 5, 6, 7)], False)
            kit.fix_normals(obj)
    for i in range(14):
        f = (i + 0.5) / 14
        r = np.interp(f, [q[0] for q in rows], [q[1] for q in rows]) * wide
        frustum(m, "slabstone", r * 0.90, r * 0.90, z + tall * f - 0.035, z + tall * f + 0.035)
    m.spin("greystone", [(0, 0.30), (0.10, 0.42), (0.22, 0.42), (0.30, 0.26)], (0, 0, z + tall), "z", 18)
    finial(m, z + tall + 0.28, 0.85)
    return m


def shrine(_=0):
    """Small single-roof shrine, drawn at 10 m and scaled down on site."""
    m = Model()
    z, top = steps(m, 5.0, 2, 0.9, 0.6)
    half = top - 0.8
    cella(m, half, z, 6.0)
    z = roof(m, half, z + 6.0, 2.2, (half + 2.2) * 0.72, 0.3, False)
    finial(m, z - 0.1, 2.6)
    return m


def chaitya(_=0):
    m = Model()
    z = 0.0
    for half in (5.0, 4.3, 3.6):
        frustum(m, "plaster", half, half, z - (0.5 if z == 0 else 0), z + 0.9)
        frustum(m, "plaster", half + 0.15, half + 0.15, z + 0.70, z + 0.9)
        z += 0.9
    m.spin("plaster", [(0, 3.4), (0.4, 3.45), (1.4, 3.3), (2.4, 2.7), (3.1, 1.7), (3.4, 0.8)], (0, 0, z), "z", 32)
    frustum(m, "gilt", 0.95, 0.95, z + 3.2, z + 4.3)
    for i in range(13):
        m.spin("gilt", [(0, 0.001), (0, 0.95 - 0.065 * i), (0.14, 0.95 - 0.065 * i), (0.20, 0.001)], (0, 0, z + 4.3 + 0.22 * i), "z", 14)
    m.spin("gilt", [(0, 0.1), (0.1, 0.55), (0.2, 0.5), (0.3, 0.1)], (0, 0, z + 7.2), "z", 14)
    finial(m, z + 7.4, 0.9)
    for side in range(4):
        p = Vector((0, -3.3, z + 0.9))
        for _ in range(side):
            p = Vector((-p.y, p.x, p.z))
        m.ball("gilt", p, (0.55, 0.55, 0.9), 12, 8)
    return m


def metres(obj, tile):
    """Box-project texture coordinates in real metres; slopes measure along the fall line."""
    layer = obj.data.uv_layers.active or obj.data.uv_layers.new()
    for poly in obj.data.polygons:
        n = poly.normal
        if abs(n.z) > 0.96:
            u, v = Vector((1, 0, 0)), Vector((0, 1, 0))
        else:
            u = Vector((-n.y, n.x, 0)).normalized()
            v = n.cross(u)
            v = v if v.z > 0 else -v
        for i in poly.loop_indices:
            p = obj.data.vertices[obj.data.loops[i].vertex_index].co
            layer.data[i].uv = (p.dot(u) / tile, p.dot(v) / tile)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    plans = {
        "pagoda2": lambda: pagoda(2, 2, 0.42, 0.40, 2.5),
        "pagoda3": lambda: pagoda(3, 3, 0.45, 0.42, 2.5),
        "pagoda3high": lambda: pagoda(3, 7, 0.52, 0.34, 2.2),
        "pagodagilt": lambda: pagoda(2, 1, 0.45, 0.40, 3.0, True),
        "spire": spire, "shrine": shrine, "chaitya": chaitya,
    }  # fmt: skip
    for name, build in plans.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        m = build()
        whole = {k: [p for p in m.parts if p.data.materials[0].name.split(".")[0] == k] for k in TILED}
        rest = [p for p in m.parts if p.data.materials[0].name.split(".")[0] not in TILED]
        body = Model()
        body.parts = rest
        obj = body.join(name)
        unwrap(obj)
        save_textures(args.out, name, bake(obj, 1024, 16))
        near, far = [], []
        for k, size in TILED.items():
            if whole[k]:
                group = Model()
                group.parts = whole[k]
                part = group.join(k)
                metres(part, size)
            else:  # keep the same material order in every temple
                part = Model().mesh(k, [(0, 0, 0), (0, 0, 0.001), (0.001, 0, 0)], [(0, 1, 2)])
                metres(part, size)
            near.append(arrays(part))
            far.append(arrays(part))
        near.append(arrays(obj))
        far.append(arrays(obj, 0.22))
        write(args.out / f"{name}.kmd", [near, far])


if __name__ == "__main__":
    main()
