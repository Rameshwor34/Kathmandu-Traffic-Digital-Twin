"""Check an experiment's warm-up against the traffic it produces (S6).

Usage:
  python scripts/check_warmup.py --config configs/experiments/s6_pilot.yaml
      [--max-parallel N]

Run scripts/run_experiments.py first: this reuses its route files. Each demand is
simulated once from an empty network with the signal programs in the network file.
"Load" is the number of vehicles driving or waiting to enter. A demand counts as
steady when, for every seed, the mean load after the middle of the post-warm-up
period is at most 1.25 times the mean load before it. If the load keeps growing,
demand exceeds capacity: no warm-up length fixes that, and delay then depends on
how long the run lasts.

Writes data/sim_out/<id>/warmup_check.json. All demand is SYNTHETIC.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

GROWTH_LIMIT = 1.25


def load_growth(load: list[int], warmup_s: int) -> float:
    """Mean load in the second half after the warm-up, over the first half."""
    after = load[warmup_s:]
    if len(after) < 2:
        raise ValueError("the run must last longer than the warm-up")
    middle = len(after) // 2
    first = fmean(after[:middle])
    if first == 0:
        raise ValueError("no traffic after the warm-up")
    return fmean(after[middle:]) / first


def simulate(job: tuple[str, str, str, int, int]) -> list[int]:
    from traffic_twin.sumo.netconvert import _tool_environment
    from traffic_twin.sumo.smoke import find_sumo_executable

    net, routes, summary, end, seed = job
    executable = find_sumo_executable()
    subprocess.run(
        [str(executable), "--net-file", net, "--route-files", routes, "--end", str(end),
         "--seed", str(seed), "--summary-output", summary, "--no-step-log", "true",
         "--no-warnings", "true"],
        check=True, capture_output=True, env=_tool_environment(executable),
    )
    return [
        int(step.get("running", "0")) + int(step.get("waiting", "0"))
        for step in ET.parse(summary).getroot().iter("step")
    ]


def main(argv: list[str] | None = None) -> int:
    import yaml

    from traffic_twin.experiments.plan import load_plan

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True)
    parser.add_argument("--subnet", default="configs/experiments/s6_subnet.yaml")
    parser.add_argument("--max-parallel", type=int, default=2)
    args = parser.parse_args(argv)
    plan = load_plan(ROOT / args.config)
    net = ROOT / yaml.safe_load((ROOT / args.subnet).read_text(encoding="utf-8"))["output"]
    demand = ROOT / ".ktdt_cache" / "experiments" / plan.id / "demand"
    runs = {run.demand_id: run for run in plan.runs}
    jobs = []
    for demand_id, run in runs.items():
        routes = demand / demand_id / "routes.rou.xml"
        if not routes.is_file():
            print(f"missing {routes}; run scripts/run_experiments.py first", file=sys.stderr)
            return 2
        jobs.append(
            (str(net), str(routes), str(routes.with_name("summary.xml")), plan.timeline.end, run.seed)
        )
    with ProcessPoolExecutor(max_workers=args.max_parallel) as pool:
        loads = list(pool.map(simulate, jobs))
    conditions: dict[tuple[str, int], list[float]] = {}
    for run, load in zip(runs.values(), loads):
        growth = round(load_growth(load, plan.timeline.warmup_s), 3)
        conditions.setdefault((run.pattern.name, run.level), []).append(growth)
    rows = [
        {"pattern": p, "level_veh_h": level, "load_growth_by_seed": growth,
         "steady": max(growth) <= GROWTH_LIMIT}
        for (p, level), growth in conditions.items()
    ]
    report = {
        "generator": "scripts/check_warmup.py",
        "label": "simulated; SYNTHETIC demand; placeholder signal timings",
        "warmup_s": plan.timeline.warmup_s,
        "run_length_s": plan.timeline.end,
        "growth_limit": GROWTH_LIMIT,
        "conditions": rows,
    }
    output = ROOT / "data/sim_out" / plan.id / "warmup_check.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for row in rows:
        state = "steady" if row["steady"] else "NOT steady"
        print(f"{row['pattern']:12} {row['level_veh_h']:5} {state:10} {row['load_growth_by_seed']}")
    print(f"report: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
