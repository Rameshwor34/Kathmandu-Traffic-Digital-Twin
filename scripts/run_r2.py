"""Run one R2 tier in resumable steps. Repeat the command until it prints "complete".

prepare  sample the draws, write routes and Webster's informed flows
run      simulate the six arms
"""
import argparse
import csv
import io
import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from traffic_twin.experiments.demand import generate_demand, write_routes  # noqa: E402
from traffic_twin.experiments.subnet import find_gateways  # noqa: E402
from traffic_twin.robustness import batch, draws as dr, settings as st  # noqa: E402
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX  # noqa: E402
from traffic_twin.sumo.net_audit import parse_sumo_net  # noqa: E402

ROOT, NET = batch.ROOT, batch.NET
OUT = ROOT / "research/results/robustness/r2"
CACHE = batch.CACHE / "r2"
R1 = ROOT / "research/results/robustness/r1"
SIDES = ("north", "south", "east", "west")


def text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def ssim(p, q):
    """Global SSIM of the 4 x 4 side matrices. It depends on the matrix layout."""
    import numpy as np
    x, y = (np.array([[v.get(f"{a}-{b}", 0.0) for b in SIDES] for a in SIDES]) for v in (p, q))
    top = max(x.max(), y.max())
    c1, c2 = (0.01 * top) ** 2, (0.03 * top) ** 2
    cov = ((x - x.mean()) * (y - y.mean())).mean()
    return float((2 * x.mean() * y.mean() + c1) * (2 * cov + c2)
                 / ((x.mean() ** 2 + y.mean() ** 2 + c1) * (x.var() + y.var() + c2)))


def cases(study, config):
    return [(p, level) for p in study.patterns for level in config["levels_veh_h"]]


def sample(study, config, gateways, tier):
    """Every draw of a tier. All tiers use the same uniforms for a case."""
    net = batch.network(study.plan.corridor)[0]
    items = []
    for number, (pattern, level) in enumerate(cases(study, config)):
        nominal = dr.side_shares(net, gateways, study.patterns[pattern], study.plan.gateway_weight)
        cube = dr.latin_hypercube(config["design_seed"] + 1000 * number, 1 + len(nominal) + len(DEFAULT_MIX))
        for d, u in enumerate(cube):
            draw = dr.make_draw(u, nominal, DEFAULT_MIX, config["tiers"][tier])
            name = f"r2_{tier}_{pattern}_{level}_d{d:02d}"
            first = config["first_seed"] + 64 * number + 2 * d
            items.append(dict(
                tier=tier, pattern=pattern, level=level, draw=d, name=name, seeds=[first, first + 1],
                nominal=nominal, folder=str(CACHE / tier / f"{pattern}_{level:05d}" / f"d{d:02d}"), **draw))
    return items


def write_draw(job):
    study, item, gateways = job
    folder = Path(item["folder"])
    if (folder / "ready.json").is_file():
        return
    net, signals, _ = batch.network(study.plan.corridor)
    pattern = dr.drawn_pattern(item["name"], study.patterns[item["pattern"]], item["nominal"], item["od"])
    weight, hashes = study.plan.gateway_weight, {}
    for seed in item["seeds"]:
        trips = generate_demand(net, gateways, pattern, weight, seed=seed, mix=item["mix"],
                                vehicles_per_hour=item["level"] * item["volume"],
                                duration_s=study.plan.timeline.end)
        write_routes(NET, trips, folder / f"seed_{seed}.rou.xml")
        (folder / f"seed_{seed}.rou.trips.xml").unlink()
        hashes[str(seed)] = batch.sha(folder / f"seed_{seed}.rou.xml")
    flows = dr.design_flows(NET, net, gateways, pattern, weight, signals, folder / "design/d.rou.xml",
                            item["mix"])
    shutil.rmtree(folder / "design")
    (folder / "ready.json").write_text(json.dumps({
        "routes": hashes, "flows": {s: [[a, b, v] for (a, b), v in m.items()] for s, m in flows.items()}}))


def jobs_for(study, items, settings, nominal_flows, code):
    plan, jobs = study.plan, []
    for item in items:
        ready = json.loads((Path(item["folder"]) / "ready.json").read_text())
        realised = {s: {(a, b): v * item["level"] * item["volume"] for a, b, v in m}
                    for s, m in ready["flows"].items()}
        planned = {s: {m: v * item["level"] for m, v in x.items()}
                   for s, x in nominal_flows[item["pattern"]].items()}
        for k, seed in enumerate(item["seeds"]):
            for arm in ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal",
                        "webster_informed"):
                family = "webster" if arm.startswith("webster") else arm
                setting = settings[family]
                cell = (item["pattern"], item["level"], seed)
                route = {"path": Path(item["folder"]) / f"seed_{seed}.rou.xml",
                         "sha256": ready["routes"][str(seed)]}
                job = batch.make_job(study, setting, cell, route, nominal_flows, code)
                if family == "webster":
                    job["flow"] = realised if arm == "webster_informed" else planned
                job["demand"] = f"{item['name']}/seed_{seed}"
                job["folder"] = str(Path(item["folder"]) / f"{arm}_{seed}")
                job["fingerprint"] = batch.hashlib.sha256(json.dumps(
                    [job["fingerprint"], arm, sorted([s, *m, v] for s, x in job["flow"].items()
                                                     for m, v in x.items()) if family == "webster" else 0]
                ).encode()).hexdigest()
                jobs.append((job, dict(tier=item["tier"], pattern=item["pattern"], level_veh_h=item["level"],
                                       draw=item["draw"], replicate=k, seed=seed, arm=arm)))
    return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("prepare", "run"))
    parser.add_argument("--tier", default="medium")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget-s", type=float, default=1e9)
    args = parser.parse_args()
    record = json.loads((R1 / "equivalence.json").read_text(encoding="utf-8"))
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    study = batch.load_study("r1")
    config = yaml.safe_load((ROOT / "configs/robustness/r2.yaml").read_text(encoding="utf-8"))
    net = batch.network(study.plan.corridor)[0]
    gateways = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    items = sample(study, config, gateways, args.tier)
    if args.step == "prepare":
        started = time.monotonic()
        todo = [i for i in items if not (Path(i["folder"]) / "ready.json").is_file()]
        with ProcessPoolExecutor(args.workers) as pool:
            for start in range(0, len(todo), args.workers * 2):
                if time.monotonic() - started > args.budget_s:
                    break
                list(pool.map(write_draw, [(study, i, gateways) for i in todo[start:start + args.workers * 2]]))
        left = sum(not (Path(i["folder"]) / "ready.json").is_file() for i in items)
        print(f"prepare: {len(items) - left}/{len(items)} draws" + ("" if left else " complete"))
        return
    chosen = json.loads((R1 / "selection.json").read_text(encoding="utf-8"))["families"]
    settings = {f: st.make(f, chosen[f]["global"]["values"]) for f in st.FAMILIES}
    pairs = jobs_for(study, items, settings, batch.design_shares(study),
                     (batch.harness_sha(), batch.runner_sha()))
    rows, errors = batch.run_batch([j for j, _ in pairs], args.workers, args.budget_s)
    for error in errors:
        print("FAILED", error, file=sys.stderr)
    done = sum(r is not None for r in rows)
    print(f"{args.tier}: {done}/{len(rows)} runs, {len(errors)} failed")
    if done < len(rows):
        return
    batch.check_pairing(rows)
    drop = {"setting", "family", "pattern", "level_veh_h", "seed", "demand"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"runs_{args.tier}.csv").write_text(text(
        [{**head, **{k: v for k, v in r.items() if k not in drop}} for r, (_, head) in zip(rows, pairs)]),
        encoding="utf-8", newline="\n")
    (OUT / f"draws_{args.tier}.csv").write_text(text([dict(
        tier=i["tier"], pattern=i["pattern"], level_veh_h=i["level"], draw=i["draw"],
        volume_ratio=round(i["volume"], 6),
        js_divergence=round(dr.jensen_shannon(list(i["od"].values()), list(i["nominal"].values())), 6),
        one_minus_ssim=round(1 - ssim(i["od"], i["nominal"]), 6),
        **{f"od_{k}": round(v, 6) for k, v in i["od"].items()},
        **{f"mix_{k}": round(v, 6) for k, v in i["mix"].items()}) for i in items]),
        encoding="utf-8", newline="\n")
    print("complete")


if __name__ == "__main__":
    main()
