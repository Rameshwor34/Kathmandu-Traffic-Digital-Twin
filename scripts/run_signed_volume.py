"""Replay an original-sign panel or simulate its missing opposite signs separately."""
import argparse
import csv
import hashlib
import json
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import run_information as info

batch = info.batch
OUT = info.OUT
CACHE = batch.CACHE / "signed_volume"
TIERS = ("low", "medium", "high")
SMALL = (0, 1, 16, 17)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def tasks(tier, draws, pilot):
    study = batch.load_study("r1")
    require(batch.runner_sha() == json.loads(
        (info.r2.R1 / "equivalence.json").read_text())["runner_sha256"], "unverified runner")
    shares = batch.design_shares(study)
    params = json.loads((info.r2.R1 / "selection.json").read_text())["families"]
    webster = info.settings.make("webster", params["webster"]["global"]["values"])
    code = batch.harness_sha(), batch.runner_sha()
    volume = info.volumes(tier)
    todo = []
    for row in info.missed.read(info.r2.OUT / f"runs_{tier}.csv"):
        d = int(row["draw"])
        if d not in draws or row["arm"] != "webster_informed":
            continue
        pat, level, seed = row["pattern"], int(row["level_veh_h"]), int(row["seed"])
        folder = info.r2.CACHE / tier / f"{pat}_{level:05d}" / f"d{d:02d}"
        ready = json.loads((folder / "ready.json").read_text())
        route = {"path": folder / f"seed_{seed}.rou.xml", "sha256": row["routes_sha256"]}
        require(ready["routes"][str(seed)] == route["sha256"], "design routes")
        ratio = volume[pat, level, d]
        flow = {s: {(a, b): v * level * ratio for a, b, v in moves}
                for s, moves in ready["flows"].items()}
        original = 1 if (d + int(row["replicate"])) % 2 else -1
        sign = original if pilot else -original
        job = batch.make_job(study, webster, (pat, level, seed), route, shares, code)
        require(job["teleport"] == 300 and job["timeline"].end == 3600
                and tuple(job["timeline"].window) == (600, 2400)
                and job["setting"] == "webster_s1200_m90", "design drift")
        job["flow"] = info.forecast(flow, 30, sign)
        job["folder"] = str(CACHE / ("pilot" if pilot else "new") / tier / str(seed))
        fingerprint = (job["fingerprint"], 30, sign, batch.sha(folder / "ready.json"), ratio)
        job["fingerprint"] = hashlib.sha256(repr(fingerprint).encode()).hexdigest()
        head = {k: row[k] for k in info.missed.KEEP[:8]}
        head.update(arm="webster_forecast", miss_pct=0, volume_error_pct=30*sign)
        todo.append((job, head))
    require(len(todo) == len(draws)*18, "incomplete task list")
    return todo


def run_one(task):
    job, head = task
    require(batch.sha(Path(job["routes"])) == head["routes_sha256"], "route changed")
    row = batch.stored(job)
    if row is None:
        row = batch.execute(job)
    return {**head, **{k: row[k] for k in info.missed.KEEP[8:]}}


def export(name, rows):
    path = OUT / name
    with path.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(workers, pilot):
    require(1 <= workers <= 8, "use 1 to 8 workers")
    require(shutil.disk_usage(batch.ROOT).free > 5 * 1024**3, "less than 5 GiB free")
    if pilot:
        todo = tasks("medium", (0,), True)
        require(not any(batch.stored(j) is not None for j, _ in todo), "time only fresh pilot jobs")
    else:
        draws = SMALL
        todo = [job for tier in TIERS for job in tasks(tier, draws, False)]
    print("running", len(todo), flush=True)
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        for result in pool.map(run_one, todo):
            rows.append(result)
            if len(rows) % 18 == 0:
                print("finished", len(rows), "elapsed seconds", round(time.monotonic()-start, 2),
                      flush=True)
    elapsed = time.monotonic()-start
    if pilot:
        print("pilot seconds", elapsed, "projected full seconds", elapsed * 1728/18, flush=True)
        observed = {r["seed"]: r for r in info.missed.read(OUT / "runs_medium_32.csv")
                    if abs(int(r["volume_error_pct"])) == 30}
        require(all({k: str(v) for k, v in r.items()} == observed[r["seed"]] for r in rows),
                "pilot mismatch")
    export("signed_replay.csv" if pilot else "signed_runs.csv", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--pilot", action="store_true")
    opts = parser.parse_args()
    main(opts.workers, opts.pilot)
