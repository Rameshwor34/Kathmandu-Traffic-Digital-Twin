"""Bake the street people of the Unity city from Microsoft Rocketbox avatars (MIT).

Illustrative figures, not observed pedestrians. Needs Blender's Python module (bpy) and the
downloaded avatar folder; writes people.bin and one colour and one normal atlas per person.

    python scripts/core120_kit_people.py --source <rocketbox> --out .ktdt_cache/core120/kit
"""

import argparse
import struct
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

PEOPLE = [
    "Male_Adult_02", "Male_Adult_05", "Male_Adult_06", "Male_Adult_07", "Male_Adult_08",
    "Male_Adult_12", "Male_Adult_15", "Female_Adult_03", "Female_Adult_05", "Female_Adult_09",
    "Female_Adult_14", "Female_Adult_15",
]  # fmt: skip
RIDER = "Male_Adult_06"
CLIPS = {
    "m": ["xy/m_walk_neutral", "static/m_idle_neutral_01", "static/m_gestic_talk_neutral_01",
          "static/m_cell_phone_talk_01", "static/m_sit_chair_idle_neutral_01"],
    "f": ["xy/f_walk_neutral_02", "static/f_idle_neutral_03", "static/f_gestic_talk_neutral_01",
          "static/f_idle_neutral_01", "static/f_idle_neutral_01"],
}  # fmt: skip
KEEP = ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [
    f"{s} {b}" for s in "LR" for b in ("Clavicle", "UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot", "Toe0")
]
KEEP = ["Bip01 " + k for k in KEEP]
FACE = Matrix.Rotation(np.pi, 4, "Z")  # avatars look along -Y; the kit looks along +Y


def unity(v):
    return v[0], v[2], v[1]


def unity_turn(q):
    return -q.x, -q.z, -q.y, q.w


def read(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(path))
    return [o for o in bpy.data.objects if o not in before]


def split(obj):
    """One vertex per corner group so that normals and texture seams survive."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    count = len(mesh.loops)
    vertex = np.empty(count, np.int32)
    mesh.loops.foreach_get("vertex_index", vertex)
    uv = np.empty(count * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    normal = np.array([c.vector[:] for c in mesh.corner_normals], np.float32)
    tri = np.empty(len(mesh.loop_triangles) * 3, np.int32)
    mesh.loop_triangles.foreach_get("loops", tri)
    material = np.repeat([t.material_index for t in mesh.loop_triangles], 3)
    slot = np.zeros(count, np.int32)
    slot[tri] = material
    return vertex, uv.reshape(-1, 2), normal, tri.reshape(-1, 3), slot


def weld(vertex, normal, uv, tri):
    key = np.column_stack([vertex, np.round(normal * 60), np.round(uv * 4096)]).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return first, inverse.reshape(-1)[tri]


def picture(folder, tail, size, mode):
    found = sorted(folder.glob("*_" + tail + ".tga"))
    return Image.open(found[0]).convert(mode).resize((size, size), Image.LANCZOS) if found else None


def warm(image):
    """Shift pale skin towards common Kathmandu skin tones; clothing colours stay."""
    a = np.asarray(image.convert("RGB"), np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    ratio = r / np.maximum(g, 0.02)
    skin = np.clip((ratio - 1.12) / 0.12, 0, 1) * np.clip((1.95 - ratio) / 0.25, 0, 1)
    skin *= np.clip((r - 0.3) / 0.15, 0, 1) * np.clip((g - b + 0.01) / 0.05, 0, 1)
    a *= 1 - skin[..., None] * (1 - np.array([0.77, 0.66, 0.56], np.float32))
    return Image.fromarray((a * 255).astype(np.uint8))


def atlas(folder, target):
    sheet = Image.new("RGBA", (1536, 1024), (128, 128, 128, 255))
    sheet.paste(warm(picture(folder, "body_color", 1024, "RGB")), (0, 0))
    sheet.paste(warm(picture(folder, "head_color", 512, "RGB")), (1024, 0))
    hair = picture(folder, "opacity_color", 512, "RGBA")
    if hair:
        sheet.paste(hair, (1024, 512))
    sheet.save(target.with_suffix(".png"))
    bumps = Image.new("RGB", (1536, 1024), (128, 128, 255))
    for name, size, at in (("body_normal", 1024, (0, 0)), ("head_normal", 512, (1024, 0))):
        image = picture(folder, name, size, "RGB")
        if image:
            bumps.paste(image, at)
    bumps.save(target.with_name(target.name + "_n.jpg"), quality=92)


def place_uv(uv, slot, names):
    out = uv % 1.0000001
    for i, name in enumerate(names):
        at = slot == i
        if "opacity" in name:
            out[at] = out[at] * [1 / 3, 0.5] + [2 / 3, 0]
        elif "head" in name:
            out[at] = out[at] * [1 / 3, 0.5] + [2 / 3, 0.5]
        else:
            out[at] = out[at] * [2 / 3, 1]
    return out


def owner(name, parents):
    while name not in KEEP:
        name = parents.get(name) or "Bip01 Pelvis"
    return KEEP.index(name)


def record(rig, moving):
    """World rotations of every joint and the hip path of one clip, looking along +Y.

    The clip skeletons rest in another pose than the avatars, so keys cannot be copied."""
    action = rig.animation_data.action
    start, end = action.frame_range
    world = FACE @ rig.matrix_world.copy()
    step = 1 if moving else 3
    count = min(int(end - start), 240) // step
    frames, track, stride = [], None, 0
    for i in range(count):
        bpy.context.scene.frame_set(int(start + i * step))
        bpy.context.view_layer.update()
        here = rig.matrix_world.translation.copy()
        track = track or here
        stride = max(stride, (here - track).length * count / max(1, i))
        frames.append({b.name: (world @ b.matrix).copy() for b in rig.pose.bones})
    return {"frames": frames, "rate": 30 / step, "stride": stride if moving else 0}


def solid(m):
    return m.to_3x3().normalized()


def retarget(frame, rest, parents, order, hips):
    """Clip rotations on the avatar's own bone lengths."""
    turn, spot = {}, {}
    for k in order:
        turn[k] = solid(frame[k]) @ solid(rest[k]).inverted() if k in frame else turn[parents[k]]
        if parents.get(k) in spot:
            above = parents[k]
            spot[k] = spot[above] + turn[above] @ (rest[k].translation - rest[above].translation)
        else:
            spot[k] = hips
    return turn, spot


def person(source, name, clips, out):
    folder = source / "Assets/Avatars" / ("Children" if "Child" in name else "Adults") / name
    objects = read(folder / "Export" / (name + ".fbx"))
    rig = next(o for o in objects if o.type == "ARMATURE")
    body = next(o for o in objects if o.type == "MESH")
    for b in rig.data.bones:  # the children's skeletons carry another number
        b.name = b.name.replace("Bip02", "Bip01")
    for g in body.vertex_groups:
        g.name = g.name.replace("Bip02", "Bip01")
    atlas(folder / "Textures", out / name)
    materials = [m.name for m in body.data.materials]
    parents = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    world = FACE @ rig.matrix_world
    rest = {b.name: world @ b.matrix_local for b in rig.data.bones}

    order = [b.name for b in rig.data.bones]

    # Relaxed fingers come from the idle clip; every other joint stays at rest.
    idle = clips[1]["frames"][0]
    turn, _ = retarget(idle, rest, parents, order, rest[order[0]].translation)
    curl = {}
    for k in order:
        if "Finger" not in k:
            curl[k] = (Matrix.Identity(3), rest[k].translation)
            continue
        above, start = curl[parents[k]]
        curl[k] = (
            turn["Bip01 %s Hand" % k[6]].inverted() @ turn[k],
            start + above @ (rest[k].translation - rest[parents[k]].translation),
        )
    grip = np.array([[*r] for k in order for r in curl[k][0]], np.float32).reshape(-1, 3, 3)
    grasp = np.array([curl[k][1][:] for k in order], np.float32)
    still = np.array([rest[k].translation[:] for k in order], np.float32)

    data = struct.pack("<I", len(name)) + name.encode()
    levels = []
    for ratio in (0.62, 0.13):
        copy = body.copy()
        copy.data = body.data.copy()
        bpy.context.collection.objects.link(copy)
        thin = copy.modifiers.new("thin", "DECIMATE")
        thin.ratio = ratio
        bpy.context.view_layer.objects.active = copy
        while copy.modifiers[0] != thin:
            copy.modifiers.move(copy.modifiers.find("thin"), 0)
        graph = bpy.context.evaluated_depsgraph_get()
        mesh = bpy.data.meshes.new_from_object(copy.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        baked = bpy.data.objects.new("baked", mesh)
        vertex, uv, normal, tri, slot = split(baked)
        uv = place_uv(uv, slot, materials)
        turn = FACE @ copy.matrix_world
        spot = np.array([(turn @ v.co)[:] for v in mesh.vertices], np.float32)
        normal = normal @ np.array(turn.to_3x3().normalized()).T
        first, tri = weld(vertex, normal, uv, tri)
        groups = [g.name for g in copy.vertex_groups]
        bent = np.zeros_like(spot)
        joints = np.zeros((len(mesh.vertices), 4), np.int32)
        shares = np.zeros((len(mesh.vertices), 4), np.float32)
        for i, v in enumerate(mesh.vertices):
            total = {}
            whole = sum(g.weight for g in v.groups) or 1
            for g in v.groups:
                k = owner(groups[g.group], parents)
                total[k] = total.get(k, 0) + g.weight
                f = order.index(groups[g.group])
                bent[i] += g.weight / whole * (grip[f] @ (spot[i] - still[f]) + grasp[f])
            best = sorted(total.items(), key=lambda t: -t[1])[:4]
            size = sum(w for _, w in best) or 1
            for j, (k, w) in enumerate(best):
                joints[i, j], shares[i, j] = k, w / size
        at = vertex[first]
        levels.append(len(tri))
        data += struct.pack("<II", len(first), len(tri))
        data += bent[at][:, [0, 2, 1]].astype("<f4").tobytes()
        data += normal[first][:, [0, 2, 1]].astype("<f4").tobytes()
        data += uv[first].astype("<f4").tobytes()
        data += joints[at].astype("u1").tobytes() + shares[at].astype("<f4").tobytes()
        data += tri[:, ::-1].astype("<i4").tobytes()
    for k in KEEP:
        data += struct.pack("<3f", *unity(rest[k].translation))
    hip = order[0]
    for c, clip in enumerate(clips):
        rows = []
        first = clip["frames"][0][hip].translation
        size = rest[hip].translation.z / clips[1]["frames"][0][hip].translation.z
        for frame in clip["frames"]:
            at = frame[hip].translation
            turn, spot = retarget(
                frame, rest, parents, order, Vector(((at.x - first.x) * size, (at.y - first.y) * size, at.z * size))
            )
            for k in KEEP:
                rows.append((*unity(spot[k]), *unity_turn(turn[k].to_quaternion())))
        stride = clip["stride"] * size
        data += struct.pack("<Iff", len(clip["frames"]), clip["rate"], stride) + np.array(rows, "<f4").tobytes()
        if c == 0:
            print(name, "triangles", levels, "walk frames", len(clip["frames"]), "stride m", round(stride, 3))
    for o in objects:
        bpy.data.objects.remove(o)
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--people", nargs="+", default=PEOPLE, help="avatars to bake, such as Male_Child_01")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    clips = {}
    for sex, names in CLIPS.items():
        clips[sex] = []
        for n in names:
            kind, clip = n.split("/")
            objects = read(args.source / f"Assets/Animations/all_animations_max_motextr_{kind}/{clip}.max.fbx")
            rig = next(o for o in objects if o.type == "ARMATURE")
            clips[sex].append(record(rig, n.startswith("xy")))
            for o in objects:
                bpy.data.objects.remove(o)
    data = b"KPL1" + struct.pack("<II", len(args.people), len(KEEP))
    for name in args.people:
        data += person(args.source, name, clips[name[0].lower()], args.out)
    (args.out / "people.bin").write_bytes(data)
    print("people.bin", len(data))


if __name__ == "__main__":
    main()
