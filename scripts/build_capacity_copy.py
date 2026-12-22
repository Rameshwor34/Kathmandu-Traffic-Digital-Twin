"""Build a test copy of the corridor whose lane counts match the measured discharge (realism.md R3j).

Each road with a tagged width W gets round(W x 523.6 / 1805) lanes, at least one, of equal width. Roads,
turning movements, permissions, speeds and signal stages stay as published. The published network is only
read. The copy goes to the git-ignored cache, its hash and checks to results/robustness/r3/capacity_copy.json.

With --apart (R3k) turns keep to their own side of a widened road, so no two turning paths of one approach
cross. That copy is recorded in apart_copy.json.

With --imagery (R3m) only the roads in research/evidence/imagery_network.csv change, to the lanes and widths read
from satellite imagery, again with turns kept apart. That copy is recorded in imagery_copy.json.
"""
import csv
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_capacity  # noqa: E402
import run_r3  # noqa: E402

NET, COPY, APART = run_r3.batch.NET, run_r3.CAPACITY_COPY, run_r3.APART_COPY
DEFAULT = check_capacity.DEFAULT_WIDTH
# Kerb side, straight on, centre side, for traffic that keeps left.
SIDE = {"l": 0, "L": 0, "s": 1, "r": 2, "R": 2, "t": 2, "T": 2}


def spread(old, new, lane):
    """New lanes that replace an old lane, counting both from the kerb."""
    if new <= old:
        return [lane * new // old]
    return [k for k in range(new) if k * old // new == lane]


def remap(pairs, old_from, new_from, old_to, new_to):
    """Lane pairs of one movement on the new lanes, in kerb order and without crossings."""
    a = sorted({x for f, _ in pairs for x in spread(old_from, new_from, f)})
    b = sorted({x for _, t in pairs for x in spread(old_to, new_to, t)})
    size = max(len(a), len(b))
    return sorted({(a[i * len(a) // size], b[i * len(b) // size]) for i in range(size)})


def approach(moves, plan, targets):
    """New lane pairs of every movement leaving one road: {name: pairs}.

    moves: {name: (direction, old pairs)}; plan: (old, new) lanes of the road; targets: {name: (old, new)}.
    Lanes count from the kerb, which is the left-turn side here. Where a road gains lanes, a turn keeps
    only the new lane on its own side, so two turning paths of one approach never cross. A turn from one lane
    into a road that gains lanes enters the lane on its own side instead of fanning out.
    """
    plain = {k: remap(pairs, *plan, *targets[k]) for k, (_, pairs) in moves.items()}
    for k, (direction, _) in moves.items():
        if SIDE[direction] != 1 and targets[k][1] > targets[k][0] and len({f for f, _ in plain[k]}) == 1:
            plain[k] = [(min if SIDE[direction] == 0 else max)(plain[k])]
    ranks = {SIDE[d] for d, _ in moves.values()}
    if plan[1] <= plan[0] or len(ranks) < 2:
        return plain
    out = {}
    for k, (direction, pairs) in moves.items():
        if SIDE[direction] == 1:
            out[k] = plain[k]
            continue
        end = min if SIDE[direction] == 0 else max
        lane = end(x for f, _ in pairs for x in spread(*plan, f))
        out[k] = [(lane, end(x for _, t in pairs for x in spread(*targets[k], t)))]
    return out


def crossings(root):
    """Pairs of movements of one approach whose paths cross: {(road, leftmost target, rightmost target)}."""
    rows = defaultdict(list)
    for c in root.findall("connection"):
        if c.get("from")[0] != ":":
            rows[c.get("from")].append((SIDE[c.get("dir")], int(c.get("fromLane")), int(c.get("toLane")), c.get("to")))
    return {(road, a[3], b[3]) for road, items in rows.items() for a in items for b in items
            if a[1] > b[1] and (a[0] < b[0] or (a[3] == b[3] and a[2] < b[2]))}


def lane_plan(root, rate, lane_flow):
    """{edge: (old lanes, new lanes, new lane width or None)}"""
    plan = {}
    for edge in root.findall("edge"):
        if edge.get("function") == "internal":
            continue
        lanes = edge.findall("lane")
        if any(x.get("width") for x in lanes):
            width = sum(float(x.get("width", DEFAULT)) for x in lanes)
            new = max(1, round(width * rate / lane_flow))
            plan[edge.get("id")] = (len(lanes), new, width / new)
        else:
            plan[edge.get("id")] = (len(lanes), len(lanes), None)
    return plan


def imagery_plan(root):
    """Published lanes except for the roads read from imagery."""
    lanes = {e.get("id"): len(e.findall("lane")) for e in root.findall("edge") if e.get("function") != "internal"}
    plan = {k: (n, n, None) for k, n in lanes.items()}
    with (run_r3.ROOT / "research/evidence/imagery_network.csv").open(encoding="utf-8", newline="") as stream:
        for r in csv.DictReader(stream):
            new = int(r["lanes"])
            plan[r["road"]] = (lanes[r["road"]], new, float(r["width_m"]) / new)
    return plan


def movements(root):
    out = defaultdict(list)
    for c in root.findall("connection"):
        if c.get("from")[0] != ":":
            out[c.get("from"), c.get("to")].append((int(c.get("fromLane")), int(c.get("toLane"))))
    return out


def stage_letters(root):
    """{signal: {movement: its state letter in every phase}}, one string per movement."""
    out = {}
    for logic in root.findall("tlLogic"):
        states = [p.get("state") for p in logic.findall("phase")]
        rows = defaultdict(set)
        for c in root.findall("connection"):
            if c.get("tl") == logic.get("id"):
                rows[c.get("from"), c.get("to")].add("".join(s[int(c.get("linkIndex"))] for s in states))
        if any(len(v) != 1 for v in rows.values()):
            raise ValueError(f"lanes of one movement differ at {logic.get('id')}")
        out[logic.get("id")] = {k: v.pop() for k, v in rows.items()}
    return out


def build(root, plan, folder, target, apart=False):
    folder.mkdir(parents=True, exist_ok=True)
    netconvert = run_r3.sumo_tool("netconvert")
    subprocess.run([netconvert, "-s", str(NET), "--plain-output-prefix", str(folder / "p"), "--lefthand", "true"],
                   check=True, capture_output=True)
    edges = ET.parse(folder / "p.edg.xml")
    for edge in edges.getroot().findall("edge"):
        old, new, width = plan[edge.get("id")]
        if width is None or (old == new and all(x.get("width") is None for x in edge.findall("lane"))
                             and edge.get("width") and abs(float(edge.get("width")) - width) < 0.01):
            continue
        lanes = edge.findall("lane")
        permission = {k: lanes[0].get(k) for k in ("allow", "disallow") if lanes and lanes[0].get(k)}
        for lane in lanes:
            edge.remove(lane)
        edge.attrib.update(permission, numLanes=str(new), width=f"{width:.2f}")
    edges.write(folder / "e.edg.xml")

    moves, letters = movements(root), stage_letters(root)
    signal_of = {m: s for s, rows in letters.items() for m in rows}
    connections, controlled, index = ET.Element("connections"), ET.Element("tlLogics"), Counter()
    order = defaultdict(list)
    new_pairs = {(a, b): remap(pairs, *plan[a][:2], *plan[b][:2]) for (a, b), pairs in moves.items()}
    if apart:
        direction = {(c.get("from"), c.get("to")): c.get("dir") for c in root.findall("connection")}
        for road in {a for a, _ in moves}:
            leaving = {b: (direction[a, b], pairs) for (a, b), pairs in moves.items() if a == road}
            for b, pairs in approach(leaving, plan[road][:2], {b: plan[b][:2] for b in leaving}).items():
                new_pairs[road, b] = pairs
    for a, b in moves:
        for f, t in new_pairs[a, b]:
            row = {"from": a, "to": b, "fromLane": str(f), "toLane": str(t)}
            ET.SubElement(connections, "connection", row)
            if (a, b) in signal_of:
                order[signal_of[a, b]].append(((a, b), row))
    for logic in root.findall("tlLogic"):
        name = logic.get("id")
        item = ET.SubElement(controlled, "tlLogic", {k: logic.get(k) for k in ("id", "type", "programID", "offset")})
        for i, phase in enumerate(logic.findall("phase")):
            ET.SubElement(item, "phase", duration=phase.get("duration"),
                          state="".join(letters[name][m][i] for m, _ in order[name]))
    for name, rows in order.items():
        for _, row in rows:
            ET.SubElement(controlled, "connection", {**row, "tl": name, "linkIndex": str(index[name])})
            index[name] += 1
    ET.ElementTree(connections).write(folder / "c.con.xml")
    ET.ElementTree(controlled).write(folder / "t.tll.xml")
    subprocess.run([netconvert, "-n", str(folder / "p.nod.xml"), "-e", str(folder / "e.edg.xml"),
                    "-x", str(folder / "c.con.xml"), "-i", str(folder / "t.tll.xml"), "-t", str(folder / "p.typ.xml"),
                    "-o", str(target), "--lefthand", "true", "--junctions.limit-turn-speed", "5.5",
                    "--junctions.corner-detail", "5", "--no-turnarounds", "true",
                    "--offset.disable-normalization", "true"], check=True, capture_output=True)
    return ET.parse(target).getroot()


def summary(root):
    """What must not change: road ends, speeds, permissions, movements and the stages each one gets."""
    roads = {}
    for e in root.findall("edge"):
        if e.get("function") != "internal":
            lanes = e.findall("lane")
            roads[e.get("id")] = (e.get("from"), e.get("to"), tuple(sorted({
                (x.get("speed"), x.get("allow"), x.get("disallow")) for x in lanes}, key=str)))
    durations = {t.get("id"): [p.get("duration") for p in t.findall("phase")] for t in root.findall("tlLogic")}
    return dict(roads=roads, movements=sorted(movements(root)), stages=stage_letters(root), durations=durations)


def main():
    imagery = "--imagery" in sys.argv[1:]
    apart = imagery or "--apart" in sys.argv[1:]
    copy = run_r3.IMAGERY_COPY if imagery else APART if apart else COPY
    root, published = ET.parse(NET).getroot(), run_r3.batch.sha(NET)
    rate, _, _, lane_flow, _ = check_capacity.table()
    plan = imagery_plan(root) if imagery else lane_plan(root, rate, lane_flow)
    before = summary(root)
    keep = {k: (old, old, None) for k, (old, _, _) in plan.items()}
    targets = (("control", keep, copy.with_name("control.net.xml")), ("copy", plan, copy))
    for name, lanes, target in targets:
        after = build(root, lanes, copy.parent / name, target, apart)
        new = summary(after)
        wrong = [k for k in before if before[k] != new[k]]
        counts = {e.get("id"): len(e.findall("lane")) for e in after.findall("edge") if e.get("function") != "internal"}
        if wrong or counts != {k: v[1] for k, v in lanes.items()}:
            raise ValueError(f"{name}: changed {wrong or 'lane counts'}")
    if run_r3.batch.sha(NET) != published:
        raise ValueError("the published network changed")
    changed = Counter(f"{old} to {new}" for old, new, _ in plan.values() if old != new)
    record = dict(published_sha256=published, sha256=run_r3.copy_sha(copy),
                  control_sha256=run_r3.copy_sha(copy.with_name("control.net.xml")),
                  measured_pcu_h_per_m=round(rate, 1), model_pcu_h_per_lane=round(lane_flow),
                  roads=len(plan), roads_with_new_lane_count=sum(changed.values()), changes=dict(sorted(changed.items())),
                  unchanged=["road ends", "speeds", "permissions", "movements", "signal stages and durations"])
    if apart:
        record["crossing_paths"] = {"published": len(crossings(root)), "copy": len(crossings(after))}
        if record["crossing_paths"]["copy"] > record["crossing_paths"]["published"]:
            raise ValueError(f"crossing paths: {sorted(crossings(after))[:5]}")
    if imagery:
        for key in ("measured_pcu_h_per_m", "model_pcu_h_per_lane"):
            del record[key]
        record["roads_set_from_imagery"] = sum(v[2] is not None for v in plan.values())
    (run_r3.OUT / run_r3.RECORDS[copy]).write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
