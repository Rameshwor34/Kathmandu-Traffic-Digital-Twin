"""Classify wall projections against the full Core120 roof union (Shapely 2)."""
import hashlib
import json
from pathlib import Path
import struct

import numpy as np
import shapely as sh


def decode(blob):
    walls, roofs = [], []
    pos = 0
    while pos < len(blob):
        nw, nr = struct.unpack_from("<ii", blob, pos)
        pos += 8
        if min(nw, nr) < 0 or nw + nr > 250000:
            raise ValueError("bad tile chunk")
        data = np.frombuffer(blob, "<f4", (nw + nr)*8, pos).reshape(-1, 8)
        walls.append(data[:nw, :4])
        roofs.append(data[nw:, :6])
        pos += (nw + nr)*32
    return np.vstack(walls), np.vstack(roofs)


def classify(walls, tree):
    a = walls[:, :2].astype(float)
    d = walls[:, 2:] - a
    length = np.linalg.norm(d, axis=1)
    n = d[:, ::-1] * [1, -1] / np.maximum(length[:, None], 1e-6)
    mid = a[:, None] + d[:, None] * np.array([.15, .5, .85])[None, :, None]
    probes = mid[:, :, None] + n[:, None, None] * np.array([.18, -.18, .68, -.68])[None, None, :, None]
    occupied = np.zeros(probes.size//2, bool)
    occupied[tree.query(sh.points(probes.reshape(-1, 2)), predicate="intersects")[0]] = True
    p, m, far_p, far_m = occupied.reshape(-1, 3, 4).transpose(2, 0, 1)
    flags = np.zeros(len(a), np.uint8)
    flags[(~p & ~far_p & m).all(1)] = 1
    flags[(~m & ~far_m & p).all(1)] = 2
    flags[(p & m).all(1)] = 3
    flags[length < .01] = 0
    return flags


def bake(root):
    manifest = (root/"tiles.json").read_bytes()
    walls, roofs = {}, []
    for key, digest in json.loads(manifest)["tiles"].items():
        blob = (root/"tiles"/(key+".bin")).read_bytes()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("stale tile "+key)
        walls[int(key)], triangles = decode(blob)
        roofs.append(triangles)
    tree = sh.STRtree(sh.polygons(np.vstack(roofs).reshape(-1, 3, 2)))
    buf = bytearray(b"EXP1"+hashlib.sha256(manifest).digest())
    counts = np.zeros(4, np.int64)
    for key, edges in sorted(walls.items()):
        flags = classify(edges, tree)
        counts += np.bincount(flags, minlength=4)
        buf.extend(struct.pack("<ii", key, len(edges)))
        buf.extend(flags.tobytes())
    buf.extend(hashlib.sha256(buf).digest())
    tmp = root/"exposure.tmp"
    tmp.write_bytes(buf)
    tmp.replace(root/"exposure.bin")
    print("ambiguous, positive, negative, both", counts.tolist(), "bytes", len(buf))


if __name__ == "__main__":
    bake(Path(".ktdt_cache/core120"))
