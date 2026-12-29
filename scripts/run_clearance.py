"""Replay every high-tier censored primary run. See clearance/plan.md."""
import argparse
import csv
import json

from clearance_core import OUT, export, run
from traffic_twin.robustness import batch, settings


def jobs():
    study = batch.load_study("r1")
    shares = batch.design_shares(study)
    code = batch.harness_sha(), batch.runner_sha()
    selected = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]
    with (OUT.parent / "r2/runs_high.csv").open() as f:
        for r in csv.DictReader(f):
            if r["finished"] == r["cohort"] or r["arm"] == "webster_informed":
                continue
            family = r["arm"].removesuffix("_nominal")
            setting = settings.make(family, selected[family]["global"]["values"])
            p, level, seed, d = r["pattern"], int(r["level_veh_h"]), int(r["seed"]), int(r["draw"])
            case = f"{p}_{level:05d}"
            path = batch.CACHE / "r2/high" / case / f"d{d:02d}/seed_{seed}.rou.xml"
            route = dict(path=path, sha256=r["routes_sha256"])
            job = batch.make_job(study, setting, (p, level, seed), route, shares, code)
            key = f"kt/{case}/d{d:02d}/{seed}_{family}"
            meta = {k: r[k] for k in ("pattern", "level_veh_h", "draw", "replicate", "seed",
                                      "arm", "routes_sha256")}
            yield dict(key=key, **meta), dict(job, original=r, key=key)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    rows, work = zip(*jobs())
    if len(set(row["key"] for row in rows)) != 843:
        raise ValueError("unexpected high tier")
    export("kathmandu", rows, run(work, args.workers))
