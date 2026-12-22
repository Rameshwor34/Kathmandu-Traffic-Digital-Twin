"""Build a test copy of the corridor whose lane counts match the measured discharge (realism.md R3j).

Each road with a tagged width W gets round(W x 523.6 / 1805) lanes, at least one, of equal width. Roads,
turning movements, permissions, speeds and signal stages stay as published. The published network is only
read. The copy goes to the git-ignored cache, its hash and checks to results/robustness/r3/capacity_copy.json.
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_capacity  # noqa: E402
import run_r3  # noqa: E402

NET, COPY = run_r3.batch.NET, run_r3.CAPACITY_COPY
DEFAULT = check_capacity.DEFAULT_WIDTH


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


def build(root, plan, folder, target):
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
    for (a, b), pairs in moves.items():
        for f, t in remap(pairs, plan[a][0], plan[a][1], plan[b][0], plan[b][1]):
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
    root, published = ET.parse(NET).getroot(), run_r3.batch.sha(NET)
    rate, _, _, lane_flow, _ = check_capacity.table()
    plan, before = lane_plan(root, rate, lane_flow), summary(root)
    keep = {k: (old, old, None) for k, (old, _, _) in plan.items()}
    targets = (("control", keep, COPY.with_name("control.net.xml")), ("copy", plan, COPY))
    for name, lanes, target in targets:
        after = build(root, lanes, COPY.parent / name, target)
        new = summary(after)
        wrong = [k for k in before if before[k] != new[k]]
        counts = {e.get("id"): len(e.findall("lane")) for e in after.findall("edge") if e.get("function") != "internal"}
        if wrong or counts != {k: v[1] for k, v in lanes.items()}:
            raise ValueError(f"{name}: changed {wrong or 'lane counts'}")
    if run_r3.batch.sha(NET) != published:
        raise ValueError("the published network changed")
    changed = Counter(f"{old} to {new}" for old, new, _ in plan.values() if old != new)
    record = dict(published_sha256=published, sha256=run_r3.copy_sha(COPY),
                  control_sha256=run_r3.copy_sha(COPY.with_name("control.net.xml")),
                  measured_pcu_h_per_m=round(rate, 1), model_pcu_h_per_lane=round(lane_flow),
                  roads=len(plan), roads_with_new_lane_count=sum(changed.values()), changes=dict(sorted(changed.items())),
                  unchanged=["road ends", "speeds", "permissions", "movements", "signal stages and durations"])
    (run_r3.OUT / "capacity_copy.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
