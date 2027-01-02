"""Shape, texture-bake and export helpers shared by the Unity city's model scripts (Blender, bpy).

Blender axes: x right, y forward, z up. Files use Unity axes: x right, y up, z forward."""

import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageFilter

# name: colour (sRGB hex), metal, smoothness, paint share, dirt share
SURFACES = {
    "coat": ("FFFFFF", 0.15, 0.82, 1, 0.5),
    "tyre": ("1B1C1E", 0, 0.22, 0, 0.28),
    "trim": ("2A2C2F", 0, 0.42, 0, 0.6),
    "glass": ("141C22", 0.1, 0.95, 0, 0.15),
    "steel": ("C9CDD0", 0.95, 0.86, 0, 0.25),
    "iron": ("6E7276", 0.75, 0.55, 0, 0.6),
    "cream": ("E9E4D3", 0, 0.62, 0, 0.5),
    "gold": ("E59A26", 0, 0.8, 0, 0.2),
    "red": ("B01812", 0, 0.82, 0, 0.2),
    "lamp": ("E8F0F2", 0.2, 0.93, 0, 0.1),
    "seat": ("2B2420", 0, 0.38, 0, 0.3),
    "plate": ("A8201A", 0, 0.5, 0, 0.3),
    "white": ("F2F0EA", 0, 0.5, 0, 0.3),
    "cloth": ("39424C", 0, 0.12, 0, 0.2),
    "wood": ("6B4A2E", 0, 0.25, 0, 0.5),
    "tank": ("15171A", 0, 0.45, 0, 0.35),
    "blue": ("1F5F9E", 0, 0.4, 0, 0.3),
    "green": ("3F7A32", 0, 0.45, 0, 0.1),
    "leaf": ("2F5A2A", 0, 0.3, 0, 0.1),
    "orange": ("E07A18", 0, 0.5, 0, 0.05),
    "apple": ("A9231E", 0, 0.65, 0, 0.05),
    "banana": ("E2B93A", 0, 0.45, 0, 0.05),
    "marigold": ("E8880F", 0, 0.2, 0, 0.05),
    "sack": ("B8A27A", 0, 0.1, 0, 0.3),
    "clay": ("A3573A", 0, 0.2, 0, 0.4),
    "stone": ("8C857A", 0, 0.2, 0, 0.5),
    "panel": ("0E1A33", 0.2, 0.9, 0, 0.1),
    "tan": ("8A6844", 0, 0.15, 0, 0.2),
}


def linear(code):
    c = np.array([int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c < 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def material(name):
    found = bpy.data.materials.get(name)
    if found:
        return found
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = False
    return m


class Model:
    """Collects parts, each with one surface name."""

    def __init__(self):
        self.parts = []

    def mesh(self, surface, points, faces, smooth=True, angle=38):
        mesh = bpy.data.meshes.new(surface)
        mesh.from_pydata([tuple(p) for p in points], [], [tuple(f) for f in faces])
        mesh.materials.append(material(surface))
        obj = bpy.data.objects.new(surface, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.validate()
        if smooth:
            mesh.shade_smooth()
            mesh.set_sharp_from_angle(angle=np.radians(angle))
        self.parts.append(obj)
        return obj

    def apply(self, obj, kind, **values):
        mod = obj.modifiers.new(kind, kind)
        for k, v in values.items():
            setattr(mod, k, v)
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), depsgraph=graph)
        obj.modifiers.clear()
        obj.data = mesh
        return obj

    def box(self, surface, centre, size, bevel=0.01, turn=None, segments=2):
        x, y, z = (s / 2 for s in size)
        pts = [Vector((a * x, b * y, c * z)) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
        faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        if turn:
            r = Matrix.Rotation(turn[0], 3, "X") @ Matrix.Rotation(turn[1], 3, "Y") @ Matrix.Rotation(turn[2], 3, "Z")
            pts = [r @ p for p in pts]
        obj = self.mesh(surface, [p + Vector(centre) for p in pts], faces, smooth=False)
        if bevel:
            self.apply(obj, "BEVEL", width=min(bevel, min(size) * 0.45), segments=segments)
            obj.data.shade_smooth()
            obj.data.set_sharp_from_angle(angle=np.radians(50))
        return obj

    def tube(self, surface, path, radius, sides=10, closed=False, caps=True):
        path = [Vector(p) for p in path]
        radii = radius if isinstance(radius, (list, tuple)) else [radius] * len(path)
        pts, faces = [], []
        up = None
        n = len(path)
        for i, p in enumerate(path):
            a = path[(i - 1) % n] if closed or i else path[0]
            b = path[(i + 1) % n] if closed or i < n - 1 else path[-1]
            d = (b - a).normalized()
            if up is None:
                up = d.orthogonal().normalized()
            up = (up - d * up.dot(d)).normalized()
            side = d.cross(up)
            for k in range(sides):
                t = 2 * np.pi * k / sides
                pts.append(p + (up * np.cos(t) + side * np.sin(t)) * radii[i])
        for i in range(n if closed else n - 1):
            j = (i + 1) % n
            for k in range(sides):
                q = (k + 1) % sides
                faces.append((i * sides + k, i * sides + q, j * sides + q, j * sides + k))
        if caps and not closed:
            faces += [tuple(reversed(range(sides))), tuple(range((n - 1) * sides, n * sides))]
        return self.mesh(surface, pts, faces)

    def spin(self, surface, profile, centre, axis="x", sides=28, arc=None):
        """Revolve (offset along axis, radius) pairs; arc in degrees leaves it open."""
        pts, faces = [], []
        full = arc is None
        lo, hi = (0, 360) if full else arc
        steps = sides if full else sides + 1
        frame = {
            "x": lambda o, r, t: (o, r * np.sin(t), r * np.cos(t)),
            "y": lambda o, r, t: (r * np.cos(t), o, r * np.sin(t)),
            "z": lambda o, r, t: (r * np.cos(t), r * np.sin(t), o),
        }[axis]
        for k in range(steps):
            t = np.radians(lo + (hi - lo) * k / sides)
            for o, r in profile:
                pts.append(Vector(centre) + Vector(frame(o, r, t)))
        m = len(profile)
        for k in range(sides):
            j = (k + 1) % steps
            for i in range(m - 1):
                faces.append((k * m + i, k * m + i + 1, j * m + i + 1, j * m + i))
        obj = self.mesh(surface, pts, faces)
        fix_normals(obj)
        return obj

    def ball(self, surface, centre, size, sides=20, rings=12):
        profile = [(-np.cos(np.pi * i / rings), max(1e-4, np.sin(np.pi * i / rings))) for i in range(rings + 1)]
        pts, faces = [], []
        for o, r in profile:
            for k in range(sides):
                t = 2 * np.pi * k / sides
                pts.append(
                    Vector(centre) + Vector((r * np.cos(t) * size[0], r * np.sin(t) * size[1], o * size[2]))
                )
        for i in range(rings):
            for k in range(sides):
                q = (k + 1) % sides
                faces.append((i * sides + k, i * sides + q, (i + 1) * sides + q, (i + 1) * sides + k))
        return self.mesh(surface, pts, faces)

    def loft(self, surface, rows, sides=24, power=2.4, caps=True):
        """Rows of (y, centre z, half width, half height[, power])."""
        pts, faces = [], []
        for row in rows:
            y, z, w, h = row[:4]
            e = 2 / (row[4] if len(row) > 4 else power)
            for k in range(sides):
                t = 2 * np.pi * k / sides
                c, s = np.cos(t), np.sin(t)
                pts.append((np.sign(c) * abs(c) ** e * w, y, z + np.sign(s) * abs(s) ** e * h))
        for i in range(len(rows) - 1):
            for k in range(sides):
                q = (k + 1) % sides
                faces.append((i * sides + k, i * sides + q, (i + 1) * sides + q, (i + 1) * sides + k))
        if caps:
            faces += [tuple(range(sides)), tuple(reversed(range((len(rows) - 1) * sides, len(rows) * sides)))]
        obj = self.mesh(surface, pts, faces)
        fix_normals(obj)
        return obj

    def join(self, name):
        bpy.ops.object.select_all(action="DESELECT")
        for o in self.parts:
            o.select_set(True)
        bpy.context.view_layer.objects.active = self.parts[0]
        bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
        obj.name = name
        self.parts = [obj]
        return obj


def fix_normals(obj):
    import bmesh

    b = bmesh.new()
    b.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.to_mesh(obj.data)
    b.free()


def curve(points, steps=8):
    """Catmull-Rom through the points."""
    p = [np.array(q, float) for q in points]
    p = [2 * p[0] - p[1], *p, 2 * p[-1] - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        for k in range(steps):
            t = k / steps
            out.append(
                0.5
                * (
                    2 * p[i]
                    + (p[i + 1] - p[i - 1]) * t
                    + (2 * p[i - 1] - 5 * p[i] + 4 * p[i + 1] - p[i + 2]) * t * t
                    + (3 * p[i] - p[i - 1] - 3 * p[i + 1] + p[i + 2]) * t**3
                )
            )
    return [tuple(q) for q in out] + [tuple(p[-2])]


def unwrap(obj, margin=0.003):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=margin, area_weight=0.4)
    bpy.ops.object.mode_set(mode="OBJECT")


def bake(obj, size, samples=24, reach=1.2):
    """Albedo with dirt, packed surface values and ambient shading as arrays in 0..1."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 2
    scene.render.bake.margin = 6
    low = min((obj.matrix_world @ Vector(c)).z for c in obj.bound_box)
    image = bpy.data.images.new("bake", size, size, float_buffer=True, is_data=True)
    emits = {}
    for m in obj.data.materials:
        code, metal, smooth, paint, dirt = SURFACES[m.name]
        tree = m.node_tree
        tree.nodes.clear()
        out = tree.nodes.new("ShaderNodeOutputMaterial")
        emit = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(emit.outputs[0], out.inputs[0])
        target = tree.nodes.new("ShaderNodeTexImage")
        target.image = image
        tree.nodes.active = target
        where = tree.nodes.new("ShaderNodeNewGeometry")
        noise = tree.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 7
        noise.inputs["Detail"].default_value = 6
        tree.links.new(where.outputs["Position"], noise.inputs["Vector"])
        split = tree.nodes.new("ShaderNodeSeparateXYZ")
        tree.links.new(where.outputs["Position"], split.inputs[0])
        height = tree.nodes.new("ShaderNodeMapRange")
        height.inputs[1].default_value = low
        height.inputs[2].default_value = low + 0.85
        height.inputs[3].default_value = 1
        height.inputs[4].default_value = 0
        tree.links.new(split.outputs[2], height.inputs[0])
        gather = tree.nodes.new("ShaderNodeMath")
        gather.operation = "MULTIPLY_ADD"
        tree.links.new(height.outputs[0], gather.inputs[0])
        tree.links.new(noise.outputs[0], gather.inputs[1])
        gather.inputs[2].default_value = 0.03
        amount = tree.nodes.new("ShaderNodeMath")
        amount.operation = "MULTIPLY"
        amount.use_clamp = True
        tree.links.new(gather.outputs[0], amount.inputs[0])
        amount.inputs[1].default_value = dirt * 1.1
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        tree.links.new(amount.outputs[0], mix.inputs[0])
        mix.inputs[6].default_value = (*linear(code), 1)
        mix.inputs[7].default_value = (*linear("7D6C58"), 1)
        tree.links.new(mix.outputs[2], emit.inputs[0])
        emits[m.name] = (tree, emit, mix, amount, (metal, paint, smooth))

    def shot(kind):
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.bake(type=kind)
        px = np.empty(size * size * 4, np.float32)
        image.pixels.foreach_get(px)
        return px.reshape(size, size, 4)[::-1, :, :3].copy()

    albedo = shot("EMIT")
    for tree, emit, mix, amount, values in emits.values():
        mix.inputs[6].default_value = (*values, 1)
        mix.inputs[7].default_value = (0, 0, 0.12, 1)
    props = shot("EMIT")
    scene.cycles.samples = samples
    world = scene.world or bpy.data.worlds.new("w")
    scene.world = world
    world.light_settings.distance = reach
    shade = shot("AO")
    shade = np.asarray(
        Image.fromarray((shade[..., 0].clip(0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1)),
        np.float32,
    ) / 255
    bpy.data.images.remove(image)
    return albedo, props, shade


def srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a < 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def save_textures(out, name, baked, paints=None):
    albedo, props, shade = baked
    ground = (0.5 + 0.5 * shade)[..., None]
    mask = np.dstack([props[..., 0], shade, np.zeros_like(shade), props[..., 2]])
    Image.fromarray((mask.clip(0, 1) * 255).astype(np.uint8), "RGBA").save(out / f"{name}_m.png")
    for i, code in enumerate(paints or ["FFFFFF"]):
        tone = 1 + props[..., 1:2] * (linear(code) - 1)
        image = Image.fromarray((srgb(albedo * tone * ground) * 255).astype(np.uint8))
        image.save(out / (f"{name}_{i}.jpg" if paints else f"{name}.jpg"), quality=93)


def arrays(obj, ratio=1.0):
    """Welded Unity-space arrays of an evaluated, optionally thinned object."""
    from core120_kit_people import split, weld

    copy = obj.copy()
    copy.data = obj.data.copy()
    bpy.context.collection.objects.link(copy)
    if ratio < 1:
        thin = copy.modifiers.new("thin", "DECIMATE")
        thin.ratio = ratio
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = bpy.data.meshes.new_from_object(copy.evaluated_get(graph), depsgraph=graph)
    baked = bpy.data.objects.new("baked", mesh)
    vertex, uv, normal, tri, _ = split(baked)
    spot = np.array([v.co[:] for v in mesh.vertices], np.float32)
    first, tri = weld(vertex, normal, uv, tri)
    bpy.data.objects.remove(copy)
    return (
        spot[vertex[first]][:, [0, 2, 1]],
        normal[first][:, [0, 2, 1]],
        uv[first],
        tri[:, ::-1],
    )


def write(path: Path, levels):
    """KMD1: for each level of detail a list of submeshes of (points, normals, uv, triangles)."""
    data = b"KMD1" + struct.pack("<I", len(levels))
    for parts in levels:
        data += struct.pack("<I", len(parts))
        for p, n, uv, tri in parts:
            data += struct.pack("<II", len(p), len(tri))
            data += p.astype("<f4").tobytes() + n.astype("<f4").tobytes()
            data += uv.astype("<f4").tobytes() + tri.astype("<i4").tobytes()
    path.write_bytes(data)
    print(path.name, [[len(t) for _, _, _, t in parts] for parts in levels], len(data))
