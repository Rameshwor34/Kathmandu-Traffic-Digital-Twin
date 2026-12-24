"""Export the valley's main roads as a compact directed graph for the live web simulation.

Reads the v2 SUMO network and its OSM source, keeps motorway to tertiary roads that form one connected
network, applies the lanes read from imagery and writes gzipped JSON. No traffic data is involved.

    python scripts/export_live_network.py NET.xml OSM.xml TARGET.json.gz
"""
import csv
import gzip
import hashlib
import json
import math
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEEP = ("motorway", "trunk", "primary", "secondary", "tertiary")


def road_class(kind):
    name = (kind or "").removeprefix("highway.").removesuffix("_link")
    return KEEP.index(name) if name in KEEP else None


def simplify(points, tolerance=1.5):
    """Douglas-Peucker."""
    if len(points) < 3:
        return points
    (x0, y0), (x1, y1) = points[0], points[-1]
    dx, dy = x1 - x0, y1 - y0
    size = math.hypot(dx, dy)
    gaps = [abs(dy * (x - x0) - dx * (y - y0)) / size if size else math.hypot(x - x0, y - y0) for x, y in points[1:-1]]
    far = max(range(len(gaps)), key=gaps.__getitem__)
    if gaps[far] <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:far + 2], tolerance)[:-1] + simplify(points[far + 1:], tolerance)


def parse(net):
    edges, follow, signal, offset = {}, defaultdict(set), {}, None
    for _, e in ET.iterparse(net):
        if e.tag == "location":
            offset = tuple(map(float, e.get("netOffset").split(",")))
        elif e.tag == "edge":
            kind = road_class(e.get("type"))
            if e.get("function") is None and kind is not None:
                lanes = [x for x in e.findall("lane") if "passenger" not in x.get("disallow", "").split()]
                if lanes:
                    a, b = ([tuple(map(float, p.split(",")[:2])) for p in x.get("shape").split()]
                            for x in (lanes[0], lanes[-1]))
                    shape = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(a, b)] if len(a) == len(b) else a
                    edges[e.get("id")] = dict(kind=kind, lanes=len(lanes), speed=float(lanes[0].get("speed")), shape=shape)
            e.clear()
        elif e.tag == "connection":
            a, b = e.get("from"), e.get("to")
            if a in edges and b in edges:
                if e.get("dir") != "t":
                    follow[a].add(b)
                if e.get("tl"):
                    signal[a] = e.get("tl")
            e.clear()
        elif e.tag in ("junction", "tlLogic"):
            e.clear()
    return edges, follow, signal, offset


def largest_component(edges, follow):
    """Edges from which every other kept edge can be reached and which every other can reach."""
    back = defaultdict(set)
    for a in follow:
        for b in follow[a]:
            back[b].add(a)

    def reach(start, graph):
        seen, stack = {start}, [start]
        while stack:
            for x in graph[stack.pop()]:
                if x not in seen:
                    seen.add(x)
                    stack.append(x)
        return seen
    best, left = set(), set(edges)
    while len(left) > len(best):
        start = min(left)
        part = reach(start, follow) & reach(start, back)
        left -= part
        best = max(best, part, key=len)
    return best


def main():
    net, osm, target = map(Path, sys.argv[1:4])
    edges, follow, signal, offset = parse(net)
    way = lambda road: road.lstrip("-").split("#")[0]  # noqa: E731
    names = {}
    for _, e in ET.iterparse(osm):
        if e.tag == "way":
            tags = {t.get("k"): t.get("v") for t in e.findall("tag")}
            names[e.get("id")] = tags.get("name:en") or tags.get("name") or ""
            e.clear()
        elif e.tag == "node":
            e.clear()
    changed = 0
    with (ROOT / "research/evidence/imagery_network.csv").open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            if r["road"] in edges:
                changed += edges[r["road"]]["lanes"] != int(r["lanes"])
                edges[r["road"]]["lanes"] = int(r["lanes"])
    # U-turns are dropped except at dead ends, where a vehicle must be able to come back.
    turn = lambda a: a[1:] if a.startswith("-") else "-" + a  # noqa: E731
    for a in edges:
        if len(follow[a]) > 1:
            follow[a].discard(turn(a))
        elif not follow[a] and turn(a) in edges:
            follow[a].add(turn(a))
    keep = largest_component(edges, follow)
    follow = {a: {b for b in follow[a] if b in keep} for a in keep}
    for a in keep:
        edges[a].update(name=names.get(way(a), ""), signal=signal.get(a))
    before = Counter(b for a in keep for b in follow[a])
    for a in sorted(keep):  # merge plain continuations
        while a in follow and len(follow[a]) == 1:
            b, = follow[a]
            x, y = edges[a], edges[b]
            if (b == a or before[b] != 1 or x["signal"]
                    or any(x[k] != y[k] for k in ("kind", "lanes", "speed", "name"))):
                break
            x["shape"] = x["shape"] + y["shape"]
            x["signal"] = y["signal"]
            follow[a] = follow.pop(b)
    ids = sorted(follow)
    index = {a: i for i, a in enumerate(ids)}
    dx, dy = offset
    xs = [p[0] - dx for a in ids for p in edges[a]["shape"]]
    ys = [p[1] - dy for a in ids for p in edges[a]["shape"]]
    x0, y0 = round(min(xs)), round(min(ys))
    labels = sorted({edges[a]["name"] for a in ids})
    groups = sorted({edges[a]["signal"] for a in ids if edges[a]["signal"]})
    axis, rows = {}, []
    for a in ids:
        e = edges[a]
        points = simplify(e["shape"])
        flat, last = [], (0, 0)
        for x, y in points:
            here = round((x - dx - x0) * 2), round((y - dy - y0) * 2)
            flat += [here[0] - last[0], here[1] - last[1]]
            last = here
        phase = -1
        if e["signal"]:
            (ax, ay), (bx, by) = points[-2:]
            angle = math.degrees(math.atan2(by - ay, bx - ax)) % 180
            first = axis.setdefault(e["signal"], angle)
            gap = abs(angle - first) % 180
            phase = 0 if min(gap, 180 - gap) < 45 else 1
        rows.append([labels.index(e["name"]), e["kind"], e["lanes"], round(e["speed"] * 3.6),
                     groups.index(e["signal"]) if e["signal"] else -1, phase, flat])
    data = dict(meta=dict(source="OpenStreetMap contributors, ODbL 1.0, through the KTDT v2 SUMO network",
                          net_sha256=hashlib.sha256(net.read_bytes()).hexdigest(), crs="EPSG:32645", origin=[x0, y0],
                          unit_m=0.5, classes=KEEP, traffic="none: this file holds roads only",
                          roads_with_lanes_from_imagery=changed),
                names=labels, signals=len(groups), roads=rows, next=[sorted(index[b] for b in follow[a]) for a in ids])
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(gzip.compress(raw, 9, mtime=0))
    print(f"{len(keep)} of {len(edges)} edges kept, {len(ids)} after merging, {len(groups)} signals, "
          f"{len(labels)} names, {len(raw)} bytes, {target.stat().st_size} gzipped, {changed} lane counts corrected")


if __name__ == "__main__":
    main()
