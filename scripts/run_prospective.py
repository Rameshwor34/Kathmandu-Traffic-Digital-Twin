"""Fresh-schedule follow-up, planned at 93e7867. Write the decision before the audit."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import yaml

import clearance_core as core
from analyse_challenge import ARMS, CASES, CODES, choose, losses, render, rounded
from run_r2 import DEFAULT_MIX, NET, batch, dr, find_gateways, generate_demand, parse_sumo_net, write_routes
from traffic_twin.robustness import settings

OUT = core.OUT.parent / "prospective"
BASE = core.CACHE / "prospective"
NAMES = {v: k.removesuffix("_nominal") for k, v in CODES.items()}


def prepare(item):
    k, d, study, gateways, nominal, draw = item
    p, level = CASES[k]
    net = batch.network(study.plan.corridor)[0]
    pattern = dr.drawn_pattern(f"prospect_{k}_{d}", study.patterns[p], nominal, draw["od"])
    rows = []
    for r in range(2):
        seed = 180001 + 16*k + 2*d + r
        path = BASE / "routes" / f"{seed}.rou.xml"
        trips = generate_demand(net, gateways, pattern, study.plan.gateway_weight, seed=seed,
                                mix=draw["mix"], vehicles_per_hour=level*draw["volume"], duration_s=3600)
        write_routes(NET, trips, path)
        rows.append(dict(case=k, pattern=p, level=level, draw=d, replicate=r, seed=seed,
                         volume=draw["volume"], routes_sha256=batch.sha(path)))
    return rows


def tasks(pool):
    study = batch.load_study("r1")
    net = batch.network(study.plan.corridor)[0]
    gates = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    cfg = yaml.safe_load((batch.ROOT / "configs/robustness/r2.yaml").read_text())["tiers"]["high"]
    jobs = []
    for k, (p, level) in enumerate(CASES):
        nom = dr.side_shares(net, gates, study.patterns[p], study.plan.gateway_weight)
        for d, u in enumerate(dr.latin_hypercube(170301+1000*k, 1+len(nom)+len(DEFAULT_MIX), 2, 4)):
            jobs.append((k, d, study, gates, nom, dr.make_draw(u, nom, DEFAULT_MIX, cfg)))
    selected = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]
    code = batch.harness_sha(), batch.runner_sha()
    shares = batch.design_shares(study)
    items = []
    for group in pool.map(prepare, jobs):
        for row in group:
            seed = row["seed"]
            path = BASE / "routes" / f"{seed}.rou.xml"
            for i, arm in enumerate(ARMS):
                family = NAMES[arm]
                setting = settings.make(family, selected[family]["global"]["values"])
                job = batch.make_job(study, setting, (row["pattern"], row["level"], seed),
                                     dict(path=path, sha256=row["routes_sha256"]), shares, code)
                items.append((dict(row, arm=arm), job))
    return items


def simulate(task):
    meta, job, horizon = task
    folder = BASE / str(meta["seed"]) / meta["arm"]
    folder.mkdir(parents=True, exist_ok=True)
    path = Path(job["routes"])
    if batch.sha(path) != meta["routes_sha256"]:
        raise ValueError("changed route")
    cohort = {v: t for v, t, _ in core.read_routes(path) if 600 <= t < 2400}
    fingerprint = hashlib.sha256((job["fingerprint"] + batch.sha(Path(__file__)) +
                                  batch.sha(Path(core.__file__))).encode()).hexdigest()
    cache = folder / f"{horizon}.json"
    if cache.exists() and (folder / f"{horizon}.xml.gz").exists():
        stored = json.loads(cache.read_text())
        if stored["fingerprint"] == fingerprint:
            return stored["record"]
    record, trips = core.drive(job, *core.local(job), folder, horizon, cohort)
    if horizon == 7200:
        orig = core.snapshot(folder / "3600.xml.gz", cohort, 3600)
        tail = core.residuals(orig, trips)
        record["extra_s"] = round(sum(t[3] for t in tail), 3)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(fingerprint=fingerprint, record=record)))
    tmp.replace(cache)
    return record


def main(workers):
    BASE.mkdir(parents=True, exist_ok=True)
    with (BASE / "progress.log").open("w") as log, ProcessPoolExecutor(workers) as pool:
        items = tasks(pool)
        if len(items) != 720:
            raise ValueError("incomplete design")
        def batch_run(indices, end):
            tasks = [(*items[i], end) for i in indices]
            for n, (i, result) in enumerate(zip(indices, pool.map(simulate, tasks), strict=True), 1):
                if n % 20 == 0 or n == len(tasks):
                    print(end, n, len(tasks), file=log, flush=True)
                yield i, result
        first = dict(batch_run(list(range(len(items))), 3600))
        available = {i for i, r in first.items() if r["cohort"] > r["finished"]}
        seen, trace = {}, []
        while True:
            active = [seen.get(i, first[i]) for i in range(720)]
            def cube(fn):
                return np.array([fn(r) for r in active]).reshape(9, 8, 2, 5)
            q = cube(lambda r: round(1000*r["mean_delay_s"])).sum(axis=2)
            pending = cube(lambda r: r["finished"] < r["cohort"]).any(axis=2)
            a, gap = choose(q, pending)
            remaining = sorted(available - seen.keys())
            ids = {i % 5 for i in remaining}
            m = losses(q).max(axis=0)
            stop = gap < 0 or not ids
            j = None if stop else min(ids, key=lambda b: (m[b], b))
            trace.append(dict(revealed=len(seen), candidate=ARMS[a], gap_s=rounded(gap/16000),
                              action=("certify" if gap < 0 else "abstain") if stop else ARMS[j]))
            (OUT / "trace.csv").write_text(render(trace), newline="\n")
            print(trace[-1], file=log, flush=True)
            if stop:
                break
            seen.update(batch_run([i for i in remaining if i % 5 == j], 7200))
        audit = dict(batch_run(remaining, 7200))
        rows = []
        for i, (meta, _) in enumerate(items):
            r = first[i]
            last = seen.get(i, audit.get(i, r))
            rows.append(dict(meta, phase="decision" if i in seen else "audit" if i in audit else "complete",
                             **r, **{"end_"+k: last[k] for k in r}, extra_s=last.get("extra_s", 0)))
        (OUT / "runs.csv").write_text(render(rows), newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    main(parser.parse_args().workers)
