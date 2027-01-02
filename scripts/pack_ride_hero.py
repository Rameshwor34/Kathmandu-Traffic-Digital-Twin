"""Pack the close-up motorcycle and two seated riders for the browser ride (needs Blender's bpy and the kit scripts).

python scripts/pack_ride_hero.py <Rocketbox folder> <kit folder with bike.kmd> <site/ride>
The motorcycle and its helmet are this project's own model; the riders are Microsoft Rocketbox avatars (MIT).
"""
import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np
import bpy
from core120_kit_people import split, weld
from core120_kit_vehicles import fresh, seated

RIDERS = ["Male_Adult_06", "Female_Adult_05"]
POSES = ["ride", "stand", "free", "namaste", "foot", "left", "right", "tuck"]  # seated first; the page blends the others into it

WHEELS = [("front", .335, .33), ("rear", 1.7, .33)]  # name, distance behind the nose, radius


def near(path):
    raw, pos = path.read_bytes(), 12
    points, faces = struct.unpack_from("<II", raw, pos)
    pos += 8
    out = []
    for kind, n, wide in (("<f4", points, 3), ("<f4", points, 3), ("<f4", points, 2), ("<i4", faces, 3)):
        out.append(np.frombuffer(raw, kind, n*wide, pos).reshape(n, wide))
        pos += n*wide*4
    return out


def corners(obj):
    """Mesh corners of a posed rider: place, normal, texture place and triangles, in the same order for every pose."""
    graph = bpy.context.evaluated_depsgraph_get()
    graph.update()
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), depsgraph=graph)
    vertex, uv, normal, tri, _ = split(bpy.data.objects.new("baked", mesh))
    spot = np.array([v.co[:] for v in mesh.vertices], np.float32)
    return vertex, spot[vertex][:, [0, 2, 1]], normal[:, [0, 2, 1]], uv, tri


def quat(m):
    """A Blender rotation as x, y, z, w in the page's axes (y up, z backwards)."""
    q = m.to_quaternion()
    return [q.x, q.z, -q.y, q.w]


def spot(v):
    return [v[0], v[2], -v[1]]


def main(source, kit, out):
    parts, places = {"bike": near(Path(kit)/"bike.kmd")}, {}
    for name in RIDERS:
        for pose in POSES:
            fresh()
            rider, head, head_turn, back, back_turn = seated(Path(source), name, pose=pose)
            vertex, p, n, uv, tri = corners(rider)
            if pose == "ride":
                first, joined = weld(vertex, n, uv, tri)
                count = len(vertex)
            if len(vertex) != count:
                raise ValueError(f"{name} changes its mesh in the pose {pose}")
            key = name if pose == "ride" else f"{name} {pose}"
            parts[key] = p[first], n[first], uv[first], joined[:, ::-1]
            places[key] = {"head": spot(head), "headTurn": quat(head_turn), "back": spot(back), "backTurn": quat(back_turn)}
    # The helmet was modelled on the first rider; cut it off the motorcycle so that it can follow either head.
    p, n, uv, tri = parts.pop("bike")
    x, y, z = places[RIDERS[0]]["head"]
    worn = (np.linalg.norm(p - [x, y + .06, -z], axis=1) < .26)[tri].all(1)
    bag = ((p[:, 1] > .93) & (p[:, 2] < -1.17))[tri].all(1) & ~worn  # the rider's backpack
    rest = ~worn & ~bag
    parts["helmet"], parts["bag"] = (p, n, uv, tri[worn]), (p, n, uv, tri[bag])
    for name, along, radius in WHEELS:
        wheel = ((np.hypot(p[:, 2] + along, p[:, 1] - radius) < radius + .012) & (abs(p[:, 0]) < .075))[tri].all(1) & rest
        parts[name] = p, n, uv, tri[wheel]
        rest &= ~wheel
    parts["bike"] = p, n, uv, tri[rest]
    data, head, seat = b"", {}, {}
    for name, (p, n, uv, tri) in parts.items():
        # Unity's z points forward; here forward is -z, so the winding turns round as well.
        row, used = {}, np.unique(tri)
        p, n, uv, tri = p[used], n[used], uv[used], np.searchsorted(used, tri)
        same = head.get(name.split()[0]) if " " in name else None  # a pose is stored as its difference from the seated rider
        if same:
            p0, n0 = seat[name.split()[0]]
            row["p"] = [len(data), len(p)*3]
            data += np.round((p - p0)*[1, 1, -1]*8192).clip(-32767, 32767).astype("<i2").tobytes()
            data += bytes(-len(data) % 4)
            row["n"] = [len(data), len(p)*3]
            data += np.round((n - n0)*[1, 1, -1]*63).astype(np.int8).tobytes()
            data += bytes(-len(data) % 4)
            head[name] = row
            continue
        if name in RIDERS:
            seat[name] = p, n
        full = np.zeros((len(n), 4), np.int8)
        full[:, :3] = np.round(n*[1, 1, -1]*127)
        for key, array in (("p", (p*[1, 1, -1]).astype("<f4")), ("n", full), ("uv", uv.astype("<f4")), ("i", tri[:, ::-1].astype("<u4"))):
            row[key] = [len(data), array.size]
            data += array.tobytes()
        head[name] = row
        print(name, len(p), len(tri))
    text = json.dumps({"parts": head, "places": places, "wheels": {n: [a, r] for n, a, r in WHEELS}}).encode()
    text += b" "*(-len(text) % 4)
    path = Path(out)/"hero.bin.gz"
    path.write_bytes(gzip.compress(struct.pack("<4si", b"KTS1", len(text)) + text + data, 9, mtime=0))
    print(path.name, path.stat().st_size)


if __name__ == "__main__":
    main(*sys.argv[1:])
