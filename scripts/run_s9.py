"""Replay S8 teleport cases and disable waiting-time teleportation at high demand."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import yaml

from run_experiments import ROOT, code_sha256, execute, sumo_version
from traffic_twin.experiments.demand import expected_movement_flow
from traffic_twin.experiments.plan import fingerprint, load_plan
from traffic_twin.experiments.subnet import find_gateways
from traffic_twin.study import SWEEP, results, sha
from traffic_twin.sumo.corridor import load_corridor, verify_corridor
from traffic_twin.sumo.net_audit import parse_sumo_net

WORK = ROOT / ".ktdt_cache/experiments/s9"
HIGH = (2500, 3000)


def cases():
    plan = load_plan(SWEEP)
    rows, manifest = results(SWEEP)
    published = json.loads((ROOT / "research/results/s8/manifest.json").read_text())
    for field in ("runs_csv_sha256", "subnet_sha256", "sumo_version", "config"):
        if published[field] != manifest[field]:
            raise ValueError(f"S8 changed: {field}")
    indexed = {(r["controller"], r["pattern"], int(r["level_veh_h"]), int(r["seed"])): r
               for r in rows}
    for mode in ("replay", "disabled"):
        variant = plan if mode == "replay" else replace(plan, time_to_teleport_s=-1.0)
        for run in plan.runs:
            row = indexed[run.controller.name, run.pattern.name, run.level, run.seed]
            required = int(row["teleports"]) > 0 if mode == "replay" else run.level in HIGH
            if required:
                yield mode, variant, run, row, manifest


def jobs():
    subnet = yaml.safe_load((ROOT / "configs/experiments/s6_subnet.yaml").read_text())
    net_path = ROOT / subnet["output"]
    net = parse_sumo_net(net_path)
    plan = load_plan(SWEEP)
    corridor = load_corridor(ROOT / plan.corridor)
    signals = [j["id"] for j in corridor["junctions"]]
    checked = verify_corridor(net, corridor)
    if checked["problems"]:
        raise ValueError(checked["problems"])
    downstream = {(link["from"], link["edges"][0]): (link["to"], link["edges"][-1])
                  for link in checked["links"]}
    gateways = find_gateways(parse_sumo_net(ROOT / subnet["parent"]), net, list(plan.gateway_weight))
    simulator = sumo_version()
    code, network = code_sha256(simulator), sha(net_path)
    shares = {}
    for mode, variant, run, row, manifest in cases():
        if network != manifest["subnet_sha256"] or simulator != manifest["sumo_version"]:
            raise ValueError("network or SUMO version changed")
        if [vars(g) for g in gateways] != manifest["gateways"]:
            raise ValueError("gateway mismatch")
        routes = WORK.parent / plan.id / "demand" / run.demand_id / "routes.rou.xml"
        if sha(routes) != row["routes_sha256"]:
            raise ValueError(f"route mismatch for {run.run_id}")
        name = run.pattern.name
        if name not in shares:
            shares[name] = expected_movement_flow(
                net_path, net, gateways, run.pattern, plan.gateway_weight, signals,
                WORK / "design" / f"{name}.rou.xml")
        folder = WORK / mode / run.run_id
        yield dict(run_id=run.run_id, net=str(net_path), routes=str(routes),
                   routes_sha256=row["routes_sha256"], kind=run.controller.kind,
                   parameters=dict(run.controller.parameters), signals=signals,
                   timing=plan.signal_timing, downstream=downstream,
                   expected_flow={s: {m: v * run.level for m, v in moves.items()}
                                  for s, moves in shares[name].items()},
                   timeline=plan.timeline, seed=run.seed, workdir=str(folder),
                   queue_reach_m=plan.queue_reach_m, time_to_teleport_s=variant.time_to_teleport_s,
                   force=not (folder / "sumo.log").is_file(),
                   fingerprint=fingerprint(variant, run, net_sha256=network, code_sha256=code))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-parallel", type=int, default=4)
    args = parser.parse_args()
    batch = list(jobs())
    with ProcessPoolExecutor(max_workers=args.max_parallel) as pool:
        for i, result in enumerate(pool.map(execute, batch), 1):
            if result["status"] != "COMPLETED":
                raise RuntimeError(result)
            if i % 25 == 0 or i == len(batch):
                print(f"{i}/{len(batch)}", flush=True)
