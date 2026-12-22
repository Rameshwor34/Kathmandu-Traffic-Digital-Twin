"""Build a test copy of the corridor with every lane between 3.0 and 3.5 m wide (realism.md R3f).

The published network is only read. The copy goes to the git-ignored cache; its hash and the
checks go to research/results/robustness/r3/width_copy.json.
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_r3  # noqa: E402

LOW, HIGH, NET = 3.0, 3.5, run_r3.batch.NET


def new_width(width):
    return min(HIGH, max(LOW, float(width)))


def patch(root):
    """Edge patch for lanes with an explicit width outside the range. Others keep SUMO's 3.2 m."""
    lines, changed = ["<edges>"], Counter()
    for edge in root.findall("edge"):
        lanes = [x for x in edge.findall("lane") if x.get("width") and new_width(x.get("width")) != float(x.get("width"))]
        if edge.get("function") == "internal" or not lanes:
            continue
        lines.append(f'<edge id="{edge.get("id")}">' + "".join(
            f'<lane index="{x.get("index")}" width="{new_width(x.get("width")):.2f}"/>' for x in lanes) + "</edge>")
        changed.update("widened" if float(x.get("width")) < LOW else "narrowed" for x in lanes)
    return "\n".join([*lines, "</edges>"]), changed


def structure(root):
    """Everything that must not change. Turning speeds and the waiting points inside junctions follow
    from the turn geometry, so netconvert may move them; those are counted in the record instead."""
    keep = ("from", "fromLane", "to", "toLane", "tl", "linkIndex", "dir", "state")
    return dict(
        lanes={x.get("id"): (x.get("speed"), x.get("allow"), x.get("disallow"))
               for e in root.findall("edge") if e.get("function") != "internal" for x in e.findall("lane")},
        connections=sorted(str([c.get(k) for k in keep]) for c in root.findall("connection")
                           if c.get("from")[0] != ":"),
        signals={t.get("id"): [(p.get("duration"), p.get("state")) for p in t] for t in root.findall("tlLogic")})


def main():
    before, published = ET.parse(NET).getroot(), run_r3.batch.sha(NET)
    text, changed = patch(before)
    run_r3.COPY.parent.mkdir(parents=True, exist_ok=True)
    edges = run_r3.COPY.with_name("widths.edg.xml")
    edges.write_text(text, encoding="utf-8")
    subprocess.run([run_r3.sumo_tool("netconvert"), "-s", str(NET), "-e", str(edges), "-o", str(run_r3.COPY),
                    "--lefthand", "true"], check=True, capture_output=True)
    after = ET.parse(run_r3.COPY).getroot()
    old, new = structure(before), structure(after)
    if old != new:
        raise ValueError("the copy differs in more than lane geometry: " + ", ".join(k for k in old if old[k] != new[k]))
    lengths = [{x.get("id"): float(x.get("length")) for e in r.findall("edge") for x in e.findall("lane")}
               for r in (before, after)]
    speeds = [{x.get("id"): float(x.get("speed")) for e in r.findall("edge") for x in e.findall("lane")}
              for r in (before, after)]
    turn = [abs(speeds[0][k] - speeds[1][k]) for k in speeds[0].keys() & speeds[1].keys()
            if speeds[0][k] != speeds[1][k]]
    if run_r3.batch.sha(NET) != published:
        raise ValueError("the published network changed")
    record = dict(published_sha256=published, sha256=run_r3.copy_sha(), lane_width_m=[LOW, HIGH],
                  lanes_changed=dict(changed), max_lane_length_change_m=round(
                      max(abs(lengths[0][k] - lengths[1][k]) for k in lengths[0].keys() & lengths[1].keys()), 2),
                  turning_paths_with_new_speed=len(turn), max_turning_speed_change_m_s=round(max(turn), 2),
                  internal_lanes_removed=sorted(lengths[0].keys() - lengths[1].keys()),
                  internal_lanes_added=sorted(lengths[1].keys() - lengths[0].keys()),
                  unchanged=["road lane ids", "road speeds", "permissions", "movements", "signal programs"])
    (run_r3.OUT / "width_copy.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=1))


if __name__ == "__main__":
    main()
