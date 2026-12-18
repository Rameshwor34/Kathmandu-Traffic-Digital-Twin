"""Build the Kathmandu-specific valley SUMO network, v2 (S5b).

Usage:
  python scripts/build_valley_net_v2.py [--policy PATH] [--output-dir DIR]

Needs turn_restrictions.json from scripts/extract_turn_restrictions.py in the
output directory. The M11 network in data/derived/valley_sumonet is not touched.

  1. copy the policy OSM XML with capped speeds, closed private ways and turn
     restrictions (traffic_twin.sumo.kathmandu_net)
  2. netconvert with SUMO's OSM type map plus the Kathmandu overrides
  3. netconvert again to merge the declared micro-junctions into signals and to set
     permissions on closed ways
  4. netconvert a third time to apply the declared lane use at corridor signals
  5. refuse the result if a banned turn survives, if traffic can enter a
     closed way, if a speed exceeds the cap, if an unjoined junction moved,
     if any connection differs from the declared
     lane use, or if the S6 corridor is not drivable between its signals
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_network(net, base, osm, policy, restrictions) -> list[str]:
    """Problems that make the network unusable; empty when it is sound."""
    from traffic_twin.sumo.kathmandu_net import forbidden_turns

    problems = []
    turns = forbidden_turns(net, restrictions)
    if turns["violated"]:
        problems.append(f"banned turns still possible: {turns['violated'][:5]}")
    limit = policy.cap_kmh / 3.6 + 0.01
    fast = [e.id for e in net.edges.values() if any(lane.speed > limit for lane in e.lanes)]
    if fast:
        problems.append(f"{len(fast)} edges exceed {policy.cap_kmh:g} km/h: {fast[:5]}")
    for edge in net.edges.values():
        state = osm.way_tags.get(edge.way_id or "", {}).get("ktdt:access")
        if state is None:
            continue
        if any(edge.allows(v) for v in ("passenger", "bus", "truck", "taxi")):
            problems.append(f"general traffic can enter closed edge {edge.id}")
        if edge.allows("motorcycle") != (state == "motorcycle_only"):
            problems.append(f"wrong motorcycle permission on {edge.id} ({state})")
    moved = [
        j.id
        for j in net.junctions.values()
        if j.id in base.junctions
        and math.hypot(j.x - base.junctions[j.id].x, j.y - base.junctions[j.id].y) > 0.05
    ]
    if moved:
        problems.append(f"{len(moved)} junctions moved in the join step: {moved[:5]}")
    for join in policy.signal_joins:
        junction = net.junctions.get(join.id)
        if junction is None or join.id not in net.tl_logics:
            problems.append(f"signal join {join.id} produced no signalised junction")
            continue
        centre = base.junctions[join.nodes[0]]
        if math.hypot(junction.x - centre.x, junction.y - centre.y) > 50:
            problems.append(f"signal join {join.id} is misplaced")
    return problems


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.proj_env import isolate_proj_environment
    from traffic_twin.sumo.corridor import load_corridor, verify_corridor
    from traffic_twin.sumo.kathmandu_net import (
        forbidden_turns,
        lane_use_problems,
        load_policy,
        load_restrictions,
        prepare_osm,
        render_closures,
        render_joins,
        render_lane_use,
        render_typemap,
    )
    from traffic_twin.sumo.net_audit import parse_sumo_net, read_osm_tags
    from traffic_twin.sumo.netconvert import (
        patch_network,
        run_netconvert,
        strip_generation_header,
        sumo_home,
    )

    isolate_proj_environment()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--osm", default="data/derived/valley_network/pilot.policy.osm.xml")
    parser.add_argument("--policy", default="configs/sumo/kathmandu_net.yaml")
    parser.add_argument("--corridor", default="configs/experiments/s6_corridor.yaml")
    parser.add_argument("--output-dir", default="data/derived/valley_sumonet_v2")
    parser.add_argument("--work-dir", default=".ktdt_cache/valley_net_v2")
    args = parser.parse_args(argv)
    source, policy_path = ROOT / args.osm, ROOT / args.policy
    output_dir, work_dir = ROOT / args.output_dir, ROOT / args.work_dir
    restrictions_path = output_dir / "turn_restrictions.json"
    corridor_path = ROOT / args.corridor
    for path in (source, policy_path, restrictions_path, corridor_path):
        if not path.is_file():
            print(f"input not found: {path}", file=sys.stderr)
            return 2
    home = sumo_home()
    typemap = home / "data" / "typemap" / "osmNetconvert.typ.xml" if home else None
    if typemap is None or not typemap.is_file():
        print("SUMO's osmNetconvert.typ.xml was not found", file=sys.stderr)
        return 2
    source_sha = _sha256(source)
    document = json.loads(restrictions_path.read_text(encoding="utf-8"))
    if document["osm_xml_sha256"] != source_sha:
        print("turn_restrictions.json was made from a different OSM XML", file=sys.stderr)
        return 2

    policy = load_policy(policy_path)
    restrictions = load_restrictions(restrictions_path)
    work_dir.mkdir(parents=True, exist_ok=True)
    osm_v2 = output_dir / "valley_v2.osm.xml"
    changes = prepare_osm(source, osm_v2, policy, restrictions)
    overrides, joins = work_dir / "kathmandu.typ.xml", work_dir / "joins.nod.xml"
    overrides.write_text(render_typemap(policy), encoding="utf-8", newline="\n")
    base_path, net_path = work_dir / "unjoined.net.xml", output_dir / "valley_v2.net.xml"
    run_netconvert(osm_v2, base_path, extra_args=["--type-files", f"{typemap},{overrides}"])
    base = parse_sumo_net(base_path)
    joins.write_text(render_joins(policy, base), encoding="utf-8", newline="\n")
    tags_v2 = read_osm_tags(osm_v2)
    closures = work_dir / "closures.edg.xml"
    closure_xml, closed_edges = render_closures(base, tags_v2.way_tags)
    closures.write_text(closure_xml, encoding="utf-8", newline="\n")
    joined_path = work_dir / "joined.net.xml"
    patch_network(base_path, joined_path, node_file=joins, edge_file=closures)
    joined = parse_sumo_net(joined_path)
    lane_use = work_dir / "lane_use.con.xml"
    lane_use.write_text(render_lane_use(policy, joined), encoding="utf-8", newline="\n")
    patch_network(joined_path, net_path, connection_file=lane_use)
    strip_generation_header(net_path)

    net = parse_sumo_net(net_path)
    problems = check_network(net, base, tags_v2, policy, restrictions)
    problems += lane_use_problems(policy, joined, net)
    corridor = verify_corridor(net, load_corridor(corridor_path))
    problems += corridor["problems"]
    if problems:
        print("network rejected:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    turns = forbidden_turns(net, restrictions)
    manifest = {
        "generator": "scripts/build_valley_net_v2.py",
        "label": "derived network model; signal programs are netconvert placeholders",
        "source_osm_xml_sha256": source_sha,
        "policy_sha256": _sha256(policy_path),
        "restrictions_sha256": _sha256(restrictions_path),
        "osm_v2_sha256": _sha256(osm_v2),
        "net_sha256": _sha256(net_path),
        "changes": {**changes, "edges_closed": closed_edges},
        "turn_check": {
            "checked": turns["checked"],
            "not_locatable": turns["not_locatable"],
            "violated": len(turns["violated"]),
        },
        "corridor": corridor,
        "real_junctions": len(net.junctions),
        "real_edges": len(net.edges),
        "controllers": len(net.tl_logics),
    }
    (output_dir / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
