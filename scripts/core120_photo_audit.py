"""Compare cached Panoramax camera locations with the HDRP ground-plane meshes.

Run core120_panorama.py --fetch first. These offsets are model consistency
diagnostics, not measured GPS errors or guarantees of safe rider placement.
"""
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
from uuid import UUID

import numpy as np
import shapely as sh

from core120_exposure import decode

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT/".ktdt_cache/core120"
STREETS = ROOT/"unity/KTDT/Assets/StreamingAssets/Valley/streets.bin"
OUTPUT = ROOT/"research/results/explorer/arcs/alignment.csv"


def asphalt(path):
    """Follow Core120Stream.DecodeStreet, excluding sidewalk and paint batches."""
    size = path.stat().st_size
    with path.open("rb") as f:
        magic, count = struct.unpack("<4si", f.read(8))
        if magic != b"KTR1" or count <= 0:
            raise ValueError("Unexpected street data")
        for _ in range(count):
            _, kind, n = struct.unpack("<iii", f.read(12))
            if n < 0 or n*32 > size-f.tell():
                raise ValueError("Invalid street batch size")
            if kind != 0:
                f.seek(n*32, 1)
                continue
            quads = np.frombuffer(f.read(n*32), "<f4").reshape(-1, 4, 2)
            yield quads[:, [0, 1, 2]]
            yield quads[:, [3, 2, 1]]
        if f.read(1):
            raise ValueError("Trailing street data")


def roofs(cache):
    for key, expected in json.loads((cache/"tiles.json").read_bytes())["tiles"].items():
        blob = (cache/"tiles"/f"{int(key)}.bin").read_bytes()
        if sha256(blob).hexdigest() != expected:
            raise ValueError("Stale building tile "+key)
        _, triangles = decode(blob)
        yield triangles.reshape(-1, 3, 2)


def nearby(batches, low, high):
    # Keep complete triangles touching the search rectangle. Centroid filtering
    # would discard long road strips with both endpoints outside the rectangle.
    for batch in batches:
        keep = ((batch.max(axis=1) >= low) & (batch.min(axis=1) <= high)).all(axis=1)
        if keep.any():
            shapes = sh.polygons(batch[keep])
            yield from shapes[sh.area(shapes) > 0]


def offsets(xz, road_batches, roof_batches, margin=100):
    """Return asphalt gap, depth in roof union and separate model-view positions."""
    xz = np.asarray(xz, dtype=float)
    if xz.ndim != 2 or xz.shape[1] != 2 or not len(xz) or not np.isfinite(xz).all():
        raise ValueError("Expected finite local coordinates")
    low, high = xz.min(axis=0)-margin, xz.max(axis=0)+margin
    points = sh.points(xz)
    roads = list(nearby(road_batches, low, high))
    if not roads:
        raise ValueError("No nearby asphalt")
    tree = sh.STRtree(roads)
    gap = sh.distance(points, tree.geometries[tree.nearest(points)])
    # Remove internal triangle seams before measuring the nearest exterior.
    union = sh.union_all(list(nearby(roof_batches, low, high)))
    depth = np.zeros(len(points))
    model = xz.copy()
    if not union.is_empty:
        inside = sh.contains(union, points)
        depth[inside] = sh.distance(points[inside], union.boundary)
        for i in np.flatnonzero(sh.distance(union, points) <= .45):
            model[i] = viewpoint(points[i], tree, union)
    if np.any(gap >= margin) or np.any(depth >= margin):
        raise ValueError("Increase search margin to verify nearest boundary")
    return gap, depth, model


def viewpoint(photo, tree, union):
    """Return a nearby model camera point, retaining the original photo position."""
    ids = tree.query(photo.buffer(5.01))
    asphalt = sh.union_all(tree.geometries[ids])
    # Small margins absorb rounding to millimetres and polygonal buffer chords.
    space = asphalt.buffer(-.002).difference(union.buffer(.502, quad_segs=32))
    if space.is_empty:
        raise ValueError("No clear road within 5 m of camera")
    candidate = sh.get_point(sh.shortest_line(photo, space), -1)
    xy = sh.get_coordinates(candidate)[0].round(3)
    camera = sh.Point(xy)
    if photo.distance(camera) > 5 or camera.distance(union) < .5 or not asphalt.contains(camera):
        raise ValueError("No clear road within 5 m of camera")
    return xy


def audit():
    records = json.loads((CACHE/"panoramax/manifest.json").read_bytes())["items"]
    ids = [str(UUID(r["id"])) for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate images")
    region = json.loads((CACHE/"patches.json").read_bytes())
    if region["epsg"] != 32645:
        raise ValueError("Expected UTM zone 45N")
    xy = np.asarray([(r["east"], r["north"]) for r in records], dtype=float)
    gap, depth, model = offsets(xy-region["origin"], asphalt(STREETS), roofs(CACHE))
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "east", "north", "road_gap_m", "roof_depth_m", "model_east", "model_north"])
        for key, (x, y), g, d, (u, v) in zip(ids, xy, gap, depth, model+region["origin"], strict=True):
            writer.writerow([key, *(f"{q:.3f}" for q in (x, y, g, d, u, v))])
    print(len(ids), "photos,", int((gap > 0).sum()), "off asphalt,", int((depth > 0).sum()), "inside roofs")


if __name__ == "__main__":
    audit()
