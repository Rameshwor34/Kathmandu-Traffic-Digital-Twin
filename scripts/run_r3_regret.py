"""R3m: the R2 regret study on the network read from satellite imagery (research/methodology/realism.md).

pack      gzip the R2 route files of one tier into a folder, to move them to another computer
run       five arms on every draw of one tier, repeat until it prints "complete"
analyse   regret per draw against the best of the five arms, beside the published R2 values
Route files are checked against the published R2 hashes before every run.
"""
import argparse
import gzip
import hashlib
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import run_r2_missed as missed  # noqa: E402
import run_r3  # noqa: E402
from analyse_robustness import read, text  # noqa: E402
from traffic_twin.robustness import batch, settings as st  # noqa: E402

R2, OUT, ARMS, TIERS = missed.R2, run_r3.OUT.parent / "r3_regret", missed.ARMS, missed.TIERS
MAX_COLLISION_SHARE = 0.001


def source(folder, tier, r):
    """Route file of one published run, from the R2 cache or from a folder written by pack."""
    name = f"{r['pattern']}_{int(r['level_veh_h']):05d}/d{int(r['draw']):02d}/seed_{r['seed']}.rou.xml"
    return folder / tier / f"{name}.gz" if folder else batch.CACHE / "r2" / tier / name


def published(tier):
    return [r for r in read(R2 / f"runs_{tier}.csv") if r["arm"] in ARMS]


def pack(tier, folder):
    for r in published(tier):
        target = source(folder, tier, r)
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(gzip.compress(source(None, tier, r).read_bytes(), 9, mtime=0))


def one(job):
    raw = Path(job["source"]).read_bytes()
    raw = gzip.decompress(raw) if job["source"].endswith(".gz") else raw
    if hashlib.sha256(raw).hexdigest() != job["routes_sha256"]:
        raise ValueError(f"routes differ from R2 for {job['demand']}")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "routes.rou.xml"
        path.write_bytes(raw)
        row = run_r3.altered_execute(dict(job, routes=path))
    for path in Path(job["folder"]).iterdir():
        if path.name != "metrics.json":
            os.remove(path)
    return row


def jobs_for(tier, folder):
    study, copy = batch.load_study("r1"), run_r3.checked_copy(run_r3.IMAGERY_COPY)
    chosen = json.loads((run_r3.OUT / run_r3.SETTINGS["imagery"]).read_text(encoding="utf-8"))
    shares, code, jobs = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha()), []
    for r in published(tier):
        family, seed, level = r["arm"].removesuffix("_nominal"), int(r["seed"]), int(r["level_veh_h"])
        path = source(folder, tier, r)
        job = batch.make_job(study, st.make(family, chosen[family]["values"]), (r["pattern"], level, seed),
                             {"path": path, "sha256": r["routes_sha256"]}, shares, code)
        name = f"{tier}/{r['pattern']}_{level}_d{r['draw']}_{r['arm']}_{seed}"
        job.update(condition="imagery", source=str(path), demand=name,
                   folder=str(batch.CACHE / "r3_regret" / name))
        job["fingerprint"] = hashlib.sha256(json.dumps([job["fingerprint"], copy]).encode()).hexdigest()
        jobs.append((job, {k: r[k] for k in missed.KEEP[:8]}))
    return jobs


def run(tier, workers, budget, folder):
    record = json.loads((R2.parent / "r1/equivalence.json").read_text(encoding="utf-8"))
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    pairs, started = jobs_for(tier, folder), time.monotonic()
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
    print(f"{tier}: {done}/{len(rows)}", flush=True)
    if done == len(rows):
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"runs_{tier}.csv").write_text(
            text([{**head, **{k: r[k] for k in missed.KEEP[8:]}} for r, (_, head) in zip(rows, pairs)]),
            encoding="utf-8", newline="\n")
        print("complete", flush=True)


def analyse():
    """Regret tables, the validity bar and the preset decision."""
    base, _ = missed.analyse((0,))
    before = {(r["tier"], r["pattern"], r["level_veh_h"]): r["lowest_regret"] for r in base}
    cases, summary = missed.regret(lambda tier: missed.cells_to_table(read(OUT / f"runs_{tier}.csv"), tier))
    for r in cases:
        r["lowest_regret_mapped_lanes"] = before[r["tier"], r["pattern"], r["level_veh_h"]]
    rows = [r for tier in TIERS for r in read(OUT / f"runs_{tier}.csv")]
    collided, unsafe = (sum(int(r[k]) > 0 for r in rows) for k in ("collisions", "signal_violations"))
    held = all(r["smallest_worst"] == "actuated" for r in summary)
    passed = unsafe == 0 and collided <= MAX_COLLISION_SHARE * len(rows)
    decision = dict(runs=len(rows), runs_with_collision=collided, runs_with_signal_violation=unsafe,
                    validity="pass" if passed else "fail",
                    actuated_stays_low_regret="not applied" if not passed else "yes" if held else "no")
    return cases, summary, decision


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("pack", "run", "analyse"))
    parser.add_argument("--tier", choices=TIERS)
    parser.add_argument("--routes", type=Path, help="folder written by pack")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget-s", type=float, default=1e9)
    args = parser.parse_args()
    if args.step == "pack":
        pack(args.tier, args.routes)
    elif args.step == "run":
        run(args.tier, args.workers, args.budget_s, args.routes)
    else:
        cases, summary, decision = analyse()
        (OUT / "cases.csv").write_text(text(cases), encoding="utf-8", newline="\n")
        (OUT / "summary.csv").write_text(text(summary), encoding="utf-8", newline="\n")
        (OUT / "decision.json").write_text(json.dumps(decision, indent=1) + "\n", encoding="utf-8")
        print(text(summary), json.dumps(decision))


if __name__ == "__main__":
    main()
