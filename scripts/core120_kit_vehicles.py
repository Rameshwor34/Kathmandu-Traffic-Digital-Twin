"""Model the motorcycle with its rider, a compact car and an urban bus for the Unity city.

Own generic designs without makers' marks. Front centre at the origin, nose along +y, tyres at z = 0,
the same footprint as the plain models they replace (the SUMO shapes do not change).

    python scripts/core120_kit_vehicles.py --source <rocketbox> --out .ktdt_cache/core120/kit
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core120_kit_people as people
from core120_kit_shapes import (
    Model,
    arrays,
    bake,
    curve,
    fix_normals,
    save_textures,
    unwrap,
    write,
)

PAINTS = ["7E1F1B", "1E4B52", "D9D3C4", "1F3A5C", "B5651D", "8C9499", "1E2022", "5E6F4E",
          "FF2E14", "FFB518", "12C7EB"]  # fmt: skip
SIDES = (-1, 1)


def spoked_wheel(m, y, radius, width, drum):
    r = radius - width / 2
    tyre = [(width / 2 * np.cos(t) * 1.05, r + width / 2 * np.sin(t)) for t in np.linspace(-0.6, np.pi + 0.6, 13)]
    m.spin("tyre", tyre, (0, y, radius), sides=44)
    for k in range(44):  # tread blocks
        t = 2 * np.pi * k / 44
        for s in SIDES:
            at = (s * width * 0.2, y + np.sin(t) * (radius - 0.002), radius + np.cos(t) * (radius - 0.002))
            m.box("tyre", at, (width * 0.3, 0.026, 0.012), 0, (-t, 0, 0.3 * s))
    rim = r - width * 0.28
    w = width * 0.36
    m.spin("steel", [(-w, rim + 0.012), (-w, rim - 0.004), (-w * 0.5, rim - 0.014), (w * 0.5, rim - 0.014),
                     (w, rim - 0.004), (w, rim + 0.012)], (0, y, radius), sides=44)  # fmt: skip
    m.spin("iron", [(-0.055, 0.001), (-0.055, 0.03), (-0.03, 0.045), (0.03, 0.045), (0.055, 0.03), (0.055, 0.001)],
           (0, y, radius), sides=18)  # fmt: skip
    for k in range(36):
        t = 2 * np.pi * k / 36
        lean = 0.22 * (1 if k % 4 < 2 else -1)
        s = 1 if k % 2 else -1
        a = (s * 0.035, y + 0.042 * np.sin(t + lean), radius + 0.042 * np.cos(t + lean))
        b = (0, y + (rim - 0.012) * np.sin(t), radius + (rim - 0.012) * np.cos(t))
        m.tube("steel", [a, b], 0.0022, 4, caps=False)
    if drum:
        m.spin("iron", [(0.05, 0.001), (0.05, 0.085), (0.03, 0.095), (-0.02, 0.095), (-0.02, 0.001)],
               (0, y, radius), sides=24)  # fmt: skip
    else:
        m.spin("steel", [(-0.072, 0.07), (-0.072, 0.14), (-0.066, 0.14), (-0.066, 0.07)], (0, y, radius), sides=32)
        m.box("trim", (-0.07, y - 0.1, radius + 0.1), (0.05, 0.06, 0.09), 0.012)


def motorcycle():
    m = Model()
    front, rear = -0.335, -1.70
    spoked_wheel(m, front, 0.33, 0.095, False)
    spoked_wheel(m, rear, 0.33, 0.115, True)
    head, axle = Vector((0, -0.665, 0.98)), Vector((0, front, 0.33))
    rake = (axle - head).normalized()
    for s in SIDES:
        off = Vector((s * 0.088, 0, 0))
        m.tube("steel", [head + off - rake * 0.03, head + off + rake * 0.42], 0.0185, 12)
        m.tube("iron", [head + off + rake * 0.36, axle + off + rake * 0.02], [0.027, 0.024], 12)
        m.tube("trim", [head + off + rake * 0.10, head + off + rake * 0.30], 0.03, 12)
        m.tube("steel", [Vector((s * 0.115, rear + 0.02, 0.35)), Vector((s * 0.118, rear + 0.19, 0.70))], 0.011, 8)
        spring = [
            Vector((s * 0.1155 + 0.024 * np.cos(t), rear + 0.02 + 0.17 * f + 0.024 * np.sin(t), 0.37 + 0.31 * f))
            for f, t in zip(np.linspace(0, 1, 90), np.linspace(0, 18 * np.pi, 90))
        ]
        m.tube("steel", spring, 0.0042, 5)
        m.tube("trim", [(s * 0.09, rear, 0.33), (s * 0.085, -1.12, 0.36)], 0.019, 8)
        m.tube("trim", curve([(s * 0.05, -0.70, 0.86), (s * 0.10, -1.0, 0.74), (s * 0.115, -1.45, 0.735),
                              (s * 0.10, -1.86, 0.80)], 6), 0.014, 8)  # fmt: skip
        m.tube("trim", curve([(s * 0.03, -0.69, 0.84), (s * 0.06, -0.72, 0.5), (s * 0.085, -0.82, 0.27),
                              (s * 0.09, -1.15, 0.26)], 6), 0.017, 8)  # fmt: skip
        m.ball("coat", (s * 0.128, -1.31, 0.60), (0.022, 0.155, 0.115))
        m.ball("steel", (s * 0.148, -1.31, 0.61), (0.006, 0.06, 0.022))
        # crash guard, pegs, stands
        m.tube("steel", curve([(s * 0.05, -0.74, 0.62), (s * 0.20, -0.70, 0.60), (s * 0.29, -0.70, 0.49),
                               (s * 0.25, -0.73, 0.33), (s * 0.06, -0.80, 0.27)], 7), 0.0125, 8)  # fmt: skip
        m.tube("trim", [(s * 0.13, -1.04, 0.30), (s * 0.30, -1.05, 0.305)], 0.017, 8)
        m.tube("trim", [(s * 0.12, -1.42, 0.38), (s * 0.24, -1.43, 0.385)], 0.015, 8)
        for y, x, z in ((-0.50, 0.17, 0.865), (-1.93, 0.13, 0.685)):
            m.tube("steel", [(s * 0.05, y, z), (s * x, y, z)], 0.007, 6)
            m.ball("gold", (s * (x + 0.02), y, z), (0.03, 0.03, 0.03), 12, 8)
        # bars, grips, levers, mirrors
        m.tube("steel", curve([(0, -0.66, 1.05), (s * 0.10, -0.655, 1.06), (s * 0.19, -0.64, 1.115),
                               (s * 0.29, -0.70, 1.12), (s * 0.39, -0.775, 1.105)], 6), 0.0115, 9)  # fmt: skip
        m.tube("tyre", [(s * 0.285, -0.697, 1.12), (s * 0.405, -0.785, 1.103)], 0.0185, 10)
        m.box("trim", (s * 0.255, -0.68, 1.12), (0.045, 0.05, 0.05), 0.01)
        m.tube("steel", curve([(s * 0.25, -0.655, 1.115), (s * 0.31, -0.635, 1.11), (s * 0.40, -0.715, 1.10)], 5),
               0.0055, 6)  # fmt: skip
        m.tube("steel", curve([(s * 0.235, -0.675, 1.13), (s * 0.27, -0.65, 1.22), (s * 0.33, -0.66, 1.29)], 5),
               0.0055, 6)  # fmt: skip
        m.ball("trim", (s * 0.345, -0.655, 1.315), (0.062, 0.016, 0.05))
        m.ball("lamp", (s * 0.345, -0.666, 1.315), (0.054, 0.008, 0.042))
    m.box("trim", head + Vector((0, 0.0, 0.035)), (0.22, 0.07, 0.03), 0.01)
    m.box("trim", head + rake * 0.16, (0.22, 0.07, 0.035), 0.01)
    # lamp nacelle and dials
    m.spin("coat", [(-0.63, 0.001), (-0.62, 0.05), (-0.58, 0.085), (-0.52, 0.098), (-0.455, 0.1)], (0, 0, 0.93), "y")
    m.spin("steel", [(-0.462, 0.103), (-0.445, 0.106), (-0.436, 0.098), (-0.44, 0.09)], (0, 0, 0.93), "y")
    m.spin("lamp", [(-0.445, 0.093), (-0.43, 0.075), (-0.421, 0.04), (-0.419, 0.001)], (0, 0, 0.93), "y")
    for s in SIDES:
        m.spin("steel", [(0, 0.001), (0, 0.042), (0.03, 0.046), (0.035, 0.04)], (s * 0.052, -0.60, 1.05), "z", 20)
        m.spin("lamp", [(0.033, 0.04), (0.034, 0.001)], (s * 0.052, -0.60, 1.05), "z", 20)
    # teardrop tank, knee pads, cap
    tank = [(-0.70, 0.90, 0.045, 0.05), (-0.73, 0.895, 0.10, 0.085), (-0.80, 0.885, 0.142, 0.113),
            (-0.90, 0.875, 0.157, 0.118), (-1.00, 0.862, 0.148, 0.105), (-1.10, 0.846, 0.118, 0.082),
            (-1.17, 0.83, 0.085, 0.055), (-1.20, 0.82, 0.05, 0.03)]  # fmt: skip
    m.loft("coat", tank, 32, 2.5)
    for s in SIDES:
        m.ball("trim", (s * 0.142, -0.985, 0.865), (0.018, 0.10, 0.058))
        m.ball("gold", (s * 0.158, -0.845, 0.885), (0.004, 0.045, 0.014))
    m.spin("steel", [(0, 0.001), (0.018, 0.03), (0.01, 0.036), (-0.01, 0.038)], (0.0, -0.87, 0.992), "z", 20)
    # two-part saddle with piping and grab rail
    m.loft("seat", [(-1.13, 0.80, 0.06, 0.03), (-1.17, 0.805, 0.11, 0.045), (-1.30, 0.80, 0.142, 0.048),
                    (-1.44, 0.805, 0.142, 0.052), (-1.49, 0.825, 0.13, 0.055), (-1.56, 0.842, 0.13, 0.05),
                    (-1.74, 0.85, 0.122, 0.048), (-1.83, 0.85, 0.09, 0.035), (-1.86, 0.85, 0.03, 0.015)], 24, 3)  # fmt: skip
    m.tube("steel", curve([(-0.135, -1.55, 0.79), (-0.15, -1.78, 0.845), (-0.10, -1.95, 0.875), (0, -1.975, 0.88),
                           (0.10, -1.95, 0.875), (0.15, -1.78, 0.845), (0.135, -1.55, 0.79)], 6), 0.0115, 8)  # fmt: skip
    # mudguards, lamp, plates
    guard = [(0.073, -0.022), (0.066, -0.006), (0.035, 0.008), (0, 0.012), (-0.035, 0.008), (-0.066, -0.006),
             (-0.073, -0.022)]  # fmt: skip
    m.spin("coat", [(o, 0.368 + r) for o, r in guard], (0, front, 0.33), sides=26, arc=(-118, 42))
    m.spin("coat", [(o * 1.25, 0.385 + r) for o, r in guard], (0, rear, 0.33), sides=30, arc=(-76, 30))
    m.ball("red", (0, -2.0, 0.765), (0.055, 0.035, 0.04))
    m.box("trim", (0, -1.985, 0.74), (0.13, 0.03, 0.10), 0.01)
    m.tube("trim", [(0, -1.99, 0.70), (0, -2.02, 0.54)], 0.02, 6)
    m.box("plate", (0, -2.035, 0.60), (0.20, 0.008, 0.15), 0.004, (0.25, 0, 0))
    m.box("plate", (0, -0.40, 0.755), (0.20, 0.008, 0.075), 0.004)
    for i in range(4):
        m.box("white", (-0.06 + 0.04 * i, -2.033 - 0.0, 0.625), (0.022, 0.004, 0.036), 0, (0.25, 0, 0))
        m.box("white", (-0.06 + 0.04 * i, -2.048, 0.57), (0.022, 0.004, 0.04), 0, (0.25, 0, 0))
        m.box("white", (-0.06 + 0.04 * i, -0.3945, 0.755), (0.022, 0.004, 0.042), 0)
    # single-cylinder engine
    m.loft("iron", [(-0.80, 0.37, 0.05, 0.06), (-0.84, 0.36, 0.10, 0.115), (-0.95, 0.355, 0.115, 0.13),
                    (-1.10, 0.36, 0.11, 0.115), (-1.19, 0.37, 0.07, 0.08)], 20, 3)  # fmt: skip
    for s in SIDES:
        m.spin("steel" if s > 0 else "iron", [(s * 0.10, 0.092), (s * 0.135, 0.088), (s * 0.15, 0.06), (s * 0.155, 0.001)],
               (0, -0.91, 0.35), sides=26)  # fmt: skip
        m.spin("iron", [(s * 0.10, 0.07), (s * 0.13, 0.066), (s * 0.142, 0.03), (s * 0.143, 0.001)], (0, -1.08, 0.37),
               sides=22)  # fmt: skip
    for i in range(11):
        z = 0.49 + i * 0.0215
        w = 0.083 - 0.006 * max(0, i - 7)
        m.box("iron", (0, -0.905 + i * 0.002, z), (w * 2, 0.175 - 0.008 * max(0, i - 7), 0.006), 0.003, segments=1)
    m.tube("iron", [(0, -0.905, 0.46), (0, -0.885, 0.73)], 0.064, 16)
    m.box("iron", (0, -0.885, 0.735), (0.11, 0.13, 0.035), 0.012)
    m.tube("trim", [(0.0, -0.97, 0.66), (0.0, -1.10, 0.66)], 0.03, 12)
    m.box("iron", (0, -1.06, 0.66), (0.06, 0.07, 0.10), 0.014)
    m.ball("trim", (0, -1.2, 0.62), (0.08, 0.07, 0.085))
    pipe = curve([(0.03, -0.80, 0.69), (0.075, -0.70, 0.66), (0.115, -0.665, 0.50), (0.13, -0.72, 0.31),
                  (0.145, -0.90, 0.225), (0.15, -1.15, 0.235), (0.155, -1.28, 0.26)], 9)  # fmt: skip
    m.tube("steel", pipe, 0.0205, 14)
    m.tube("steel", [(0.155, -1.24, 0.253), (0.157, -1.32, 0.27), (0.168, -1.90, 0.36), (0.17, -1.99, 0.375),
                     (0.17, -2.0, 0.377)], [0.022, 0.046, 0.05, 0.036, 0.024], 18)  # fmt: skip
    m.tube("trim", [(-0.105, -1.08, 0.40), (-0.108, -1.70, 0.375)], [0.035, 0.05], 10)
    m.tube("trim", [(-0.09, -1.12, 0.25), (-0.16, -1.2, 0.03)], 0.011, 6)
    m.tube("steel", [(0.15, -1.0, 0.33), (0.19, -0.86, 0.29)], 0.008, 6)
    m.tube("trim", [(0.19, -0.86, 0.29), (0.25, -0.86, 0.29)], 0.011, 6)
    for s in SIDES:
        m.tube("trim", curve([(s * 0.25, -0.66, 1.12), (s * 0.12, -0.52, 1.05), (s * 0.05, -0.60, 0.95)], 6), 0.004, 5)
    return m


def helmet(m, head, tilt):
    """Full-face shell around the head joint."""
    start = len(m.parts)
    c = Vector((0, 0.022, 0.095))
    m.ball("coat", c, (0.135, 0.158, 0.148), 36, 22)
    m.loft("coat", [(0.02, 0.015, 0.118, 0.075), (0.09, 0.012, 0.112, 0.062), (0.15, 0.01, 0.085, 0.048),
                    (0.178, 0.01, 0.045, 0.036)], 28, 2.6)  # fmt: skip
    visor = []
    faces = []
    for i in range(9):
        for k in range(19):
            az, el = np.radians(-82 + 164 * k / 18), np.radians(-21 + 47 * i / 8)
            visor.append(c + Vector((0.1385 * np.sin(az) * np.cos(el), 0.166 * np.cos(az) * np.cos(el),
                                     0.152 * np.sin(el) + 0.006)))  # fmt: skip
            if i < 8 and k < 18:
                a = i * 19 + k
                faces.append((a, a + 19, a + 20, a + 1))
    m.mesh("glass", visor, faces)
    for s in SIDES:
        m.spin("trim", [(s * 0.134, 0.026), (s * 0.145, 0.02), (s * 0.147, 0.001)], c + Vector((0, 0.01, 0.0)), sides=18)
    m.box("trim", c + Vector((0, 0.158, -0.085)), (0.06, 0.02, 0.014), 0.004)
    m.spin("trim", [(-0.066, 0.118), (-0.072, 0.112), (-0.055, 0.105)], c + Vector((0, -0.005, 0.0)), "z", 30)
    for o in m.parts[start:]:
        o.data.transform(Matrix.Translation(head) @ tilt.to_4x4())


def backpack(m, at, lean):
    start = len(m.parts)
    m.box("cloth", (0, -0.085, 0.0), (0.29, 0.13, 0.42), 0.05, segments=4)
    m.box("cloth", (0, -0.165, -0.07), (0.23, 0.06, 0.20), 0.025, segments=3)
    m.box("tan", (0, -0.165, 0.11), (0.25, 0.03, 0.05), 0.01)
    m.tube("steel", [(-0.09, -0.197, 0.015), (0.09, -0.197, 0.015)], 0.003, 5)
    for s in SIDES:
        m.tube("tan", curve([(s * 0.10, -0.03, 0.20), (s * 0.13, 0.09, 0.235), (s * 0.14, 0.17, 0.15),
                             (s * 0.15, 0.13, -0.02), (s * 0.13, -0.03, -0.15)], 7), 0.014, 6)  # fmt: skip
    for o in m.parts[start:]:
        o.data.transform(Matrix.Translation(at) @ lean.to_4x4())


def aim(a, b):
    return a.normalized().rotation_difference(b.normalized()).to_matrix()


def bend(root, goal, pole, first, second):
    """Middle joint of a two-bone limb."""
    line = goal - root
    d = min(line.length, (first + second) * 0.999)
    along = line.normalized()
    x = (first**2 - second**2 + d * d) / (2 * d)
    out = (pole - along * pole.dot(along)).normalized()
    return root + along * x + out * np.sqrt(max(1e-6, first**2 - x * x))


def seated(source, name, ratio=1.0, pose="ride"):
    """A Rocketbox adult in riding pose: (arrays, head place, head turn, back place, back turn).

    Other poses are for tricks: "stand" on the pegs, "free" with both arms out and "namaste". "foot" puts the
    left foot on the road, "left" and "right" look and lean into a bend, and "tuck" lies low for speed."""
    folder = source / "Assets/Avatars/Adults" / name
    objects = people.read(folder / "Export" / (name + ".fbx"))
    rig = next(o for o in objects if o.type == "ARMATURE")
    body = next(o for o in objects if o.type == "MESH")
    world = people.FACE @ rig.matrix_world
    rest = {b.name: world @ b.matrix_local for b in rig.data.bones}
    up = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    at = {k: v.translation.copy() for k, v in rest.items()}
    turn, spot = {}, {}
    lean = lambda d: Matrix.Rotation(np.radians(-d), 3, "X")
    bow = {"Pelvis": -6, "Spine": 6, "Spine1": 13, "Spine2": 18, "Neck": 9, "Head": 3}
    if pose == "stand":
        bow = {"Pelvis": 4, "Spine": 8, "Spine1": 12, "Spine2": 14, "Neck": -6, "Head": -10}
    elif pose == "tuck":
        bow = {"Pelvis": 2, "Spine": 13, "Spine1": 21, "Spine2": 24, "Neck": -8, "Head": -22}
    elif pose in ("free", "namaste"):
        bow = {"Pelvis": -6, "Spine": 2, "Spine1": 3, "Spine2": 3, "Neck": 2, "Head": 2}
    fixed = {}
    spot["Bip01 Pelvis"] = Vector((0, -1.15, 1.21) if pose == "stand" else (0, -1.245, 0.935))
    for s, letter in ((1, "R"), (-1, "L")):
        if at["Bip01 R Hand"].x < 0:
            s = -s
        fixed[letter] = s

    def limb(a, b, c, goal, pole, tip):
        m1 = bend(spot[a], goal, pole, (at[b] - at[a]).length, (at[c] - at[b]).length)
        turn[a] = aim(at[b] - at[a], m1 - spot[a])
        spot[b] = m1
        turn[b] = aim(at[c] - at[b], goal - m1)
        spot[c] = spot[b] + turn[b] @ (at[c] - at[b])
        turn[c] = tip

    for b in rig.data.bones:
        k, p = b.name, up[b.name]
        short = k.replace("Bip01 ", "")
        if k not in spot:
            spot[k] = spot[p] + turn[p] @ (at[k] - at[p])
        if k in turn:
            continue
        if short in bow:
            turn[k] = lean(bow[short])
            if pose in ("left", "right"):
                side = 1 if pose == "left" else -1  # towards -x, which is the rider's left
                roll = {"Spine": 4, "Spine1": 9, "Spine2": 13, "Neck": 8, "Head": 2}.get(short, 0)
                look = {"Spine1": 3, "Spine2": 7, "Neck": 18, "Head": 34}.get(short, 0)
                turn[k] = (Matrix.Rotation(np.radians(side * look), 3, "Z") @ Matrix.Rotation(np.radians(-side * roll), 3, "Y")) @ turn[k]
        elif short.endswith("UpperArm"):
            s = fixed[short[0]]
            hand = Vector((s * 0.335, -0.795, 1.155))
            pole = Vector((s * 0.75, -0.35, -0.55))
            knuckle = at[f"Bip01 {short[0]} Finger2"] - at[f"Bip01 {short[0]} Hand"]
            tip = aim(knuckle, Vector((s * 0.05, 0.9, -0.28)))
            if pose == "free":
                hand, pole = Vector((s * 0.78, -1.12, 1.44)), Vector((s * 0.5, -1.6, 0.9))
                tip = aim(knuckle, Vector((s, 0.1, 0.12)))
            elif pose == "namaste":
                hand, pole = Vector((s * 0.035, -0.86, 1.3)), Vector((s * 1.2, -1.0, 0.5))
                tip = aim(knuckle, Vector((-s * 0.06, 0.25, 1)))
            limb(k, k.replace("UpperArm", "Forearm"), k.replace("UpperArm", "Hand"), hand, pole, tip)
        elif short.endswith("Thigh"):
            s = fixed[short[0]]
            foot = Vector((s * 0.215, -1.09, 0.40))
            if pose == "foot" and s < 0:
                foot = Vector((s * 0.47, -0.98, 0.1))
            limb(k, k.replace("Thigh", "Calf"), k.replace("Thigh", "Foot"), foot, Vector((s * 0.34, 1, 0.55)),
                 Matrix.Rotation(np.radians(-4), 3, "X"))  # fmt: skip
        elif "Finger" in short:
            s = fixed[short[0]]
            joint = 1 if len(short) == 9 else 2
            curl = 0 if "Finger0" in short or pose in ("free", "namaste") else (38 if joint == 1 else 58)
            turn[k] = Matrix.Rotation(np.radians(-curl), 3, Vector((1, 0, 0))) @ turn[p]
        else:
            turn[k] = turn[p]
    names = [b.name for b in rig.data.bones]
    spin = np.array([[*r] for k in names for r in turn[k]], np.float32).reshape(-1, 3, 3)
    home = np.array([at[k][:] for k in names], np.float32)
    now = np.array([spot[k][:] for k in names], np.float32)
    mesh = body.data
    groups = [names.index(g.name) if g.name in names else 0 for g in body.vertex_groups]
    full = people.FACE @ body.matrix_world
    points = np.array([(full @ v.co)[:] for v in mesh.vertices], np.float32)
    moved = np.zeros_like(points)
    hidden = np.zeros(len(points), bool)
    skull = names.index("Bip01 Head")
    above = set()
    for i, k in enumerate(names):
        q = k
        while q:
            if q == "Bip01 Head":
                above.add(i)
            q = up[q]
    for i, v in enumerate(mesh.vertices):
        whole = sum(g.weight for g in v.groups) or 1
        for g in v.groups:
            f = groups[g.group]
            moved[i] += g.weight / whole * (spin[f] @ (points[i] - home[f]) + now[f])
        share = sum(g.weight for g in v.groups if groups[g.group] in above) / whole
        hidden[i] = share > 0.6 and points[i][2] > home[skull][2] - 0.02
    import bmesh

    copy = body.copy()
    copy.data = mesh.copy()
    copy.modifiers.clear()
    copy.parent = None
    copy.matrix_world = Matrix()
    copy.vertex_groups.clear()
    bpy.context.collection.objects.link(copy)
    copy.data.vertices.foreach_set("co", moved.reshape(-1))
    for a in list(copy.data.attributes):
        if a.name == "custom_normal":
            copy.data.attributes.remove(a)
    b = bmesh.new()
    b.from_mesh(copy.data)
    b.verts.ensure_lookup_table()
    bmesh.ops.delete(b, geom=[v for v in b.verts if hidden[v.index]], context="VERTS")
    b.to_mesh(copy.data)
    b.free()
    copy.data.shade_smooth()
    materials = [x.name for x in mesh.materials]
    _, uv, _, _, slot = people.split(copy)
    copy.data.uv_layers.active.data.foreach_set("uv", people.place_uv(uv, slot, materials).astype(np.float32).ravel())
    for o in objects:
        bpy.data.objects.remove(o)
    return (copy, spot["Bip01 Head"], turn["Bip01 Head"], spot["Bip01 Spine2"], turn["Bip01 Spine2"])


def smooth(table, y):
    """Monotone interpolation through (y, value) pairs, front to back."""
    from scipy.interpolate import PchipInterpolator

    t = np.array(table, float)[::-1]
    return float(PchipInterpolator(t[:, 0], t[:, 1])(y))


def car_wheel(m, x, y, radius, width, bus=False):
    s = np.sign(x)
    w = width / 2
    r = radius
    m.spin("tyre", [(-w, r * 0.62), (-w, r * 0.93), (-w * 0.8, r), (w * 0.8, r), (w, r * 0.93), (w, r * 0.62)],
           (x, y, r), sides=36)  # fmt: skip
    for k in (-0.4, 0, 0.4):
        m.spin("trim", [(w * k - 0.006, r + 0.001), (w * k + 0.006, r + 0.001)], (x, y, r), sides=36)
    face = s * w
    m.spin("steel" if not bus else "white", [(face * 0.98, r * 0.66), (face * 0.9, r * 0.60), (face * 0.55, r * 0.57)],
           (x, y, r), sides=36)  # fmt: skip
    m.spin("trim", [(face * 0.4, r * 0.62), (face * 0.4, 0.001)], (x, y, r), sides=24)
    if bus:
        m.spin("white", [(face * 0.45, r * 0.56), (face * 0.3, r * 0.4), (face * 0.75, r * 0.3), (face * 0.85, 0.001)],
               (x, y, r), sides=24)  # fmt: skip
        for k in range(8):
            t = np.pi * k / 4
            m.ball("iron", (x + face * 0.72, y + r * 0.33 * np.sin(t), r + r * 0.33 * np.cos(t)), (0.018,) * 3, 8, 6)
        return
    for k in range(7):
        t = 2 * np.pi * k / 7
        d = Vector((0, np.sin(t), np.cos(t)))
        q = Vector((0, np.cos(t), -np.sin(t)))
        c = Vector((x + face * 0.72, y, r))
        pts = [c + d * r * 0.1 - q * r * 0.1, c + d * r * 0.1 + q * r * 0.1, c + d * r * 0.6 + q * r * 0.055,
               c + d * r * 0.6 - q * r * 0.055]  # fmt: skip
        back = [p - Vector((face * 0.28, 0, 0)) for p in pts]
        obj = m.mesh("steel", pts + back, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3),
                                           (3, 7, 4, 0)], angle=30)  # fmt: skip
        fix_normals(obj)
    m.spin("steel", [(face * 0.6, r * 0.14), (face * 0.8, r * 0.13), (face * 0.84, 0.001)], (x, y, r), sides=18)


def cut(m, obj, x, y, z, r, length):
    tool = Model()
    hole = tool.spin("trim", [(-length, 0.001), (-length, r), (length, r), (length, 0.001)], (x, y, z), sides=40)
    m.apply(obj, "BOOLEAN", object=hole, operation="DIFFERENCE", solver="EXACT")
    bpy.data.objects.remove(hole)


def car():
    m = Model()
    length = 4.06
    half = [(0, 0.60), (-0.05, 0.70), (-0.18, 0.79), (-0.6, 0.842), (-1.4, 0.862), (-2.6, 0.866), (-3.5, 0.845),
            (-3.88, 0.79), (-4.02, 0.72), (-4.06, 0.62)]  # fmt: skip
    top = [(0, 0.56), (-0.04, 0.68), (-0.16, 0.765), (-0.5, 0.85), (-1.05, 0.925), (-2.4, 0.935), (-3.5, 0.955),
           (-3.92, 0.93), (-4.02, 0.86), (-4.06, 0.70)]  # fmt: skip
    floor = [(0, 0.27), (-0.1, 0.215), (-0.5, 0.20), (-3.6, 0.20), (-3.95, 0.26), (-4.06, 0.33)]
    ys = np.unique(np.r_[0, -0.02, -0.05, -0.1, -0.16, -0.25, np.linspace(-0.35, -3.7, 34), -3.8, -3.9, -3.97, -4.02,
                         -4.05, -4.06])[::-1]  # fmt: skip
    rows = []
    for y in ys:
        w, t, f = smooth(half, y), smooth(top, y), smooth(floor, y)
        side = [(0, f), (w * 0.82, f), (w * 0.95, f + 0.035), (w * 0.985, f + 0.12), (w * 0.995, f + (t - f) * 0.45),
                (w, f + (t - f) * 0.60), (w * 0.99, f + (t - f) * 0.66), (w * 0.982, f + (t - f) * 0.82),
                (w * 0.962, t - 0.035), (w * 0.93, t - 0.008), (w * 0.86, t + 0.006), (w * 0.5, t + 0.022), (0, t + 0.028)]
        rows.append([(x, y, z) for x, z in side] + [(-x, y, z) for x, z in side[-2:0:-1]])
    n = len(rows[0])
    faces = [
        (i * n + k, i * n + (k + 1) % n, (i + 1) * n + (k + 1) % n, (i + 1) * n + k)
        for i in range(len(rows) - 1)
        for k in range(n)
    ] + [tuple(range(n)), tuple(range((len(rows) - 1) * n, len(rows) * n))]
    body = m.mesh("coat", [p for r in rows for p in r], faces, angle=32)
    fix_normals(body)
    wheels = (-0.80, -3.33)
    for y in wheels:
        for s in SIDES:
            cut(m, body, s * 0.82, y, 0.315, 0.352, 0.22)
    body.data.shade_smooth()
    body.data.set_sharp_from_angle(angle=np.radians(34))
    for y in wheels:
        for s in SIDES:
            car_wheel(m, s * 0.755, y, 0.308, 0.19)
            m.spin("trim", [(s * 0.61, 0.35), (s * 0.858, 0.35), (s * 0.872, 0.353), (s * 0.872, 0.368), (s * 0.85, 0.372)],
                   (0, y, 0.315), sides=24, arc=(-98, 98))  # fmt: skip
    # cabin: glass shell, painted roof and pillars
    roof = [(-1.02, 0.93), (-1.35, 1.14), (-1.72, 1.36), (-2.05, 1.462), (-2.5, 1.49), (-3.1, 1.478), (-3.55, 1.43),
            (-3.72, 1.36), (-3.86, 1.16), (-3.95, 0.95)]  # fmt: skip
    wide = [(-1.02, 0.74), (-1.35, 0.755), (-1.72, 0.765), (-2.5, 0.775), (-3.4, 0.755), (-3.95, 0.70)]
    cab = np.linspace(-1.02, -3.95, 50)
    pts, glass, paint = [], [], []
    n = 21
    for y in cab:
        t, w = smooth(roof, y), smooth(wide, y)
        rise = (t - 0.93) / 0.56
        for k in range(n):
            a = -1 + 2 * k / (n - 1)
            f = abs(a)
            if f > 0.55:
                u = (1 - f) / 0.45
                x = w - 0.155 * rise * u**1.15
                z = 0.93 + (t - 0.04 * rise - 0.93) * u
            else:
                x = (w - 0.155 * rise) * (f / 0.55) * (1 - 0.06 * (1 - f / 0.55))
                z = t - 0.04 * rise * (f / 0.55) ** 3
            pts.append((np.sign(a) * x, y, z))
    for i in range(len(cab) - 1):
        y = (cab[i] + cab[i + 1]) / 2
        for k in range(n - 1):
            a = abs(-1 + (2 * k + 1) / (n - 1))
            u = (1 - a) / 0.45 if a > 0.55 else 1.1
            front = -1.02 - 0.62 * min(1, u)
            back = -3.93 + 0.36 * min(1, u)
            side = a > 0.55
            slant = y + 0.10 * u
            clear = (
                side and 0.05 < u < 0.86 and y < front - 0.16 and y > back + 0.34
                and abs(slant + 2.47) > 0.045 and abs(y + 3.32 - 0.1 * u) > 0.03
            )  # fmt: skip
            screen = not side and (-1.72 < y < -1.05 or (-3.90 < y < -3.68)) and a < 0.5
            f = (i * n + k, (i + 1) * n + k, (i + 1) * n + k + 1, i * n + k + 1)
            (glass if clear or screen else paint).append(f)
    obj = m.mesh("coat", pts, paint)
    obj2 = m.mesh("glass", pts, glass)
    for o in (obj, obj2):
        import bmesh

        b = bmesh.new()
        b.from_mesh(o.data)
        bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context="VERTS")
        b.to_mesh(o.data)
        b.free()
        o.data.shade_smooth()
        centre = Vector((0, -2.5, 0.9))
        poly = o.data.polygons[len(o.data.polygons) // 2]
        if poly.normal.dot(poly.center - centre) < 0:
            o.data.flip_normals()
    # lamps, grille, bumpers, plates, mirrors, handles, lines
    for s in SIDES:
        m.ball("lamp", (s * 0.59, -0.10, 0.635), (0.15, 0.085, 0.07))
        m.ball("trim", (s * 0.59, -0.115, 0.635), (0.168, 0.085, 0.083))
        m.ball("gold", (s * 0.70, -0.15, 0.63), (0.055, 0.07, 0.05))
        m.ball("lamp", (s * 0.58, -0.055, 0.37), (0.06, 0.03, 0.045))
        m.ball("red", (s * 0.70, -3.975, 0.79), (0.085, 0.075, 0.125))
        m.ball("lamp", (s * 0.66, -4.02, 0.685), (0.05, 0.035, 0.03))
        m.tube("trim", [(s * 0.80, -1.55, 0.95), (s * 0.90, -1.55, 0.975)], 0.02, 8)
        m.ball("coat", (s * 0.935, -1.545, 1.0), (0.082, 0.06, 0.062))
        m.ball("lamp", (s * 0.935, -1.582, 1.0), (0.066, 0.03, 0.048))
        for y in (-2.25, -3.12):
            m.box("coat", (s * 0.868, y, 0.79), (0.03, 0.17, 0.028), 0.01)
            m.box("trim", (s * 0.858, y, 0.79), (0.02, 0.20, 0.05), 0.008)
        for y in (-1.38, -2.46, -3.27):
            m.box("trim", (s * 0.8645, y, 0.59), (0.004, 0.007, 0.56), 0, segments=1)
        m.box("trim", (s * 0.868, -2.05, 0.43), (0.018, 2.0, 0.05), 0.008)
        m.box("trim", (s * 0.862, -2.05, 0.235), (0.03, 2.1, 0.09), 0.012)
        m.box("trim", (s * 0.35, -1.03, 0.945), (0.62, 0.02, 0.012), 0.004, (0.2, 0, s * 0.12))
    m.box("trim", (0, -0.012, 0.585), (0.72, 0.05, 0.075), 0.02)
    m.box("steel", (0, 0.008, 0.585), (0.62, 0.02, 0.018), 0.006)
    m.box("trim", (0, -0.02, 0.36), (0.98, 0.07, 0.12), 0.03)
    for i in range(3):
        m.box("iron", (0, 0.016, 0.335 + 0.025 * i), (0.9, 0.006, 0.006), 0)
    m.box("plate", (0, 0.022, 0.455), (0.40, 0.01, 0.10), 0.004)
    m.box("plate", (0, -4.062, 0.69), (0.34, 0.01, 0.14), 0.004)
    for i in range(6):
        m.box("white", (-0.14 + 0.055 * i, 0.028, 0.455), (0.03, 0.004, 0.056), 0)
        m.box("white", (-0.115 + 0.045 * i, -4.068, 0.69), (0.026, 0.004, 0.06), 0)
    m.box("trim", (0, -4.0, 0.36), (1.36, 0.14, 0.13), 0.04)
    m.box("coat", (0, -3.79, 1.415), (1.1, 0.16, 0.022), 0.01, (0.1, 0, 0))
    m.box("red", (0, -3.872, 1.40), (0.22, 0.012, 0.016), 0.003)
    m.tube("trim", [(0, -3.2, 1.48), (0, -3.42, 1.63)], 0.004, 5)
    m.box("trim", (0, -length + 0.02, 0.86), (0.44, 0.012, 0.022), 0.005)
    return m


def taxi_sign(m):
    m.box("white", (0, -2.35, 1.545), (0.42, 0.14, 0.11), 0.03)
    m.box("trim", (0, -2.35, 1.49), (0.46, 0.16, 0.02), 0.006)
    for i in range(4):
        m.box("trim", (-0.105 + 0.07 * i, -2.279, 1.545), (0.035, 0.004, 0.05), 0)


def bus():
    m = Model()
    length, w = 9.98, 1.215
    nose = [(0.0, 0.86), (-0.05, 0.955), (-0.16, 0.99), (-0.35, 1.0), (-9.7, 1.0), (-9.9, 0.985), (-length, 0.94)]
    ys = np.unique(np.r_[0, -0.02, -0.05, -0.1, -0.16, -0.25, np.linspace(-0.35, -9.7, 92), -9.8, -9.9, -9.95, -length])
    ys = ys[::-1]
    profile = [(0.0, 0.36), (0.93, 0.36), (0.985, 0.40), (1.0, 0.55), (1.0, 1.02), (1.0, 1.10), (1.0, 1.36),
               (0.995, 1.46), (0.978, 2.05), (0.96, 2.42), (0.95, 2.52), (0.94, 2.74), (0.90, 2.90), (0.80, 2.985),
               (0.5, 3.03), (0, 3.045)]  # fmt: skip
    ring = profile + [(-x, z) for x, z in profile[-2:0:-1]]
    n = len(ring)
    pts = []
    for y in ys:
        k = smooth(nose, y)
        for x, z in ring:
            rake = 0.16 * max(0, (z - 1.3) / 1.7) ** 1.5 if y > -0.4 else 0
            pts.append((x * w * k, y - rake, z if z > 0.37 else 0.36))
    sets = {"coat": [], "glass": [], "cream": [], "gold": []}
    span = len(profile)
    for i in range(len(ys) - 1):
        y = (ys[i] + ys[i + 1]) / 2
        for k in range(n):
            a = k if k < span - 1 else n - 1 - k
            f = (i * n + k, (i + 1) * n + k, (i + 1) * n + (k + 1) % n, i * n + (k + 1) % n)
            bay = (-y - 0.55) % 1.16
            door = k < span - 1 and False
            if a in (7, 8) and -9.5 < y < -0.5 and 0.07 < bay < 1.09 and not door:
                sets["glass"].append(f)
            elif a == 5:
                sets["gold"].append(f)
            elif a >= 6:
                sets["cream"].append(f)
            else:
                sets["coat"].append(f)
    sets["cream"] += [tuple(range((len(ys) - 1) * n, len(ys) * n))]
    sets["coat"] += [tuple(range(n))]
    for name, faces in sets.items():
        o = m.mesh(name, pts, faces, angle=35)
        import bmesh

        b = bmesh.new()
        b.from_mesh(o.data)
        bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context="VERTS")
        b.to_mesh(o.data)
        b.free()
        poly = o.data.polygons[len(o.data.polygons) // 3]
        if poly.normal.dot(poly.center - Vector((0, poly.center.y, 1.5))) < 0:
            o.data.flip_normals()
        if name == "coat":
            for y in (-2.1, -7.95):
                for s in SIDES:
                    cut(m, o, s * 1.15, y, 0.46, 0.54, 0.3)
    for y in (-2.1, -7.95):
        for s in SIDES:
            car_wheel(m, s * 1.06, y, 0.455, 0.28, True)
            m.spin("trim", [(s * 0.86, 0.535), (s * 1.222, 0.535), (s * 1.235, 0.54), (s * 1.235, 0.57)], (0, y, 0.46),
                   sides=24, arc=(-100, 100))  # fmt: skip
    # windscreen halves, destination box, lamps, bumper, mirrors, doors, rails
    for s in SIDES:
        x0, x1 = sorted((s * 0.025, s * 1.0))
        rows = [(x, 0.016 - 0.16 * max(0, (z - 1.3) / 1.7) ** 1.5 - 0.06 * (abs(x) / 1.0) ** 4, z)
                for z in np.linspace(1.44, 2.42, 7) for x in np.linspace(x0, x1, 9)]  # fmt: skip
        faces = [(i * 9 + k, i * 9 + k + 1, (i + 1) * 9 + k + 1, (i + 1) * 9 + k) for i in range(6) for k in range(8)]
        o = m.mesh("glass", rows, faces)
        if o.data.polygons[0].normal.y < 0:
            o.data.flip_normals()
        m.tube("trim", [(s * 0.2, 0.03, 1.43), (s * 0.55, 0.005, 1.95)], 0.009, 5)
        for x, name, r in ((0.86, "lamp", 0.095), (0.62, "lamp", 0.08)):
            m.spin("steel", [(-0.03, r + 0.014), (0.028, r + 0.012), (0.03, r)], (s * x, -0.0, 0.86), "y", 22)
            m.spin(name, [(0.024, r), (0.034, r * 0.5), (0.036, 0.001)], (s * x, 0, 0.86), "y", 22)
        m.ball("gold", (s * 1.03, -0.045, 0.86), (0.055, 0.05, 0.06))
        m.box("red", (s * 1.0, -length - 0.005, 0.95), (0.16, 0.04, 0.34), 0.02)
        m.box("gold", (s * 1.0, -length - 0.005, 1.22), (0.16, 0.04, 0.14), 0.02)
        m.tube("trim", curve([(s * 1.13, -0.16, 2.72), (s * 1.34, 0.05, 2.75), (s * 1.42, 0.10, 2.55)], 6), 0.016, 7)
        m.box("trim", (s * 1.42, 0.09, 2.30), (0.20, 0.07, 0.42), 0.03)
        m.box("lamp", (s * 1.42, 0.052, 2.30), (0.165, 0.01, 0.37), 0.01)
        for i in range(8):
            m.ball("gold", (s * 1.222, -0.9 - 1.17 * i, 0.72), (0.012, 0.05, 0.025), 10, 6)
        m.box("iron", (s * 1.172, -5.0, 2.03), (0.02, 8.8, 0.025), 0.005)
        for k in range(7):
            m.box("trim", (s * 1.216, -9.1, 0.58 + 0.05 * k), (0.012, 0.8, 0.02), 0.004)
        for y in np.arange(-0.6, -9.4, -1.16):
            m.box("trim", (s * 1.217, y, 0.79), (0.005, 0.008, 0.62), 0)
    m.box("trim", (0, 0.022, 1.95), (0.05, 0.03, 1.05), 0.008, (0.09, 0, 0))
    m.box("trim", (0, 0.0, 2.68), (1.7, 0.10, 0.27), 0.03)
    m.box("gold", (0, 0.045, 2.68), (1.45, 0.02, 0.16), 0.006)
    m.box("trim", (0, 0.03, 0.52), (2.28, 0.14, 0.22), 0.05)
    m.box("trim", (0, -length, 0.52), (2.28, 0.14, 0.22), 0.05)
    m.box("plate", (0, 0.106, 0.52), (0.5, 0.01, 0.13), 0.004)
    m.box("plate", (0, -length - 0.075, 0.72), (0.5, 0.01, 0.2), 0.004)
    for i in range(6):
        m.box("white", (-0.17 + 0.068 * i, 0.113, 0.52), (0.038, 0.004, 0.07), 0)
        m.box("white", (-0.17 + 0.068 * i, -length - 0.082, 0.72), (0.038, 0.004, 0.09), 0)
    for i in range(5):
        m.box("trim", (0, 0.012, 0.98 + 0.055 * i), (0.9, 0.03, 0.026), 0.008)
    m.box("glass", (0, -length - 0.0, 2.05), (1.9, 0.03, 0.78), 0.04)
    m.box("trim", (0, -length - 0.01, 1.02), (1.3, 0.03, 0.34), 0.02)
    for y in (-1.02, -6.85):  # left-hand folding doors, as Nepal drives on the left
        m.box("trim", (-1.205, y, 1.46), (0.05, 1.04, 2.12), 0.02)
        for k in SIDES:
            m.box("glass", (-1.228, y + k * 0.245, 1.72), (0.02, 0.40, 1.40), 0.03)
            m.box("gold", (-1.228, y + k * 0.245, 0.72), (0.02, 0.40, 0.42), 0.03)
            m.tube("steel", [(-1.255, y + k * 0.05, 1.0), (-1.255, y + k * 0.05, 1.8)], 0.011, 7)
        m.box("iron", (-1.2, y, 0.38), (0.16, 1.0, 0.03), 0.008)
    m.box("white", (0, -3.2, 3.10), (1.3, 1.5, 0.16), 0.06)
    m.box("white", (0, -7.1, 3.08), (0.9, 0.9, 0.12), 0.05)
    for s in SIDES:
        m.tube("steel", [(s * 0.85, -4.6, 3.12), (s * 0.85, -6.4, 3.12)], 0.014, 7)
    return m


def finish(m, name, size, out, paints, far):
    obj = m.join(name)
    unwrap(obj)
    baked = bake(obj, size)
    save_textures(out, name, baked, paints)
    return [arrays(obj), arrays(obj, far)]


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", default="bike,car,taxi,bus")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    wanted = args.only.split(",")
    if "bike" in wanted:
        fresh()
        rider, head, tilt, back, lean = seated(args.source, people.RIDER)
        near, far = arrays(rider), arrays(rider, 0.13)
        bpy.data.objects.remove(rider)
        m = motorcycle()
        helmet(m, head, tilt)
        backpack(m, back + lean @ Vector((0, -0.13, -0.02)), lean)
        n, f = finish(m, "bike", 2048, args.out, PAINTS, 0.09)
        write(args.out / "bike.kmd", [[n, near], [f, far]])
    for name, build, size, far in (("car", car, 1024, 0.16), ("bus", bus, 1024, 0.2)):
        if name in wanted:
            fresh()
            write(args.out / f"{name}.kmd", [[p] for p in finish(build(), name, size, args.out, PAINTS, far)])
    if "taxi" in wanted:
        fresh()
        m = car()
        taxi_sign(m)
        write(args.out / "taxi.kmd", [[p] for p in finish(m, "taxi", 1024, args.out, ["EDEBE4"], 0.16)])


if __name__ == "__main__":
    main()
