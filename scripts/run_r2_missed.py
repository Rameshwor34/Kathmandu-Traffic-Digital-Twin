"""R3i: the R2 regret study with vehicles missed by both detector-based controllers.

run      actuated and max-pressure on every R2 draw, repeat until it prints "complete"
analyse  regret against the published R2 arms that use no detectors
Routes come from the R2 cache (scripts/run_r2.py prepare) and are checked against the published hashes.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import run_r3  # noqa: E402
from analyse_robustness import read, text  # noqa: E402
from traffic_twin.robustness import batch, settings as st  # noqa: E402

R2, OUT = run_r3.OUT.parent / "r2", run_r3.OUT.parent / "r2_missed"
TIERS, RATES, BLIND = ("low", "medium", "high"), (10, 20), ("actuated", "max_pressure")
ARMS = ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal")
KEEP = ("tier", "pattern", "level_veh_h", "draw", "replicate", "seed", "arm", "routes_sha256", "cohort", "finished",
        "unfinished", "never_inserted", "mean_delay_s", "p95_delay_s", "teleports", "collisions",
        "signal_violations", "short_all_red")


def one(job):
    """Run with a temporary route file, then drop everything except the metrics."""
    source, miss = Path(job["source"]), job["parameters"]["miss"]
    if batch.sha(source) != job["routes_sha256"]:
        raise ValueError(f"routes differ from R2 for {job['demand']}")
    with tempfile.TemporaryDirectory() as folder:
        job = dict(job, routes=source)
        if job["family"] == "actuated":
            job["routes"] = Path(folder) / "routes.rou.xml"
            job["routes"].write_text(run_r3.with_unseen(source.read_text(encoding="utf-8"), miss, job["seed"]),
                                     encoding="utf-8", newline="\n")
        row = run_r3.altered_execute(job)
    for path in Path(job["folder"]).iterdir():
        if path.name != "metrics.json":
            os.remove(path)
    return row


def jobs_for(rate, tier):
    study = batch.load_study("r1")
    chosen = json.loads((R2.parent / "r1/selection.json").read_text(encoding="utf-8"))["families"]
    shares, code = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha())
    jobs = []
    for r in read(R2 / f"runs_{tier}.csv"):
        if r["arm"] not in BLIND:
            continue
        seed, level = int(r["seed"]), int(r["level_veh_h"])
        draw = batch.CACHE / "r2" / tier / f"{r['pattern']}_{level:05d}" / f"d{int(r['draw']):02d}"
        route = {"path": draw / f"seed_{seed}.rou.xml", "sha256": r["routes_sha256"]}
        job = batch.make_job(study, st.make(r["arm"], chosen[r["arm"]]["global"]["values"]),
                             (r["pattern"], level, seed), route, shares, code)
        name = f"{tier}/{r['pattern']}_{level}_d{r['draw']}_{r['arm']}_{seed}"
        job.update(condition="missed", source=str(route["path"]), demand=name,
                   parameters={**job["parameters"], "miss": rate / 100, "seed": seed},
                   folder=str(batch.CACHE / "r2_missed" / str(rate) / name))
        job["fingerprint"] = hashlib.sha256(json.dumps([job["fingerprint"], rate]).encode()).hexdigest()
        jobs.append((job, {k: r[k] for k in KEEP[:8]}))
    return jobs


def run(rate, tier, workers, budget):
    record = json.loads((R2.parent / "r1/equivalence.json").read_text(encoding="utf-8"))
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    pairs, started = jobs_for(rate, tier), time.monotonic()
    rows = [batch.stored(j) for j, _ in pairs]
    queue, running = iter([i for i, r in enumerate(rows) if r is None]), {}
    with ProcessPoolExecutor(workers) as pool:
        def submit():
            i = None if time.monotonic() - started > budget else next(queue, None)
            if i is not None:
                running[pool.submit(one, pairs[i][0])] = i
        for _ in range(workers):
            submit()
        while running:
            future = next(as_completed(running))
            rows[running.pop(future)] = future.result()
            submit()
    done = sum(r is not None for r in rows)
    print(f"{rate}% {tier}: {done}/{len(rows)}", flush=True)
    if done == len(rows):
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"runs_{rate}_{tier}.csv").write_text(
            text([{**head, **{k: r[k] for k in KEEP[8:]}} for r, (_, head) in zip(rows, pairs)]),
            encoding="utf-8", newline="\n")
        print("complete")


def table(tier, rate):
    """Mean delay by case, draw and arm. Rate 0 is the published R2 study."""
    cells = defaultdict(list)
    for r in read(R2 / f"runs_{tier}.csv"):
        if r["arm"] in ARMS and not (rate and r["arm"] in BLIND):
            cells[r["pattern"], int(r["level_veh_h"]), int(r["draw"]), r["arm"]].append(float(r["mean_delay_s"]))
    for r in read(OUT / f"runs_{rate}_{tier}.csv") if rate else []:
        cells[r["pattern"], int(r["level_veh_h"]), int(r["draw"]), r["arm"]].append(float(r["mean_delay_s"]))
    return tabulate(cells, f"{tier} {rate}")


def cells_to_table(rows, name):
    """The same table from one file that holds all five arms."""
    cells = defaultdict(list)
    for r in rows:
        cells[r["pattern"], int(r["level_veh_h"]), int(r["draw"]), r["arm"]].append(float(r["mean_delay_s"]))
    return tabulate(cells, name)


def tabulate(cells, name):
    if any(len(v) != 2 for v in cells.values()) or len(cells) != 9 * 32 * 5:
        raise ValueError(f"incomplete runs for {name}")
    return {c: np.array([[np.mean(cells[(*c, d, a)]) for a in ARMS] for d in range(32)])
            for c in sorted({k[:2] for k in cells})}


def regret(tables, **label):
    """Regret per case and the largest per tier. ``tables`` maps a tier to its delay table."""
    picks = np.random.default_rng(704).integers(32, size=(10000, 32))
    cases, summary = [], []
    for tier in TIERS:
        worst, leaders = dict.fromkeys(ARMS, 0.0), []
        for (pattern, level), delay in tables(tier).items():
            lost = delay - delay.min(axis=1, keepdims=True)
            mean = lost.mean(axis=0)
            gap = lost[:, 2] - lost[:, 3]
            low, high = np.percentile(gap[picks].mean(axis=1), [2.5, 97.5])
            leaders.append(ARMS[int(mean.argmin())])
            worst = {a: max(worst[a], float(v)) for a, v in zip(ARMS, mean)}
            cases.append(dict(**label, tier=tier, pattern=pattern, level_veh_h=level,
                              **{f"regret_{a}_s": round(float(v), 3) for a, v in zip(ARMS, mean)},
                              lowest_regret=leaders[-1], actuated_minus_max_pressure_s=round(float(gap.mean()), 3),
                              low_s=round(float(low), 3), high_s=round(float(high), 3)))
        summary.append(dict(**label, tier=tier, **{f"worst_{a}_s": round(v, 1) for a, v in worst.items()},
                            smallest_worst=min(worst, key=worst.get),
                            cases_actuated_lowest=leaders.count("actuated")))
    return cases, summary


def analyse(rates=(0, *RATES)):
    cases, summary = [], []
    for rate in rates:
        c, s = regret(lambda tier: table(tier, rate), missed_pct=rate)
        cases, summary = cases + c, summary + s
    return cases, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("run", "analyse"))
    parser.add_argument("--rate", type=int, choices=RATES)
    parser.add_argument("--tier", choices=TIERS)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget-s", type=float, default=1e9)
    args = parser.parse_args()
    if args.step == "run":
        run(args.rate, args.tier, args.workers, args.budget_s)
        return
    cases, summary = analyse()
    (OUT / "cases.csv").write_text(text(cases), encoding="utf-8", newline="\n")
    (OUT / "summary.csv").write_text(text(summary), encoding="utf-8", newline="\n")
    print(text(summary))


if __name__ == "__main__":
    main()
