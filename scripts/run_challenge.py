"""Run the fixed adversarial panel at 78868ee using the same cohort and clocks."""
import argparse
import csv
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import clearance_core as core
from traffic_twin.robustness import batch, settings

OUT = core.OUT.parent / "challenge"
CONFIGS = (("P20", 300), ("A", -1), ("P30", -1), ("P20", -1))


def tasks():
    study = batch.load_study("r1")
    shares = batch.design_shares(study)
    code = batch.harness_sha(), batch.runner_sha()
    with (OUT.parent / "r2/runs_high.csv").open() as f:
        for r in csv.DictReader(f):
            if r["arm"] != "actuated":
                continue
            p, level, seed, d = r["pattern"], int(r["level_veh_h"]), int(r["seed"]), int(r["draw"])
            case = f"{p}_{level:05d}"
            path = batch.CACHE / "r2/high" / case / f"d{d:02d}/seed_{seed}.rou.xml"
            route = dict(path=path, sha256=r["routes_sha256"])
            for arm, timeout in CONFIGS:
                setting = (settings.make("actuated", dict(max_green_s=180, gap_s=5)) if arm == "A"
                           else settings.make("max_pressure", dict(interval_s=int(arm[1:]))))
                job = batch.make_job(study, setting, (p, level, seed), route, shares, code)
                key = f"challenge/{seed}/{arm}_{timeout}"
                identity = [job["fingerprint"], timeout, batch.sha(Path(__file__))]
                meta = {k: r[k] for k in ("pattern", "level_veh_h", "draw", "replicate", "seed",
                                          "routes_sha256")}
                yield (dict(key=key, arm=arm, timeout=timeout, **meta), int(r["cohort"]),
                       dict(job, timeout=timeout, key=key,
                            fingerprint=hashlib.sha256(json.dumps(identity).encode()).hexdigest()))


def run_one(task):
    row, n, job = task
    first, last, trips = core.execute(job)
    if n != first["cohort"] or n != last["cohort"] or n - first["finished"] != len(trips):
        raise ValueError("schedule mismatch")
    if any(t[1] == "unfinished" and t[2] == "outside" for t in trips):
        raise ValueError("lost trip")
    return {**row, **first, **{"end_" + k: v for k, v in last.items()},
            "extra_s": round(sum(t[3] for t in trips), 3)}


def run(workers):
    jobs = list(tasks())
    if len(jobs) != 2304 or len({j[0]["key"] for j in jobs}) != 2304:
        raise ValueError("schedule count")
    path = core.CACHE / "challenge"
    path.mkdir(parents=True, exist_ok=True)
    rows, errors = {}, {}
    with ProcessPoolExecutor(workers) as pool, (path / "progress.log").open("w") as log:
        work = {pool.submit(run_one, task): i for i, task in enumerate(jobs)}
        for i, future in enumerate(as_completed(work), 1):
            idx = work[future]
            try:
                rows[idx] = future.result()
            except Exception as exc:
                key = jobs[idx][0]["key"]
                errors[key] = repr(exc)
                print(key, repr(exc), file=log, flush=True)
            if i % 20 == 0 or i == len(jobs):
                print(i, len(errors), file=log, flush=True)
    if errors:
        raise RuntimeError(errors)
    core.write("../challenge/runs.csv", [rows[i] for i in range(len(jobs))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    run(parser.parse_args().workers)
