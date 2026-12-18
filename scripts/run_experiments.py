"""Run a controller experiment on the corridor subnetwork (S6).

Usage:
  python scripts/run_experiments.py --config configs/experiments/s6_pilot.yaml
      [--max-parallel N] [--force]

Every run is controller x OD pattern x demand level x seed. Controllers get
byte-identical route files. Raw files go to .ktdt_cache/experiments/<id>/ and a
finished run is reused only if its inputs, the harness code and the SUMO version
are unchanged.
The summary goes to data/sim_out/<id>/: runs.csv and manifest.json.

All demand is SYNTHETIC; results describe the model, not Kathmandu traffic.
Exit codes: 0 all runs measured, 1 some failed (listed in the manifest), 2 bad input.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

COLUMNS = (
    "controller", "pattern", "level_veh_h", "seed", "cohort", "finished", "unfinished",
    "never_inserted", "mean_delay_s", "p95_delay_s", "mean_travel_time_finished_s",
    "throughput_veh_h", "mean_queue_veh", "load_growth", "teleports", "collisions",
    "signal_violations", "short_all_red",
    "share_through_signals", "routes_sha256",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sumo_version() -> str:
    from traffic_twin.sumo.smoke import find_sumo_executable

    done = subprocess.run(
        [str(find_sumo_executable()), "--version"], capture_output=True, text=True, check=True
    )
    return done.stdout.strip().splitlines()[0]


def code_sha256(simulator: str) -> str:
    """Hash of the simulator version and the code that decide a run's result."""
    digest = hashlib.sha256(simulator.encode())
    for path in sorted((SRC / "traffic_twin" / "experiments").glob("*.py")):
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def execute(job: dict) -> dict:
    """Worker: run one job, or return its stored result when nothing changed."""
    from traffic_twin.experiments.controllers import ControllerContext, make_controller
    from traffic_twin.experiments.demand import DemandGenerationError
    from traffic_twin.experiments.runner import ExperimentError, approach_edges, run_once
    from traffic_twin.sumo.net_audit import parse_sumo_net

    result_path = Path(job["workdir"]) / "metrics.json"
    if result_path.is_file() and not job["force"]:
        stored = json.loads(result_path.read_text(encoding="utf-8"))
        if stored.get("fingerprint") == job["fingerprint"]:
            return {**stored, "reused": True}
    try:
        net = parse_sumo_net(job["net"])
        reach = float(job["parameters"].get("reach_m", job["queue_reach_m"]))
        context = ControllerContext(
            timing=job["timing"],
            programs={s: net.tl_logics[s]["phases"] for s in job["signals"]},
            approaches=approach_edges(net, job["signals"], reach),
            downstream=job["downstream"], expected_flow=job["expected_flow"],
        )
        metrics = run_once(
            net_path=job["net"], net=net, routes_path=job["routes"], timing=job["timing"],
            controller=make_controller(job["kind"], job["parameters"], context),
            signals=job["signals"], timeline=job["timeline"], seed=job["seed"],
            workdir=job["workdir"], queue_reach_m=job["queue_reach_m"],
            time_to_teleport_s=job["time_to_teleport_s"],
        )
    except (ExperimentError, DemandGenerationError, ValueError) as exc:
        return {"run_id": job["run_id"], "status": "FAILED", "error": str(exc), "reused": False}
    result = {
        "run_id": job["run_id"], "status": "COMPLETED", "fingerprint": job["fingerprint"],
        "routes_sha256": job["routes_sha256"], "metrics": metrics,
    }
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {**result, "reused": False}


def main(argv: list[str] | None = None) -> int:
    import yaml

    from traffic_twin.experiments.demand import (
        expected_movement_flow,
        generate_demand,
        read_routes,
        write_routes,
    )
    from traffic_twin.experiments.plan import PlanError, fingerprint, load_plan
    from traffic_twin.experiments.subnet import find_gateways
    from traffic_twin.sumo.corridor import load_corridor, verify_corridor
    from traffic_twin.sumo.net_audit import parse_sumo_net

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True)
    parser.add_argument("--subnet", default="configs/experiments/s6_subnet.yaml")
    parser.add_argument("--max-parallel", type=int, default=2)
    parser.add_argument("--force", action="store_true", help="rerun even unchanged runs")
    args = parser.parse_args(argv)
    try:
        plan = load_plan(ROOT / args.config)
    except (OSError, PlanError) as exc:
        print(f"bad experiment config: {exc}", file=sys.stderr)
        return 2
    subnet = yaml.safe_load((ROOT / args.subnet).read_text(encoding="utf-8"))
    net_path, parent_path = ROOT / subnet["output"], ROOT / subnet["parent"]
    manifest_path = net_path.parent / "build_manifest.json"
    for path in (net_path, parent_path, manifest_path):
        if not path.is_file():
            print(f"input not found: {path} (run scripts/build_s6_subnet.py)", file=sys.stderr)
            return 2
    built, net_sha = json.loads(manifest_path.read_text(encoding="utf-8")), _sha256(net_path)
    if (built["net_sha256"], built["parent_net_sha256"]) != (net_sha, _sha256(parent_path)):
        print("the subnetwork is out of date; run scripts/build_s6_subnet.py", file=sys.stderr)
        return 2

    net = parse_sumo_net(net_path)
    corridor = load_corridor(ROOT / plan.corridor)
    signals = [j["id"] for j in corridor["junctions"]]
    checked = verify_corridor(net, corridor)
    if checked["problems"]:
        print(f"corridor rejected: {checked['problems']}", file=sys.stderr)
        return 2
    downstream = {
        (link["from"], link["edges"][0]): (link["to"], link["edges"][-1])
        for link in checked["links"]
    }
    gateways = find_gateways(parse_sumo_net(parent_path), net, list(plan.gateway_weight))
    work, output = ROOT / ".ktdt_cache" / "experiments" / plan.id, ROOT / "data/sim_out" / plan.id

    demand: dict[str, dict] = {}
    for run in plan.runs:
        if run.demand_id in demand:
            continue
        trips = generate_demand(
            net, gateways, run.pattern, plan.gateway_weight,
            vehicles_per_hour=run.level, duration_s=plan.timeline.end, seed=run.seed,
        )
        routes = work / "demand" / run.demand_id / "routes.rou.xml"
        write_routes(net_path, trips, routes)
        through = sum(
            any(net.edges[e].to_node in signals for e in edges) for _, _, edges in read_routes(routes)
        )
        demand[run.demand_id] = {
            "routes": routes, "sha256": _sha256(routes), "through": round(through / len(trips), 4),
        }
    shares = {}
    for pattern in {run.pattern.name: run.pattern for run in plan.runs}.values():
        shares[pattern.name] = expected_movement_flow(
            net_path, net, gateways, pattern, plan.gateway_weight, signals,
            work / "design" / f"{pattern.name}.rou.xml",
        )
    print(f"{plan.id}: {len(demand)} demand files, {len(plan.runs)} runs", flush=True)

    simulator = sumo_version()
    code = code_sha256(simulator)
    jobs = []
    for run in plan.runs:
        item = demand[run.demand_id]
        jobs.append({
            "run_id": run.run_id, "net": str(net_path), "routes": str(item["routes"]),
            "routes_sha256": item["sha256"], "kind": run.controller.kind,
            "parameters": dict(run.controller.parameters), "signals": signals,
            "timing": plan.signal_timing, "downstream": downstream,
            "expected_flow": {
                s: {m: share * run.level for m, share in moves.items()}
                for s, moves in shares[run.pattern.name].items()
            },
            "timeline": plan.timeline, "seed": run.seed, "workdir": str(work / run.run_id),
            "queue_reach_m": plan.queue_reach_m, "time_to_teleport_s": plan.time_to_teleport_s,
            "force": args.force,
            "fingerprint": fingerprint(plan, run, net_sha256=net_sha, code_sha256=code),
        })
    with ProcessPoolExecutor(max_workers=args.max_parallel) as pool:
        results = []
        for result in pool.map(execute, jobs):
            results.append(result)
            if result["status"] != "COMPLETED":
                print(f"FAILED {result['run_id']}: {result['error']}", file=sys.stderr, flush=True)

    output.mkdir(parents=True, exist_ok=True)
    with (output / "runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for run, result in zip(plan.runs, results):
            if result["status"] == "COMPLETED":
                item = demand[run.demand_id]
                writer.writerow({
                    "controller": run.controller.name, "pattern": run.pattern.name,
                    "level_veh_h": run.level, "seed": run.seed, **result["metrics"],
                    "share_through_signals": item["through"], "routes_sha256": item["sha256"],
                })
    failed = [{"run_id": r["run_id"], "error": r["error"]} for r in results if r["status"] != "COMPLETED"]
    manifest = {
        "generator": "scripts/run_experiments.py",
        "label": "simulated; SYNTHETIC uncalibrated demand; model behaviour only",
        "experiment": plan.id,
        "config": {"path": args.config, "sha256": _sha256(ROOT / args.config)},
        "corridor_sha256": _sha256(ROOT / plan.corridor),
        "subnet_sha256": net_sha,
        "sumo_version": simulator,
        "harness_code_sha256": code,
        "signals": signals,
        "signal_timing": vars(plan.signal_timing),
        "gateways": [vars(g) for g in gateways],
        "runs_planned": len(plan.runs),
        "runs_completed": len(plan.runs) - len(failed),
        "failed": failed,
        "runs_csv_sha256": _sha256(output / "runs.csv"),
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    reused = sum(r["reused"] for r in results)
    print(f"completed {manifest['runs_completed']}/{len(plan.runs)} ({reused} reused): {output}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
