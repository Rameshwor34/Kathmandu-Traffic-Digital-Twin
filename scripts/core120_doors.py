"""Align mapped entrance nodes to baked walls, checking clearance on both jambs."""
import hashlib
import json
from pathlib import Path
import numpy as np
import osmium
from pyproj import Transformer
import shapely as sh

from core120_exposure import decode
from core120_crosswalks import PBF, ROOT


def align(point, edge, tree):
    a, b = edge
    tangent = b-a
    length = np.linalg.norm(tangent)
    if length < .5:
        return None
    tangent = tangent/length
    p = a + tangent*np.clip((point-a)@tangent, 0, length)
    if np.linalg.norm(p-point) > .35:
        return None
    normal = tangent[::-1]*[1, -1]
    samples = p + np.array([-.64, 0, .64])[:, None]*tangent
    for direction in (normal, -normal):
        inside = tree.query(sh.points(samples-.16*direction), predicate="intersects")[0]
        if len(set(inside)) != 3:
            continue
        if any(tree.query(sh.points(samples+d*direction), predicate="intersects").size for d in (.16, .52)):
            continue
        return p, direction
    return None


def bake():
    proj = Transformer.from_crs(4326, 32645, always_xy=True)
    candidates = []
    for node in osmium.FileProcessor(PBF, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("entrance")):
        if node.tags.get("entrance") not in ("yes", "main", "shop", "home", "staircase", "service"):
            continue
        x, y = proj.transform(node.location.lon, node.location.lat)
        if 328665 < x < 340665 and 3059895 < y < 3069975:
            candidates.append((node.id, np.array([x-334488.94, y-3066643.29]), node.tags["entrance"]))
    manifest = (ROOT/"tiles.json").read_bytes()
    edges, roofs = [], []
    for k, digest in json.loads(manifest)["tiles"].items():
        blob = (ROOT/"tiles"/(k+".bin")).read_bytes()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("Stale tile "+k)
        walls, tops = decode(blob)
        edges.append(walls)
        roofs.append(tops)
    edges = np.vstack(edges).reshape(-1, 2, 2).astype(float)
    walls = sh.STRtree(sh.linestrings(edges))
    tree = sh.STRtree(sh.polygons(np.vstack(roofs).reshape(-1, 3, 2)))
    doors = []
    for node, point, kind in sorted(candidates):
        i = walls.nearest(sh.Point(point))
        match = align(point, edges[i], tree)
        if match is None:
            continue
        (x, z), (dx, dz) = match
        if any((d["x"]-x)**2+(d["z"]-z)**2 < 1.4**2 for d in doors):
            continue
        doors.append(dict(node=node, x=x, z=z, dx=dx, dz=dz, kind=kind))
    if not doors:
        raise ValueError("No aligned doors")
    out = ROOT/"doors.tmp"
    out.write_text(json.dumps(dict(tiles=hashlib.sha256(manifest).hexdigest(), items=doors)))
    out.replace(ROOT/"doors.json")
    print("Entrance candidates", len(candidates), "aligned", len(doors))


if __name__ == "__main__":
    bake()
