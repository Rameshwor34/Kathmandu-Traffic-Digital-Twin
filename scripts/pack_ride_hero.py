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
from core120_kit_shapes import arrays
from core120_kit_vehicles import fresh, seated

RIDERS = ["Male_Adult_06", "Female_Adult_05"]
POSES = ["ride", "stand", "free", "namaste"]  # seated first; the others are for tricks


def near(path):
    raw, pos = path.read_bytes(), 12
    points, faces = struct.unpack_from("<II", raw, pos)
    pos += 8
    out = []
    for kind, n, wide in (("<f4", points, 3), ("<f4", points, 3), ("<f4", points, 2), ("<i4", faces, 3)):
        out.append(np.frombuffer(raw, kind, n*wide, pos).reshape(n, wide))
        pos += n*wide*4
    return out


def main(source, kit, out):
    parts, heads = {"bike": near(Path(kit)/"bike.kmd")}, {}
    for name in RIDERS:
        for pose in POSES:
            fresh()
            rider, head, *_ = seated(Path(source), name, pose=pose)
            key = name if pose == "ride" else f"{name} {pose}"
            parts[key] = arrays(rider)
            heads[key] = [float(v) for v in head]
    print("heads", heads)
    # The helmet was modelled on the first rider; cut it off the motorcycle so that it can follow either head.
    p, n, uv, tri = parts.pop("bike")
    x, y, z = heads[RIDERS[0]]
    worn = (np.linalg.norm(p - [x, z + .06, y], axis=1) < .26)[tri].all(1)
    bag = ((p[:, 1] > .93) & (p[:, 2] < -1.17))[tri].all(1) & ~worn  # the rider's backpack
    parts["bike"], parts["helmet"], parts["bag"] = (p, n, uv, tri[~worn & ~bag]), (p, n, uv, tri[worn]), (p, n, uv, tri[bag])
    data, head = b"", {}
    for name, (p, n, uv, tri) in parts.items():
        # Unity's z points forward; here forward is -z, so the winding turns round as well.
        row, used = {}, np.unique(tri)
        p, n, uv, tri = p[used], n[used], uv[used], np.searchsorted(used, tri)
        full = np.zeros((len(n), 4), np.int8)
        full[:, :3] = np.round(n*[1, 1, -1]*127)
        same = head.get(name.split()[0]) if " " in name else None  # a pose shares its triangles with the seated rider
        if same and (len(tri)*3, len(uv)*2) != (same["i"][1], same["uv"][1]):
            same = None
        for key, array in (("p", (p*[1, 1, -1]).astype("<f4")), ("n", full), ("uv", uv.astype("<f4")), ("i", tri[:, ::-1].astype("<u4"))):
            if same and key in ("uv", "i"):
                row[key] = same[key]
                continue
            row[key] = [len(data), array.size]
            data += array.tobytes()
        head[name] = row
        print(name, len(p), len(tri))
    text = json.dumps({"parts": head, "heads": heads}).encode()
    text += b" "*(-len(text) % 4)
    path = Path(out)/"hero.bin.gz"
    path.write_bytes(gzip.compress(struct.pack("<4si", b"KTS1", len(text)) + text + data, 9, mtime=0))
    print(path.name, path.stat().st_size)


if __name__ == "__main__":
    main(*sys.argv[1:])
