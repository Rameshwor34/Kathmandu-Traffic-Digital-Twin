"""Fold roof triangles at the ridge, preserving the footprint and inner courts."""
from collections import defaultdict
import struct

import numpy as np
import shapely as shp


def fold(poly, triangles, walls, eave, tags):
    rect = shp.get_coordinates(shp.oriented_envelope(poly))[:3]
    axes = np.diff(rect, axis=0)
    lengths = np.linalg.norm(axes, axis=1)
    across = tags.get("roof:orientation") == "across"
    j = np.argmax(lengths) if across else np.argmin(lengths)
    if lengths[j] < 1:
        return None
    normal = axes[j] / lengths[j]
    half = lengths[j] * .5
    centre = (rect[0] + rect[2]) * .5
    try:
        rise = float(tags.get("roof:height", ""))
    except ValueError:
        rise = 0
    if not .2 <= rise <= 8:
        rise = min(3.5, half * .4)

    faces = []

    def clip(points, sign):
        result = []
        prev = points[-1]
        d = sign * ((prev - centre) @ normal)
        for p in points:
            q = sign * ((p - centre) @ normal)
            if d * q < 0:
                result.append(prev + d / (d - q) * (p - prev))
            if q >= 0:
                result.append(p)
            prev, d = p, q
        return result

    def point(p, base=False):
        y = 0 if base else rise * max(0, 1 - abs((p - centre) @ normal) / half)
        return [p[0], eave + y, p[1]]

    for triangle in triangles:
        for sign in (-1, 1):
            parts = clip(triangle, sign)
            for i in range(2, len(parts)):
                faces.append([point(parts[0]), point(parts[i-1]), point(parts[i])])
    # Close the end walls. Exterior rings are CCW in the east/north plane.
    for a, b in walls:
        d, q = (a - centre) @ normal, (b - centre) @ normal
        edge = [a, a + d / (d - q) * (b - a), b] if d * q < 0 else [a, b]
        for p, r in zip(edge, edge[1:]):
            faces.append([point(p, True), point(p), point(r, True)])
            faces.append([point(r, True), point(p), point(r)])
    out = np.asarray(faces, dtype="<f4")
    u, v = out[:, 1] - out[:, 0], out[:, 2] - out[:, 0]
    normals = np.cross(u, v)
    out = out[np.linalg.norm(normals, axis=1) > .0001]
    if not np.isfinite(out).all() or not len(out):
        raise ValueError("invalid gable")
    return out


class Gables:
    def __init__(self):
        self.tiles = defaultdict(list)
        self.count = self.faces = 0
        self.locations = []

    def add(self, cell, roof, walls, tags):
        tri = roof[:, :6].reshape(-1, 3, 2)
        edges = walls[:, :4].reshape(-1, 2, 2)
        poly = shp.multipoints(edges[:, 0])
        faces = fold(poly, tri.astype(float), edges.astype(float), float(roof[0, 6]), tags)
        if faces is None:
            return
        # Match runtime midpoint and centroid keys using the baked float32 coordinates.
        header = struct.pack("<4i", len(edges), len(tri), len(faces), int(roof[0, 7]))
        self.tiles[int(cell)].append(header + edges.mean(1).tobytes() + tri.mean(1).tobytes() + faces.tobytes())
        self.count += 1
        self.faces += len(faces)
        self.locations.append(tuple(np.floor(edges[:, 0].mean(0) / 100).astype(int)))

    def write(self, path):
        with path.open("wb") as f:
            f.write(struct.pack("<4si", b"KTG1", len(self.tiles)))
            for key, blocks in sorted(self.tiles.items()):
                f.write(struct.pack("<2i", key, len(blocks)))
                f.writelines(blocks)
