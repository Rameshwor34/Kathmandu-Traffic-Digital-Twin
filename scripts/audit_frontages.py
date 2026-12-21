"""Check entrance-to-wall matching and estimate headroom before runtime culling."""
import json
import struct

import numpy as np

from bake_regional_buildings import NX, NZ, OUT, elevation


def records(name, magic, fields):
    with (OUT / name).open("rb") as stream:
        version, count = struct.unpack("<4si", stream.read(8))
        if version != magic:
            raise ValueError(name)
        for _ in range(count):
            _, size, *roofs = struct.unpack(f"<{fields}i", stream.read(4 * fields))
            yield np.fromfile(stream, "<f4", 8 * size).reshape(size, 8)
            if roofs:
                stream.seek(32 * roofs[0], 1)


def keys(points):
    # Baked midpoints use the same pair of float32 values as the runtime lookup.
    return np.ascontiguousarray(points).view("<u8").ravel()


def audit():
    dem = np.fromfile(OUT / "surface.bin", "<f4", offset=20).reshape(NZ + 1, NX + 1)
    fronts = np.concatenate([a[a[:, 0] == 3] for a in records("details.bin", b"KTD1", 2)])
    positions = fronts[:, 1:3]
    ids, order = np.unique(keys(positions), return_index=True)
    if len(ids) != len(fronts):
        raise ValueError("Duplicate entrance positions")
    roofs = np.full(len(ids), np.nan)
    for walls in records("buildings.bin", b"KTB1", 3):
        mid = keys((walls[:, :2] + walls[:, 2:4]) * .5)
        indices = np.searchsorted(ids, mid).clip(max=len(ids) - 1)
        matches = ids[indices] == mid
        selected, first = np.unique(order[indices[matches]], return_index=True)
        unseen = np.isnan(roofs[selected])
        roofs[selected[unseen]] = walls[matches, 6][first[unseen]]
    if not np.isfinite(roofs).all():
        raise ValueError("Unmatched entrance positions")

    normal = fronts[:, 3:5]
    normal = normal / np.linalg.norm(normal, axis=1)[:, None]
    width = np.where(fronts[:, 5] > 0, fronts[:, 5], 1.86)
    across = normal[:, ::-1] * [1, -1] * width[:, None]
    high = np.maximum.reduce([
        elevation(positions + normal * z + across * x, dem)
        for x in (-.5, -.25, 0, .25, .5) for z in (0, .52, 1.04)
    ])
    clearance = roofs - high - .29 - .17
    return dict(matched=len(ids), insufficient=int(sum(clearance < 2.42)),
                upper=int(sum(clearance >= 5.12)))


if __name__ == "__main__":
    print(json.dumps(audit()))
