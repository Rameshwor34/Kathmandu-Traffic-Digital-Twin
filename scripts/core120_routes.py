"""Build a directed offline riding graph from the pinned SUMO network."""
import argparse
from collections import Counter
import json
from math import dist
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

import networkx as nx
from core120_lanes import NET, ORIGIN, OUT, ROOT, sha

REFERENCE = ROOT/"research/results/explorer/routes.json"
BOUNDS = (-5823.94, -6748.29, 6176.06, 3331.71)


def allowed(lane):
    allow = lane.get("allow", "all").split()
    deny = lane.get("disallow", "").split()
    return ("all" in allow or "motorcycle" in allow) and "motorcycle" not in deny and "all" not in deny


def read_graph(path):
    graph = nx.DiGraph()
    shapes = {}
    offset = None
    drop = Counter()
    it = ET.iterparse(path, events=("start", "end"))
    root = next(it)[1]
    for event, e in it:
        if event != "end":
            continue
        if e.tag == "location":
            offset = list(map(float, e.get("netOffset").split(",")))
            ox, oz = ORIGIN + offset
        elif e.tag == "lane" and allowed(e):
            if offset is None:
                raise ValueError("No model origin")
            key = e.get("id")
            points = []
            for pair in e.get("shape").split():
                east, north = map(float, pair.split(",")[:2])
                x, z = round(east-ox, 3), round(north-oz, 3)
                if not (BOUNDS[0] <= x <= BOUNDS[2] and BOUNDS[1] <= z <= BOUNDS[3]):
                    break
                if not points or (x, z) != points[-1]:
                    points.append((x, z))
            else:
                if len(points) >= 2:
                    shapes[key] = points
        elif e.tag == "connection":
            origin = e.get("from")+"_"+e.get("fromLane")
            target = e.get("via") or (e.get("to")+"_"+e.get("toLane"))
            if origin in shapes and target in shapes:
                gap = dist(shapes[origin][-1], shapes[target][0])
                if gap > .15:
                    drop["discontinuous"] += 1
                elif not allowed(e):
                    drop["restricted"] += 1
                else:
                    graph.add_edge(origin, target)
        e.clear()
        root.clear()
    if not graph:
        raise ValueError("No connected lanes")
    keep = max(nx.strongly_connected_components(graph), key=len)
    drop["outside_component"] = len(shapes)-len(keep)
    return {k: (shapes[k], sorted(set(graph.successors(k)) & keep)) for k in sorted(keep)}, dict(drop)


def encode(data, file):
    ids = {k: i for i, k in enumerate(data)}
    with file.open("wb") as stream:
        stream.write(struct.pack("<4si", b"KTR2", len(ids)))
        for key, (line, to) in data.items():
            if not to or len(line) < 2:
                raise ValueError("Broken graph")
            stream.write(struct.pack("<BHH", int(key.startswith(":")), len(line), len(to)))
            for x, z in line:
                stream.write(struct.pack("<ff", x, z))
            for node in to:
                stream.write(struct.pack("<i", ids[node]))


def build(write=False):
    digest = sha(NET)
    pin = json.loads((ROOT/"research/results/explorer/lanes.json").read_text())["hashes"][NET.name]
    if digest != pin:
        raise ValueError("Unverified SUMO graph")
    graph, excluded = read_graph(NET)
    temp = OUT/"navigation.tmp"
    encode(graph, temp)
    summary = dict(network_sha256=digest, lanes=len(graph), internal=sum(k.startswith(":") for k in graph),
                   links=sum(len(arcs) for _, arcs in graph.values()), excluded=excluded,
                   vertices=sum(len(line) for line, _ in graph.values()),
                   max_join_m=round(max(dist(line[-1], graph[n][0][0]) for line, to in graph.values() for n in to), 5),
                   sha256=sha(temp), size=temp.stat().st_size)
    print(summary)
    if write:
        REFERENCE.write_text(json.dumps(summary, indent=2)+"\n", encoding="utf8")
    elif summary != json.loads(REFERENCE.read_text()):
        raise ValueError("Review changed navigation graph")
    temp.replace(OUT/"navigation.bin")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--write", action="store_true")
    build(p.parse_args().write)
