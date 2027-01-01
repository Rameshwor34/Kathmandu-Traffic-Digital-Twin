"""Should a signal plan assume more traffic than the count says? See margin/plan.md.

develop   simulate Webster plans built from k times the true expected flow, for a grid of k
choose    pick the planning factor for the measured count error (no simulation)
confirm   simulate the chosen factor on new schedules with errors drawn from UTD19
"""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

from run_r2 import (DEFAULT_MIX, NET, batch, dr, find_gateways, generate_demand, parse_sumo_net,
                    st, text, write_routes)

OUT = batch.ROOT / "research/results/robustness/margin"
CACHE = batch.CACHE / "margin"
LEVELS = (1500, 2000, 2500)
GRID = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5, 3.2)
FACTORS = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0)
CEILING = 100.0  # every cycle reaches its maximum, the green shares stay as counted
STAGES = {"develop": dict(blocks=2, size=4, design=270101, first=280001),
          "confirm": dict(blocks=2, size=8, design=270201, first=281001)}
KEEP = ("cohort", "finished", "unfinished", "never_inserted", "teleports", "collisions",
        "signal_violations", "short_all_red", "mean_delay_s")
TESTS = ("count_x1", "count_xm", "count_ceiling", "true_x1", "true_xm", "actuated")


def prepare(item):
    """Two schedules of one draw and the expected movement flow of that draw."""
    stage, k, d, seeds, study, gateways, nominal, draw, name, level = item
    folder = CACHE / stage / f"{k}_{d:02d}"
    ready = folder / "ready.json"
    if ready.is_file():
        return json.loads(ready.read_text())
    net, signals, _ = batch.network(study.plan.corridor)
    pattern = dr.drawn_pattern(f"margin_{stage}_{k}_{d}", study.patterns[name], nominal, draw["od"])
    weight, rows = study.plan.gateway_weight, []
    for r, seed in enumerate(seeds):
        path = folder / f"{seed}.rou.xml"
        trips = generate_demand(net, gateways, pattern, weight, seed=seed, mix=draw["mix"],
                                vehicles_per_hour=level * draw["volume"], duration_s=3600)
        write_routes(NET, trips, path)
        rows.append(dict(pattern=name, level_veh_h=level, draw=d, replicate=r, seed=seed,
                         volume=draw["volume"], routes_sha256=batch.sha(path)))
    flows = dr.design_flows(NET, net, gateways, pattern, weight, signals, folder / "design/d.rou.xml",
                            draw["mix"])
    made = dict(rows=rows, folder=str(folder),
                flow=[[s, a, b, v * level * draw["volume"]] for s, m in flows.items()
                      for (a, b), v in m.items()])
    ready.write_text(json.dumps(made))
    return made


def schedules(stage, pool):
    study = batch.load_study("r1")
    design = STAGES[stage]
    net = batch.network(study.plan.corridor)[0]
    gates = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    tier = yaml.safe_load((batch.ROOT / "configs/robustness/r2.yaml").read_text())["tiers"]["medium"]
    items = []
    n = design["blocks"] * design["size"]
    for k, (name, level) in enumerate((p, v) for p in study.patterns for v in LEVELS):
        nominal = dr.side_shares(net, gates, study.patterns[name], study.plan.gateway_weight)
        cube = dr.latin_hypercube(design["design"] + 1000 * k, 1 + len(nominal) + len(DEFAULT_MIX),
                                  design["blocks"], design["size"])
        for d, u in enumerate(cube):
            first = design["first"] + 2 * (n * k + d)
            items.append((stage, k, d, (first, first + 1), study, gates, nominal,
                          dr.make_draw(u, nominal, DEFAULT_MIX, tier), name, level))
    return study, list(pool.map(prepare, items))


def scaled(flow, factor, own=None):
    """Counted flow: the truth times a shared factor and, if given, one factor per movement."""
    out = {}
    for i, (s, a, b, v) in enumerate(flow):
        out.setdefault(s, {})[a, b] = v * factor * (own[i] if own else 1.0)
    return out


def count_error(seed, moves, model):
    """Counted over true flow, lognormal with median one and the measured spreads."""
    rng = random.Random(f"margin-error-{seed}")
    shared = math.exp(rng.gauss(0, model["common_sd"]))
    return shared, [math.exp(rng.gauss(0, model["own_sd"])) for _ in range(moves)]


def error_model():
    """Median spread over the cities for a plan timed from one earlier weekday count."""
    with (OUT / "count_errors.csv").open(encoding="utf8") as f:
        rows = [r for r in csv.DictReader(f) if r["source"] == "count"]
    return {k: statistics.median(float(r[k]) for r in rows) for k in ("common_sd", "own_sd")}


def simulate(task):
    job, head = task
    if batch.sha(Path(job["routes"])) != head["routes_sha256"]:
        raise ValueError("changed route")
    row = batch.stored(job) or batch.execute(job)
    return {**head, **{k: row[k] for k in KEEP}}


def tasks(stage, pool, chosen=None):
    study, made = schedules(stage, pool)
    shares = batch.design_shares(study)
    picks = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]
    settings = {f: st.make(f, picks[f]["global"]["values"]) for f in ("webster", "actuated")}
    code = batch.harness_sha(), batch.runner_sha(), batch.sha(Path(__file__))
    model = error_model() if chosen else None
    todo = []
    for item in made:
        flow = item["flow"]
        for row in item["rows"]:
            if chosen is None:
                plans = {f"k{k:g}": scaled(flow, k) for k in GRID}
            else:
                # One count per draw: both replicates are timed with the same wrong numbers.
                shared, own = count_error(item["rows"][0]["seed"], len(flow), model)
                plans = {"count_x1": scaled(flow, shared, own),
                         "count_xm": scaled(flow, shared * chosen, own),
                         "count_ceiling": scaled(flow, shared * CEILING, own),
                         "true_x1": scaled(flow, 1.0), "true_xm": scaled(flow, chosen),
                         "actuated": None}
            for arm, plan in plans.items():
                family = "webster" if plan else "actuated"
                cell = (row["pattern"], row["level_veh_h"], row["seed"])
                route = dict(path=Path(item["folder"]) / f"{row['seed']}.rou.xml",
                             sha256=row["routes_sha256"])
                job = batch.make_job(study, settings[family], cell, route, shares, code[:2])
                if plan:
                    job["flow"] = plan
                job["folder"] = str(Path(item["folder"]) / f"{arm}_{row['seed']}")
                key = [job["fingerprint"], code, arm,
                       sorted([s, *m, v] for s, x in plan.items() for m, v in x.items()) if plan else 0]
                job["fingerprint"] = hashlib.sha256(json.dumps(key).encode()).hexdigest()
                todo.append((job, dict(row, arm=arm)))
    return todo


def read(name):
    with (OUT / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def curve(rows):
    """Case-balanced mean delay at every simulated factor."""
    cells = {}
    for r in rows:
        cells.setdefault((float(r["arm"][1:]), r["pattern"], r["level_veh_h"]), []).append(
            float(r["mean_delay_s"]))
    return [statistics.fmean(statistics.fmean(v) for c, v in cells.items() if c[0] == k) for k in GRID]


def expected(values, factor, sd, nodes=401):
    """Mean delay when the counted flow is truth times exp(e), e normal with mean zero. The
    delay curve is linear in log k between grid points and flat beyond both ends."""
    logs = [math.log(k) for k in GRID]
    total = weight = 0.0
    for i in range(nodes):
        z = -4 + 8 * i / (nodes - 1)
        x = math.log(factor) + sd * z
        w = math.exp(-z * z / 2)
        if x <= logs[0]:
            y = values[0]
        elif x >= logs[-1]:
            y = values[-1]
        else:
            j = next(j for j in range(1, len(logs)) if x <= logs[j])
            t = (x - logs[j - 1]) / (logs[j] - logs[j - 1])
            y = values[j - 1] * (1 - t) + values[j] * t
        total, weight = total + w * y, weight + w
    return total / weight


def choose():
    values, model = curve(read("development.csv")), error_model()
    table = [dict(factor=f, no_error_s=round(expected(values, f, 0), 3),
                  count_error_s=round(expected(values, f, model["common_sd"]), 3))
             for f in FACTORS]
    best = min(table, key=lambda r: (r["count_error_s"], r["factor"]))["factor"]
    record = dict(factor=best, model={k: round(v, 4) for k, v in model.items()},
                  curve={f"{k:g}": round(v, 3) for k, v in zip(GRID, values, strict=True)}, table=table)
    (OUT / "choice.json").write_text(json.dumps(record, indent=1) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("develop", "choose", "confirm"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, help="time this many runs and write no table")
    args = parser.parse_args()
    if args.step == "choose":
        print(json.dumps(choose(), indent=1))
        return
    record = json.loads((OUT.parent / "r1/equivalence.json").read_text())
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    chosen = json.loads((OUT / "choice.json").read_text())["factor"] if args.step == "confirm" else None
    with ProcessPoolExecutor(args.workers) as pool:
        todo = tasks(args.step, pool, chosen)
        if args.limit:
            todo = todo[:: max(1, len(todo) // args.limit)]
        rows = []
        for row in pool.map(simulate, todo):
            rows.append(row)
            if len(rows) % 100 == 0:
                print(len(rows), "/", len(todo), flush=True)
    if not args.limit:
        name = "development.csv" if args.step == "develop" else "confirmation.csv"
        (OUT / name).write_text(text(rows), encoding="utf8", newline="\n")
    print("complete", len(rows), flush=True)


if __name__ == "__main__":
    main()
