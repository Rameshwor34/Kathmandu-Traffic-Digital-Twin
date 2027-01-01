"""Question L: the same controllers on a second Kathmandu corridor. See open/plan.md.

tune      a small grid per controller on development seeds
confirm   R1's settings and the local settings on new seeds
lower     the same at 750, 1,000 and 1,250 veh/h, added after confirm gridlocked (not in the plan)
Build the network first: python scripts/build_s6_subnet.py --config configs/experiments/putalisadak_subnet.yaml
"""
import argparse
import json
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import run_margin as rm
from run_r2 import batch, find_gateways, generate_demand, parse_sumo_net, st, text, write_routes
from run_open import chosen_settings
from traffic_twin.experiments.demand import expected_movement_flow

OUT = rm.OUT.parent / "open"
CACHE = batch.CACHE / "second"
CORRIDOR = "configs/experiments/putalisadak_corridor.yaml"
NET = batch.ROOT / "data/derived/putalisadak_subnet/corridor.net.xml"
GRID = dict(fixed_time=[dict(cycle_s=c) for c in (70, 90, 130, 170)],
            webster=[dict(saturation_flow=s, max_cycle_s=c) for s, c in ((1200, 90), (1600, 120), (2000, 150))],
            actuated=[dict(max_green_s=g, gap_s=p) for g, p in ((60, 3), (90, 4), (180, 5))],
            max_pressure=[dict(interval_s=i) for i in (10, 20, 30)])
SEEDS = dict(tune=range(285001, 285003), confirm=range(285101, 285109), lower=range(285301, 285309))
LOWER = (750, 1000, 1250)
KEEP = (*rm.KEEP, "p95_delay_s")


def study():
    """R1's study with the corridor and the network replaced. The runner code is unchanged."""
    made = json.loads((NET.parent / "build_manifest.json").read_text())
    if made["net_sha256"] != batch.sha(NET):
        raise ValueError("the second corridor differs from its manifest")
    base = batch.load_study("r1")  # checks the first corridor before the swap
    batch.NET = NET
    batch.network.cache_clear()
    return replace(base, plan=replace(base.plan, corridor=CORRIDOR),
                   config={**base.config, "subnet_sha256": made["net_sha256"], "id": "second"})


def prepare(item):
    s, gates, name, level, seed = item
    batch.NET = NET
    path = CACHE / "demand" / f"{name}_{level}_{seed}.rou.xml"
    if not path.is_file():
        net = batch.network(CORRIDOR)[0]
        write_routes(NET, generate_demand(net, gates, s.patterns[name], s.plan.gateway_weight,
                                          vehicles_per_hour=level, duration_s=3600, seed=seed), path)
    return (name, level, seed), dict(path=path, sha256=batch.sha(path))


def one(task):
    job, head = task
    batch.NET = NET
    row = batch.stored(job) or batch.execute(job)
    for path in Path(job["folder"]).iterdir():
        if path.name != "metrics.json":
            path.unlink()
    return {**head, **{k: row[k] for k in KEEP}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("tune", "confirm", "lower"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    s = study()
    net, signals, _ = batch.network(CORRIDOR)
    gates = find_gateways(parse_sumo_net(batch.PARENT), net, list(s.plan.gateway_weight))
    print("gateways", len(gates), sorted({(g.direction, g.side) for g in gates}), flush=True)
    shares = {}
    for name, pattern in s.patterns.items():
        found = expected_movement_flow(NET, net, gates, pattern, s.plan.gateway_weight, signals,
                                       CACHE / "design" / f"{name}.rou.xml")
        shares[name] = found
    code = batch.harness_sha(), batch.runner_sha()
    used = chosen_settings()
    used["fixed_time"] = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]["fixed_time"]["global"]["values"]
    if args.step == "tune":
        plans = [(f, "grid", v) for f, options in GRID.items() for v in options]
    else:
        local = json.loads((OUT / "second_choice.json").read_text())
        plans = [(f, kind, v[f]) for f in GRID for kind, v in (("r1", used), ("local", local))]
    items = [(s, gates, p, v, seed) for p in s.patterns for v in (LOWER if args.step == "lower" else rm.LEVELS) for seed in SEEDS[args.step]]
    with ProcessPoolExecutor(args.workers) as pool:
        todo = []
        for cell, route in pool.map(prepare, items):
            for family, kind, values in plans:
                setting = st.make(family, values)
                job = batch.make_job(s, setting, cell, route, shares, code)
                job["folder"] = str(CACHE / "runs" / setting.id / f"{cell[0]}_{cell[1]}_{cell[2]}")
                todo.append((job, dict(pattern=cell[0], level_veh_h=cell[1], seed=cell[2], controller=family,
                                       tuned=kind, setting=setting.id, routes_sha256=route["sha256"])))
        # The R1 and local settings can be equal. Run each job once.
        unique = {j["folder"]: (j, h) for j, h in todo}
        found = dict(zip(unique, pool.map(one, unique.values())))
    rows = [{**found[j["folder"]], **h} for j, h in todo]
    (OUT / f"second_{args.step}.csv").write_text(text(rows), encoding="utf8", newline="\n")
    if args.step == "tune":
        cells = defaultdict(list)
        for r in rows:
            cells[r["controller"], r["setting"]].append(r["mean_delay_s"])
        best = {}
        for family, options in GRID.items():
            best[family] = min(options, key=lambda v: statistics.fmean(cells[family, st.make(family, v).id]))
        (OUT / "second_choice.json").write_text(json.dumps(best, indent=1) + "\n")
        print(best)
    print("complete", len(rows), flush=True)


if __name__ == "__main__":
    main()
