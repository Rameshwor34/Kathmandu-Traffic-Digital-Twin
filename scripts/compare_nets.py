"""Run identical synthetic trips on two or more SUMO networks (S5b).

Usage:
  python scripts/compare_nets.py --net m11=PATH --net v2=PATH [--trips N]
      [--seeds INT ...] [--max-parallel N] [--output PATH]

Trips join edges that exist in the largest strongly connected component of every
network, so each network gets the same trip file per seed. This compares MODELS
under synthetic demand; it says nothing about real traffic. Each SUMO process
needs about 2.7 GB of memory.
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


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.sumo.net_audit import parse_sumo_net
    from traffic_twin.sumo.net_smoke import core_edges_by_class, run_smoke

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--net", action="append", required=True, metavar="NAME=PATH")
    parser.add_argument("--trips", type=int, default=1000)
    parser.add_argument("--seeds", type=int, nargs="+", default=[42, 43, 44])
    parser.add_argument("--max-parallel", type=int, default=1)
    parser.add_argument("--work-dir", default=".ktdt_cache/compare_nets")
    parser.add_argument("--output", default="data/derived/s5b_net_audit/net_comparison.json")
    args = parser.parse_args(argv)

    paths = {}
    for item in args.net:
        name, _, value = item.partition("=")
        path = ROOT / value
        if not name or not path.is_file() or name in paths:
            print(f"bad --net value: {item}", file=sys.stderr)
            return 2
        paths[name] = path
    if len(paths) < 2:
        print("at least two networks are needed", file=sys.stderr)
        return 2
    nets = {name: parse_sumo_net(path) for name, path in paths.items()}
    cores = [core_edges_by_class(net) for net in nets.values()]
    shared = {v: sorted(set.intersection(*(set(c[v]) for c in cores))) for v in cores[0]}

    def job(task: tuple[str, int]) -> dict:
        name, seed = task
        result = run_smoke(
            paths[name], nets[name], ROOT / args.work_dir / name / f"seed_{seed}",
            n_trips=args.trips, seed=seed, core_edges=shared,
        )
        print(f"{name} seed={seed}: {result['status']} {result.get('teleports')}", flush=True)
        return {"net": name, "seed": seed, **result}

    with ThreadPoolExecutor(max_workers=args.max_parallel) as pool:
        runs = list(pool.map(job, [(n, s) for s in args.seeds for n in paths]))
    for seed in args.seeds:
        if len({r.get("trips_sha256") for r in runs if r["seed"] == seed}) != 1:
            print(f"trips differ between networks for seed {seed}", file=sys.stderr)
            return 1
    report = {
        "generator": "scripts/compare_nets.py",
        "label": "simulated; SYNTHETIC random trips; model behaviour only",
        "networks": {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in paths.items()},
        "shared_edges": {v: len(e) for v, e in shared.items()},
        "runs": runs,
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"report: {output}")
    return 0 if all(r["status"] == "COMPLETED" for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
