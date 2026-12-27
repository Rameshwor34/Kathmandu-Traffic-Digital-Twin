"""Paired R2 extension. Run after run_r2.py prepare. Does not edit R1–R3 tables."""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_r2 as r2
import run_r2_missed as missed

from traffic_twin.robustness import batch, settings

CACHE = batch.CACHE / "information"
OUT = r2.OUT.parent / "information"


def forecast(flow, pct, sign):
    """Stress a common volume error, retaining movement shares."""
    if pct not in (0, 10, 20, 30) or sign not in (-1, 1):
        raise ValueError("invalid volume stress")
    return {
        s: {m: v * (1 + sign * pct / 100) for m, v in moves.items()}
        for s, moves in flow.items()
    }


def jobs(tier, draws):
    study = batch.load_study("r1")
    if (
        batch.runner_sha()
        != json.loads((r2.R1 / "equivalence.json").read_text())["runner_sha256"]
    ):
        raise ValueError("unverified runner")
    batch.prepare(study, [], 1)
    shares = batch.design_shares(study)
    chosen = json.loads((r2.R1 / "selection.json").read_text())["families"]
    webster = settings.make("webster", chosen["webster"]["global"]["values"])
    code = batch.harness_sha(), batch.runner_sha()
    inputs = {
        (r["pattern"], int(r["level_veh_h"]), int(r["seed"])): r
        for r in missed.read(r2.OUT / f"runs_{tier}.csv")
        if r["arm"] == "webster_informed"
    }
    tasks = []
    for rate in (30, 40, 50):
        for job, head in missed.jobs_for(rate, tier):
            if int(head["draw"]) < draws:
                tasks.append((job, dict(head, miss_pct=rate, volume_error_pct=0)))
    for cell, row in inputs.items():
        d = int(row["draw"])
        if d >= draws:
            continue
        pattern, level, seed = cell
        folder = r2.CACHE / tier / f"{pattern}_{level:05d}" / f"d{d:02d}"
        ready = json.loads((folder / "ready.json").read_text())
        if ready["routes"][str(seed)] != row["routes_sha256"]:
            raise ValueError(f"unmatched R2 routes {cell}")
        flow = {
            s: {
                (a, b): v * level * volumes(tier)[pattern, level, d]
                for a, b, v in moves
            }
            for s, moves in ready["flows"].items()
        }
        route = {
            "path": folder / f"seed_{seed}.rou.xml",
            "sha256": row["routes_sha256"],
        }
        for pct in (10, 20, 30):
            # Counterbalance over/under-forecast across paired replicates and draws.
            sign = 1 if (int(row["replicate"]) + d) % 2 else -1
            job = batch.make_job(study, webster, cell, route, shares, code)
            job["flow"] = forecast(flow, pct, sign)
            job["folder"] = str(CACHE / tier / f"forecast_{pct}_{seed}")
            fingerprint = (
                job["fingerprint"],
                pct,
                sign,
                batch.sha(folder / "ready.json"),
                volumes(tier)[pattern, level, d],
            )
            job["fingerprint"] = hashlib.sha256(repr(fingerprint).encode()).hexdigest()
            head = {k: row[k] for k in missed.KEEP[:8]}
            tasks.append(
                (
                    job,
                    dict(
                        head,
                        arm="webster_forecast",
                        miss_pct=0,
                        volume_error_pct=sign * pct,
                    ),
                )
            )
    if len(tasks) != draws * 9 * 2 * 9:
        raise ValueError("incomplete task list")
    return sorted(tasks, key=lambda t: (int(t[1]["draw"]), int(t[1]["seed"])))


@lru_cache
def volumes(tier):
    # Regenerate full precision volume from the original design.
    study = batch.load_study("r1")
    config = yaml.safe_load((batch.ROOT / "configs/robustness/r2.yaml").read_text())
    net = batch.network(study.plan.corridor)[0]
    gateways = r2.find_gateways(
        r2.parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight)
    )
    return {
        (r["pattern"], r["level"], r["draw"]): r["volume"]
        for r in r2.sample(study, config, gateways, tier)
    }


def execute(task):
    job, head = task
    path = job.get("source", job["routes"])
    if batch.sha(Path(path)) != head["routes_sha256"]:
        raise ValueError(f"bad R2 route hash {path}")
    row = batch.stored(job)
    if row is None:
        if head["miss_pct"]:
            row = missed.one(job)
        else:
            row = batch.execute(job)
    return {**head, **{k: row[k] for k in missed.KEEP[8:]}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tier", choices=missed.TIERS, required=True)
    p.add_argument("--draws", type=int, choices=range(1, 33), default=32)
    p.add_argument("--workers", type=int, default=6)
    args = p.parse_args()
    tasks = jobs(args.tier, args.draws)
    rows = []
    with ProcessPoolExecutor(args.workers) as pool:
        for row in pool.map(execute, tasks):
            rows.append(row)
            if len(rows) % 18 == 0:
                print(args.tier, len(rows), "/", len(tasks), flush=True)
    OUT.mkdir(exist_ok=True)
    (OUT / f"runs_{args.tier}_{args.draws}.csv").write_text(
        r2.text(rows), encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
