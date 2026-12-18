"""Compare netconvert signal/junction joining on identical synthetic trips (S5).

Usage:
  python scripts/compare_tls_join.py [--osm PATH] [--output-dir DIR] [--work-dir DIR]
      [--trips N] [--seeds INT ...] [--max-parallel N]

Builds three networks from the same OSM XML and runs the same trips on each:
  separate       the M11 settings: one controller per OSM signal node
  tls_join       --tls.join: one controller per group of nearby signals
  junction_join  --tls.join --junctions.join: nearby nodes also become one junction
Trips use only edges that lie in the largest strongly connected component of all
three networks. Writes <output-dir>/tls_join_comparison.json; the networks and run
files go to <work-dir>, outside the counted data roots.

This measures how often the MODEL deadlocks under synthetic demand. It is not
evidence about real signal operation in Kathmandu. Each SUMO process needs about
2.7 GB of memory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

VARIANTS: dict[str, tuple[str, ...]] = {
    "separate": (),
    "tls_join": ("--tls.join",),
    "junction_join": ("--tls.join", "--junctions.join"),
}


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.sumo.net_audit import parse_sumo_net
    from traffic_twin.sumo.net_smoke import core_edges_by_class, run_smoke
    from traffic_twin.sumo.netconvert import run_netconvert

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--osm", default="data/derived/valley_network/pilot.policy.osm.xml")
    parser.add_argument("--output-dir", default="data/derived/s5_net_audit")
    parser.add_argument("--work-dir", default=".ktdt_cache/s5_net_audit/tls_join")
    parser.add_argument("--trips", type=int, default=1000)
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 43, 44])
    parser.add_argument("--max-parallel", type=int, default=1)
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    osm, output_dir, work_dir = map(resolve, (args.osm, args.output_dir, args.work_dir))
    if not osm.is_file():
        print(f"input not found: {osm}", file=sys.stderr)
        return 2

    nets, paths = {}, {}
    for name, extra in VARIANTS.items():
        paths[name] = work_dir / name / "valley.net.xml"
        run_netconvert(osm, paths[name], extra_args=extra)
        nets[name] = parse_sumo_net(paths[name])
        print(f"{name}: controllers={len(nets[name].tl_logics)} edges={len(nets[name].edges)}")
    cores = {name: core_edges_by_class(net) for name, net in nets.items()}
    shared = {
        vclass: sorted(set.intersection(*(set(core[vclass]) for core in cores.values())))
        for vclass in cores["separate"]
    }

    def job(task: tuple[str, int]) -> dict:
        name, seed = task
        result = run_smoke(
            paths[name], nets[name], work_dir / name / f"seed_{seed}",
            n_trips=args.trips, seed=seed, core_edges=shared,
        )
        print(f"{name} seed={seed}: {result['status']} {result.get('teleports')}", flush=True)
        return {"variant": name, "seed": seed, **result}

    tasks = [(name, seed) for seed in args.seeds for name in VARIANTS]
    with ThreadPoolExecutor(max_workers=args.max_parallel) as pool:
        runs = list(pool.map(job, tasks))

    for seed in args.seeds:
        hashes = {r.get("trips_sha256") for r in runs if r["seed"] == seed}
        if len(hashes) != 1:
            print(f"trips differ between variants for seed {seed}", file=sys.stderr)
            return 1
    report = {
        "generator": "scripts/compare_tls_join.py",
        "label": "simulated; SYNTHETIC random trips; model behaviour only",
        "osm_xml_sha256": hashlib.sha256(osm.read_bytes()).hexdigest(),
        "variants": {
            name: {
                "netconvert_extra_args": list(extra),
                "controllers": len(nets[name].tl_logics),
                "real_junctions": len(nets[name].junctions),
                "real_edges": len(nets[name].edges),
                "largest_scc_passenger_edges": len(cores[name]["passenger"]),
            }
            for name, extra in VARIANTS.items()
        },
        "shared_passenger_edges": len(shared["passenger"]),
        "runs": runs,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "tls_join_comparison.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"report: {path}")
    return 0 if all(r["status"] == "COMPLETED" for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
