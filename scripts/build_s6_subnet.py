"""Cut the S6 corridor subnetwork out of the valley network v2 (S6).

Usage:
  python scripts/build_s6_subnet.py [--config PATH]

Refuses the result unless the corridor's signals, their programs and controlled
connections, and every kept lane equal the parent network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def main(argv: list[str] | None = None) -> int:
    import yaml

    from traffic_twin.experiments.subnet import cut_subnet, subnet_problems
    from traffic_twin.proj_env import isolate_proj_environment
    from traffic_twin.sumo.corridor import load_corridor, verify_corridor
    from traffic_twin.sumo.net_audit import parse_sumo_net

    isolate_proj_environment()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="configs/experiments/s6_subnet.yaml")
    args = parser.parse_args(argv)
    config = yaml.safe_load((ROOT / args.config).read_text(encoding="utf-8"))
    parent_path, output = ROOT / config["parent"], ROOT / config["output"]
    manifest_path = ROOT / config["parent_manifest"]
    for path in (parent_path, manifest_path):
        if not path.is_file():
            print(f"input not found: {path}", file=sys.stderr)
            return 2
    parent_sha = hashlib.sha256(parent_path.read_bytes()).hexdigest()
    if parent_sha != json.loads(manifest_path.read_text(encoding="utf-8"))["net_sha256"]:
        print(f"{parent_path} does not match its build manifest", file=sys.stderr)
        return 2

    corridor = load_corridor(ROOT / config["corridor"])
    cut_subnet(parent_path, config["bounds"], output)
    parent, subnet = parse_sumo_net(parent_path), parse_sumo_net(output)
    checked = verify_corridor(subnet, corridor)
    problems = subnet_problems(parent, subnet, [j["id"] for j in corridor["junctions"]])
    problems += checked["problems"]
    if problems:
        print("subnetwork rejected:\n  " + "\n  ".join(problems[:20]), file=sys.stderr)
        return 1
    manifest = {
        "generator": "scripts/build_s6_subnet.py",
        "label": "derived network model; signal programs are netconvert placeholders",
        "parent_net_sha256": parent_sha,
        "bounds": config["bounds"],
        "net_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "real_junctions": len(subnet.junctions),
        "real_edges": len(subnet.edges),
        "signals": sorted(subnet.tl_logics),
    }
    (output.parent / "build_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
