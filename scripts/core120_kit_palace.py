"""Model the repeated palace parts: carved windows, bays, doors, struts and the white neoclassical bays.

Generic Newar forms from general knowledge, not copies of one monument. The wall plane is y = 0 and
parts stand out towards -y; scripts/core120_palaces.py places them on mapped outlines.

    python scripts/core120_kit_palace.py --out <folder>
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core120_kit_shapes as kit
from core120_kit_shapes import Model, arrays, bake, curve, save_textures, unwrap, write
from core120_kit_temples import SIDES

kit.SURFACES.update(
    {
        "carved": ("442917", 0, 0.36, 0, 0.3), "dark": ("2A190F", 0, 0.3, 0, 0.2), "gilt": ("C98F2B", 0.85, 0.72, 0, 0.12),
        "void": ("0B0706", 0, 0.1, 0, 0), "ochre": ("B4532A", 0, 0.25, 0, 0.2), "plaster": ("E7E2D4", 0, 0.24, 0, 0.45),
        "shutter": ("3D5A4A", 0, 0.35, 0, 0.35), "slab": ("8C857A", 0, 0.2, 0, 0.4), "glaze": ("18222A", 0.1, 0.93, 0, 0.1),
        "red5": ("8E2A1E", 0, 0.3, 0, 0.2),
    }  # fmt: skip
)


def lattice(m, x, y, z, wide, tall, cell=0.105, surface="carved"):
    """Diagonal wooden lattice in front of a dark opening."""
    m.box("void", (x, y + 0.05, z), (wide, 0.02, tall), 0)
    n = int((wide + tall) / cell / 1.414)
    for s in SIDES:
        for i in range(-n, n + 1):
            c = i * cell * 1.414
            pts = []
            for u in (-wide / 2, wide / 2):
                v = s * u + c
                if abs(v) <= tall / 2:
                    pts.append((u, v))
            for v in (-tall / 2, tall / 2):
                u = (v - c) * s
                if abs(u) < wide / 2:
                    pts.append((u, v))
            if len(pts) >= 2:
                a, b = pts[0], pts[-1]
                if np.hypot(a[0] - b[0], a[1] - b[1]) > 0.05:
                    m.tube(surface, [(x + a[0], y + 0.012 * s, z + a[1]), (x + b[0], y + 0.012 * s, z + b[1])], 0.015, 4, caps=False)


def frame(m, x, y, z, wide, tall, surface="carved", steps=3):
    """Stepped carved frame around an opening centred at z."""
    for k in range(steps):
        t, out = 0.075, 0.05 + 0.045 * (steps - k)
        w, h = wide / 2 + t * k, tall / 2 + t * k
        for s in SIDES:
            m.box(surface if k % 2 == 0 else "dark", (x + s * (w + t / 2), y - out / 2, z), (t, out, 2 * h + 2 * t), 0.006, segments=1)
            m.box(surface if k % 2 == 0 else "dark", (x, y - out / 2, z + s * (h + t / 2)), (2 * w, out, t), 0.006, segments=1)


def beads(m, x0, x1, y, z, size=0.035, surface="carved"):
    n = max(3, int(abs(x1 - x0) / (size * 2.4)))
    for i in range(n):
        m.ball(surface, (x0 + (x1 - x0) * (i + 0.5) / n, y, z), (size, size, size), 6, 4)


def wing(m, x, z, s, y, surface="carved"):
    """Curved side panel beside a window or door."""
    pts = [(0, -0.55), (0.14, -0.50), (0.30, -0.18), (0.24, 0.12), (0.34, 0.34), (0.30, 0.55), (0, 0.55)]
    flat = [(x + s * u, y, z + v) for u, v in pts]
    back = [(p[0], y + 0.09, p[2]) for p in flat]
    n = len(pts)
    obj = m.mesh(surface, flat + back, [tuple(range(n)), tuple(reversed(range(n, 2 * n)))] +
                 [(i, i + n, (i + 1) % n + n, (i + 1) % n) for i in range(n)], False)  # fmt: skip
    kit.fix_normals(obj)
    m.ball("dark", (x + s * 0.15, y - 0.01, z + 0.1), (0.07, 0.03, 0.09), 8, 6)


def window(surface="carved"):
    """Small latticed window with the long lintel and sill typical of old brick houses."""
    m = Model()
    lattice(m, 0, -0.03, 0.72, 0.84, 1.02, surface=surface)
    frame(m, 0, 0, 0.72, 0.84, 1.02, surface)
    for z, w, d, h in ((1.50, 2.05, 0.20, 0.13), (1.62, 2.25, 0.26, 0.08), (-0.06, 1.95, 0.20, 0.12), (-0.16, 1.6, 0.13, 0.08)):
        m.box(surface, (0, -d / 2, z), (w, d, h), 0.012, segments=1)
    beads(m, -0.95, 0.95, -0.21, 1.50)
    beads(m, -0.9, 0.9, -0.21, -0.06)
    for s in SIDES:
        wing(m, s * 0.63, 0.80, s, -0.08, surface)
    return m


def bay(surface="carved"):
    """Projecting window of five latticed lights that leans out below its own lintel."""
    m = Model()
    wide, tall, lean = 4.0, 1.35, 0.34
    n = 5
    each = wide / n
    for i in range(n):
        x = -wide / 2 + each * (i + 0.5)
        lattice(m, x, -lean - 0.02, 0.85, each - 0.16, tall - 0.22, surface=surface)
        frame(m, x, -lean + 0.05, 0.85, each - 0.26, tall - 0.30, surface, 1)
        m.tube(surface, curve([(x - 0.24, -lean - 0.09, 1.30), (x, -lean - 0.10, 1.46), (x + 0.24, -lean - 0.09, 1.30)], 4), 0.03, 5)
    for i in range(n + 1):
        x = -wide / 2 + each * i
        m.box(surface, (x, -lean / 2 - 0.03, 0.85), (0.11, lean + 0.16, tall + 0.1), 0.012, segments=1)
        m.ball("gilt" if surface == "gilt" else "ochre", (x, -lean - 0.13, 0.85), (0.045, 0.03, 0.09), 8, 6)
        m.tube(surface, [(x, -0.02, -0.55), (x, -lean * 0.7, -0.22), (x, -lean - 0.06, 0.08)], [0.05, 0.08, 0.06], 6)
    for z, w, d, h in ((1.58, wide + 0.55, lean + 0.26, 0.13), (1.70, wide + 0.85, lean + 0.34, 0.08), (1.79, wide + 0.6, lean + 0.22, 0.10),
                       (0.10, wide + 0.45, lean + 0.24, 0.12), (-0.02, wide + 0.2, lean + 0.14, 0.10)):  # fmt: skip
        m.box(surface, (0, -d / 2, z), (w, d, h), 0.014, segments=1)
    beads(m, -wide / 2, wide / 2, -lean - 0.28, 1.58, 0.04, surface)
    beads(m, -wide / 2, wide / 2, -lean - 0.26, 0.10, 0.04, surface)
    m.box("ochre", (0, -lean - 0.38, 1.60), (wide + 0.5, 0.02, 0.26), 0)  # cloth valance under the eave
    for i in range(18):
        m.box("red5", (-wide / 2 + (i + 0.5) * wide / 18, -lean - 0.395, 1.53), (0.10, 0.012, 0.14), 0)
    return m


def door():
    m = Model()
    wide, tall = 1.15, 1.95
    m.box("void", (0, 0.01, tall / 2), (wide, 0.02, tall), 0)
    for s in SIDES:
        m.box("red5", (s * wide / 4, -0.04, tall / 2), (wide / 2 - 0.03, 0.06, tall), 0.01, segments=1)
        for k in range(4):
            m.box("carved", (s * wide / 4, -0.075, tall * (k + 0.5) / 4), (wide / 2 - 0.10, 0.03, 0.05), 0.006, segments=1)
            for q in SIDES:
                m.ball("gilt", (s * wide / 4 + q * 0.14, -0.085, tall * (k + 0.28) / 4), (0.025, 0.02, 0.025), 7, 5)
        m.spin("gilt", [(-0.10, 0.055), (-0.115, 0.04), (-0.08, 0.03)], (s * 0.10, 0, tall * 0.48), "y", 14)
        wing(m, s * 0.86, tall + 0.05, s, -0.10)
        m.box("carved", (s * 1.02, -0.05, 0.55), (0.30, 0.10, 1.1), 0.02, segments=1)
    frame(m, 0, 0, tall / 2, wide, tall, steps=3)
    for z, w, d, h in ((tall + 0.34, 2.45, 0.30, 0.15), (tall + 0.46, 2.65, 0.36, 0.08)):
        m.box("carved", (0, -d / 2, z), (w, d, h), 0.014, segments=1)
    beads(m, -1.15, 1.15, -0.31, tall + 0.34)
    arc = [(np.cos(t) * 0.78, -0.30, tall + 0.50 + np.sin(t) * 0.62) for t in np.linspace(0, np.pi, 15)]
    obj = m.mesh("gilt", [(0, -0.40, tall + 0.60), *arc], [(0, i, i + 1) for i in range(1, 15)], angle=60)
    kit.fix_normals(obj)
    if obj.data.polygons[0].normal.y > 0:
        obj.data.flip_normals()
    m.tube("gilt", arc, 0.055, 6)
    m.ball("gilt", (0, -0.42, tall + 0.78), (0.13, 0.08, 0.17), 10, 8)
    for s in SIDES:
        m.ball("gilt", (s * 0.34, -0.38, tall + 0.64), (0.09, 0.05, 0.12), 8, 6)
    for i in range(3):
        m.box("slab", (0, -0.25 - 0.28 * i, -0.08 - 0.17 * i), (2.2 + 0.24 * i, 0.5 + 0.1 * i, 0.17), 0.015, segments=1)
    return m


def strut():
    """Carved figure strut that leans out from the wall to carry the eave."""
    m = Model()
    a, b = np.array((0, -0.03, 0.0)), np.array((0, -0.86, 1.30))
    at = [a + (b - a) * f for f in (0, 0.10, 0.18, 0.30, 0.46, 0.60, 0.70, 0.80, 0.90, 1)]
    m.tube("carved", at, [0.09, 0.10, 0.05, 0.085, 0.10, 0.075, 0.045, 0.075, 0.05, 0.10], 7)
    d = (b - a) / np.linalg.norm(b - a)
    for s in SIDES:
        p = a + (b - a) * 0.58
        m.tube("carved", [p, p + np.array((s * 0.15, -0.05, 0.02)), p + np.array((s * 0.13, -0.10, 0.22))], [0.035, 0.03, 0.02], 5)
        q = a + (b - a) * 0.30
        m.tube("carved", [q, q + np.array((s * 0.07, 0, 0)) - d * 0.22], [0.05, 0.03], 5)
    m.ball("gilt", a + (b - a) * 0.84, (0.07, 0.06, 0.08), 8, 6)
    return m


def finial():
    m = Model()
    m.spin("gilt", [(0, 0.001), (0, 0.50), (0.14, 0.52), (0.24, 0.30), (0.50, 0.42), (0.74, 0.38), (0.90, 0.16), (1.02, 0.24),
                    (1.14, 0.12), (1.55, 0.06), (1.95, 0.001)], (0, 0, 0), "z", 18)  # fmt: skip
    return m


def white(door_bay=False):
    """One 3.3 m by 4.2 m bay of the white palace: pilasters, louvred window or arched door, mouldings."""
    m = Model()
    for s in SIDES:
        x = s * 1.42
        m.box("plaster", (x, -0.10, 2.0), (0.42, 0.20, 3.7), 0.02, segments=1)
        for k in (-1, 0, 1):
            m.tube("plaster", [(x + k * 0.11, -0.21, 0.5), (x + k * 0.11, -0.21, 3.45)], 0.035, 6)
        for z, w, h in ((0.14, 0.58, 0.28), (0.34, 0.50, 0.12), (3.62, 0.50, 0.10), (3.78, 0.62, 0.20)):
            m.box("plaster", (x, -0.14, z), (w, 0.30, h), 0.02, segments=1)
        for q in SIDES:
            m.spin("plaster", [(-0.33, 0.085), (-0.20, 0.085)], (x + q * 0.20, 0, 3.58), "y", 12)
    wide, tall, low = 1.15, 2.25, 0.62
    if door_bay:
        low, tall = 0.08, 2.35
    arc = [(np.cos(t) * wide / 2, np.sin(t) * wide / 2) for t in np.linspace(0, np.pi, 13)]
    top = low + tall
    m.box("void", (0, 0.0, low + tall / 2), (wide, 0.03, tall), 0)
    fan = m.mesh("glaze", [(0, -0.03, top), *[(x, -0.03, top + z) for x, z in arc]], [(0, i, i + 1) for i in range(1, 13)], False)
    if fan.data.polygons[0].normal.y > 0:
        fan.data.flip_normals()
    for i in range(1, 6):
        t = np.pi * i / 6
        m.tube("plaster", [(0, -0.05, top), (np.cos(t) * wide / 2, -0.05, top + np.sin(t) * wide / 2)], 0.018, 4)
    m.tube("plaster", [(x * 1.14, -0.07, top + z * 1.14) for x, z in arc], 0.075, 7)
    m.box("plaster", (0, -0.12, top + wide / 2 + 0.10), (0.20, 0.22, 0.32), 0.02, segments=1)
    for s in SIDES:
        m.box("plaster", (s * (wide / 2 + 0.08), -0.06, low + tall / 2), (0.15, 0.13, tall), 0.01, segments=1)
        m.box("shutter", (s * wide / 4, -0.05, low + tall / 2), (wide / 2 - 0.02, 0.05, tall - 0.02), 0.006, segments=1)
        for k in range(22):
            m.box("shutter", (s * wide / 4, -0.085, low + 0.1 + (tall - 0.2) * k / 21), (wide / 2 - 0.14, 0.035, 0.05), 0, (0.6, 0, 0))
    m.box("plaster", (0, -0.13, low - 0.07), (wide + 0.55, 0.27, 0.13), 0.02, segments=1)
    if door_bay:
        m.box("slab", (0, -0.3, -0.05), (wide + 0.9, 0.6, 0.14), 0.02, segments=1)
    else:
        for i in range(7):
            m.spin("plaster", [(0.0, 0.05), (0.06, 0.035), (0.16, 0.07), (0.30, 0.03), (0.38, 0.05)], (-0.6 + 0.2 * i, -0.24, 0.08), "z", 8)
        m.box("plaster", (0, -0.24, 0.50), (1.5, 0.16, 0.08), 0.01, segments=1)
        m.box("plaster", (0, -0.20, 0.04), (1.6, 0.34, 0.10), 0.01, segments=1)
    return m


PLANS = {
    "pwin": window, "pbay": bay, "pgold": lambda: bay("gilt"), "pdoor": door, "pstrut": strut, "pfinial": finial,
    "gbay": white, "gdoor": lambda: white(True),
}  # fmt: skip


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, plan in PLANS.items():
        if args.only and name not in args.only:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        obj = plan().join(name)
        unwrap(obj, 0.002)
        save_textures(args.out, name, bake(obj, 512 if name in ("pstrut", "pfinial") else 1024, 16, 0.5))
        write(args.out / f"{name}.kmd", [[arrays(obj)], [arrays(obj, 0.3)], [arrays(obj, 0.08)]])


if __name__ == "__main__":
    main()
