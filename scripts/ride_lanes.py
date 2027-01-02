"""Lanes east of the project's SUMO network, built from OpenStreetMap ways for the browser ride only.

These lanes are a simple construction (one lane each way, traffic on the left, curves at shared nodes). They are not
part of the study network and no experiment uses them.
"""
import json
from collections import defaultdict

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

WIDTH = dict(trunk=9, primary=8, secondary=7, tertiary=6, residential=4.5, service=3.5, unclassified=4, living_street=4, pedestrian=4, track=3.2)
MAIN = {"trunk", "primary", "secondary", "tertiary"}


def along(p):
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])


def cut(p, a, b):
    """The part of a line from a to b metres."""
    s = along(p)
    inner = p[(s > a + .01) & (s < b - .01)]
    at = lambda t: [np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]
    return np.vstack([at(a), inner, at(b)])


def shift(p, off):
    """Move a line to the left of its direction; x runs east and z south."""
    d = np.diff(p, axis=0)
    d /= np.maximum(np.hypot(*d.T), 1e-6)[:, None]
    n = np.column_stack([d[:, 1], -d[:, 0]])
    m = np.vstack([n[:1], (n[:-1] + n[1:])/2, n[-1:]])
    m /= np.maximum(np.hypot(*m.T), .5)[:, None]
    return p + off*m


def bend(a, b):
    """A curve from the end of lane a to the start of lane b."""
    p, q = a[-1], b[0]
    u, v = a[-1] - a[-2], b[1] - b[0]
    u, v = u/max(np.hypot(*u), 1e-6), v/max(np.hypot(*v), 1e-6)
    gap = np.hypot(*(q - p))
    if gap < .3:
        return np.vstack([p, q + v*.1])
    k = gap*(.62 if u @ v < -.5 else .4)
    t = np.linspace(0, 1, 7 if u @ v < .95 else 3)[:, None]
    return (1 - t)**3*p + 3*(1 - t)**2*t*(p + k*u) + 3*(1 - t)*t**2*(q - k*v) + t**3*q


def east_lanes(path, local, lines, lanes, follow, limit):
    core = len(lines)
    dense = np.vstack([cut(p, 0, along(p)[-1])[[0, -1]] if len(p) < 3 else p for p, l in zip(lines, lanes) if p[:, 0].max() > 5600])
    filled = []
    for p in lines:
        if p[:, 0].max() > 5600:
            s = along(p)
            t = np.arange(0, s[-1] + 2, 2)
            filled.append(np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]))
    near_core = cKDTree(np.vstack([dense, *filled]))
    ways, uses = [], defaultdict(int)
    for line in path.open():
        ident, tags, points = json.loads(line)
        kind = tags["highway"].removesuffix("_link")
        if kind not in WIDTH:
            continue
        nodes = [tuple(p) for p in points]
        xy = local(points)*[1, -1]
        if xy[:, 0].max() < 5900 or xy[:, 0].min() > limit:
            continue
        ways.append((kind, tags.get("oneway", "no"), nodes, xy))
        for node in nodes:
            uses[node] += 1
        uses[nodes[0]] += 1
        uses[nodes[-1]] += 1
    edges = []
    for kind, oneway, nodes, xy in ways:
        start = 0
        for i in range(1, len(nodes)):
            if uses[nodes[i]] < 2 and i < len(nodes) - 1:
                continue
            p = xy[start:i + 1]
            keep = np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > .05])
            if keep.sum() > 1 and -3331 < p[:, 1].mean() < 6748 and p[:, 0].max() < limit:
                edges.append((kind, oneway, nodes[start], nodes[i], p[keep]))
            start = i
    degree = defaultdict(int)
    for _, _, a, b, _ in edges:
        degree[a] += 1
        degree[b] += 1
    new, into, outof, pair = [], defaultdict(list), defaultdict(list), {}
    for kind, oneway, a, b, p in edges:
        size = along(p)[-1]
        room = lambda node: min(.36*size, WIDTH[kind]*.5 + 1.5 if degree[node] > 2 else .6)
        p = cut(p, room(a), size - room(b))
        far = near_core.query(p)[0]
        if far.max() < 6:  # the core has this street already
            continue
        made = []
        for way, q, first, last in ((oneway != "-1", p, a, b), (oneway not in ("yes", "1", "true"), p[::-1], b, a)):
            if way:
                q = shift(q, 0 if oneway in ("yes", "-1") else WIDTH[kind]*.24)
                made.append(len(new))
                outof[first].append(len(new))
                into[last].append(len(new))
                new.append((q, kind in MAIN))
        if len(made) == 2:
            pair[made[0]], pair[made[1]] = made[1], made[0]
    links = [(a, b) for node in into for a in into[node] for b in outof[node] if pair.get(a) != b or len(outof[node]) == 1]
    # Join the two networks where a street was cut.
    plain = [i for i in range(core) if not lanes[i][0] & 1 and lines[i][:, 0].max() > 5600]
    ends, starts = (cKDTree([lines[i][k] for i in plain]) for k in (-1, 0))
    heads = lambda p, k: (p[1] - p[0]) if k == 0 else (p[-1] - p[-2])
    turnable = lambda u, v: u @ v > -.3*np.hypot(*u)*np.hypot(*v)
    joins = []
    have_in, have_out = {b for _, b in links}, {a for a, _ in links}
    for j, (q, _) in enumerate(new):
        if q[:, 0].min() > 6900:
            continue
        for tree, have, k in ((ends, have_in, 0), (starts, have_out, -1)):
            distance, who = tree.query(q[k], k=6, distance_upper_bound=40 if j not in have else 14)
            found = [plain[w] for d, w in zip(distance, who) if np.isfinite(d) and turnable(heads(lines[plain[w]], -1 if k == 0 else 0), heads(q, k))]
            joins += [(i, core + j) if k == 0 else (core + j, i) for i in found[:2]]
    total = [(a + core, b + core) for a, b in links] + joins
    count = core + len(new)
    rows = [(i, int(b)) for i, f in enumerate(follow) for b in f] + total
    graph = np.array(rows)
    label = connected_components(coo_matrix((np.ones(len(graph)), graph.T), shape=(count, count)), directed=True, connection="strong")[1]
    good = label == np.bincount(label[:core]).argmax()
    print("east: lanes", len(new), "joined to the core by", len(joins), "reachable", int(good[core:].sum()))
    if good[core:].sum() < .6*len(new):
        raise ValueError("the east is not connected to the core")
    index = -np.ones(count, int)
    index[:core] = np.arange(core)
    index[core:][good[core:]] = core + np.arange(good[core:].sum())
    lines, lanes = list(lines), list(lanes)
    follow = [list(f) for f in follow]
    grade = [0]*core
    for j, (q, main) in enumerate(new):
        if good[core + j]:
            lines.append(q)
            lanes.append((0, 0, 0))
            follow.append([])
            grade.append(int(main))
    for a, b in total:
        a, b = index[a], index[b]
        if a < 0 or b < 0:
            continue
        follow[a].append(len(lines))
        lines.append(bend(lines[a], lines[b]))
        lanes.append((1, 0, 0))
        follow.append([b])
        grade.append(0)
    lanes = [(l[0], len(p), len(f)) for l, p, f in zip(lanes, lines, follow)]
    return lines, lanes, [np.array(f, "<i4") for f in follow], np.array(grade)
