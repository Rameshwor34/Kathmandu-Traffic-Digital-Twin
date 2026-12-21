"""Generate multi-span greenhouse envelopes on mapped footprint triangles."""
from collections import defaultdict
import struct

import numpy as np
import shapely as shp


def envelope(roof, walls):
    edges = walls[:, :4].reshape(-1, 2, 2).astype(float)
    rect = shp.get_coordinates(shp.oriented_envelope(shp.multipoints(edges[:, 0])))
    if len(rect) != 5:
        return None
    axes = np.diff(rect[:3], axis=0)
    lengths = np.linalg.norm(axes, axis=1)
    j = lengths.argmin()
    width = lengths[j]
    if width < .5 or width > 250:
        return None
    across = axes[j] / width
    along = np.array([-across[1], across[0]])
    origin = rect[j]
    top = float(roof[0, 6])
    spans = max(1, round(width / 6))
    span = width / spans
    rise = min(1.15, span * .22, (top - walls[:, 4:6].max()) * .36)
    step = span / 6
    faces = []

    def frame(p):
        return (p - origin) @ across

    def vertex(p, bottom=None):
        d = frame(p)
        phase = (d / span) % 1
        h = top - rise * (2 * phase - 1) ** 2
        return [p[0], h if bottom is None else bottom, p[1], (p-origin) @ along, d]

    def split(poly, cut):
        low, high = [], []
        a = poly[-1]
        d = frame(a) - cut
        for b in poly:
            q = frame(b) - cut
            if d * q < 0:
                point = a + d / (d-q) * (b-a)
                low.append(point)
                high.append(point)
            if q <= 0:
                low.append(b)
            if q >= 0:
                high.append(b)
            a, d = b, q
        return low, high

    def fan(points):
        for i in range(2, len(points)):
            faces.append([vertex(points[0]), vertex(points[i-1]), vertex(points[i])])

    cuts = np.arange(1, spans * 6) * step
    for triangle in roof[:, :6].reshape(-1, 3, 2).astype(float):
        dist = (triangle - origin) @ across
        rest = triangle
        for cut in cuts[(cuts > dist.min()) & (cuts < dist.max())]:
            piece, rest = split(rest, cut)
            fan(piece)
        fan(rest)
    for (a, b), row in zip(edges, walls):
        start, end = frame(a), frame(b)
        segments = [0, 1]
        if abs(end-start) > 1e-6:
            segments += [t for t in (cuts-start)/(end-start) if 0 < t < 1]
        last = None
        for t in sorted(segments):
            p = a + (b-a)*t
            foot = vertex(p, row[4]*(1-t) + row[5]*t)
            head = vertex(p)
            foot[3] = head[3] = np.linalg.norm(p-a)
            foot[4], head[4] = foot[1]-top, head[1]-top
            if last is not None:
                lo, hi = last
                faces.extend([[lo, hi, foot], [foot, hi, head]])
            last = foot, head
    out = np.asarray(faces, dtype="<f4")
    normals = np.cross(out[:, 1, :3]-out[:, 0, :3], out[:, 2, :3]-out[:, 0, :3])
    out = out[np.linalg.norm(normals, axis=1) > .0001]
    if not len(out) or not np.isfinite(out).all():
        raise ValueError("invalid greenhouse")
    return out


class Greenhouses:
    def __init__(self):
        self.tiles = defaultdict(list)
        self.count = self.faces = 0

    def add(self, cell, roof, walls):
        faces = envelope(roof, walls)
        if faces is None:
            return
        edges = walls[:, :4]
        centres = roof[:, :6].reshape(-1, 3, 2).mean(1)
        header = struct.pack("<3i", len(edges), len(centres), len(faces))
        self.tiles[int(cell)].append(header + edges.tobytes() + centres.tobytes() + faces.tobytes())
        self.count += 1
        self.faces += len(faces)

    def write(self, path):
        with path.open("wb") as f:
            f.write(struct.pack("<4si", b"KTH1", len(self.tiles)))
            for key, blocks in sorted(self.tiles.items()):
                f.write(struct.pack("<2i", key, len(blocks)))
                f.writelines(blocks)
