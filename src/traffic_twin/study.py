"""S8 provenance and candidate selection, separate from the SUMO run cache."""
import csv
import hashlib
import json
import math
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import yaml

from traffic_twin.experiments.plan import load_plan

ROOT = Path(__file__).resolve().parents[2]
TUNING = ROOT / "configs/experiments/s8_tuning.yaml"
SWEEP = TUNING.with_name("s8_sweep.yaml")
SEEDS = list(range(201, 213))
LEVELS = [1000, 1500, 2000, 2500, 3000]
METRICS = ("mean_delay_s", "p95_delay_s", "mean_queue_veh", "throughput_veh_h")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_rows(plan, rows):
    expected = {(r.controller.name, r.pattern.name, r.level, r.seed) for r in plan.runs}
    routes = {}
    for row in rows:
        demand = row["pattern"], int(row["level_veh_h"]), int(row["seed"])
        key = (row["controller"], *demand)
        if key not in expected:
            raise ValueError(f"duplicate or unexpected run {key}")
        expected.remove(key)
        digest = row["routes_sha256"]
        if not digest or routes.setdefault(demand, digest) != digest:
            raise ValueError(f"unpaired routes for {demand}")
        if int(row["signal_violations"]) or int(row["short_all_red"]):
            raise ValueError(f"unsafe run {key}")
        for metric in (*METRICS, "load_growth", "teleports", "collisions", "unfinished", "never_inserted"):
            value = float(row[metric])
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"invalid {metric} for {key}")
    if expected:
        raise ValueError(f"missing {len(expected)} runs")


def results(config):
    plan = load_plan(config)
    folder = ROOT / "data/sim_out" / plan.id
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    path = folder / "runs.csv"
    if (manifest["experiment"] != plan.id or manifest["failed"]
            or manifest["runs_planned"] != len(plan.runs)
            or manifest["runs_completed"] != len(plan.runs)
            or manifest["config"]["sha256"] != sha(config)
            or manifest["corridor_sha256"] != sha(ROOT / plan.corridor)
            or manifest["runs_csv_sha256"] != sha(path)):
        raise ValueError(f"stale or incomplete results for {plan.id}")
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    validate_rows(plan, rows)
    return rows, manifest


def select(config, rows):
    if set(config["seeds"]) & set(SEEDS):
        raise ValueError("tuning and evaluation seeds overlap")
    totals = defaultdict(Decimal)
    for row in rows:
        totals[row["controller"]] += Decimal(row["mean_delay_s"])
    groups = defaultdict(list)
    for candidate in config["controllers"]:
        groups[candidate["kind"]].append(candidate)
    if set(groups) != {"fixed_time", "coordinated", "webster", "actuated", "max_pressure"}:
        raise ValueError("expected five S8 families")
    winners = []
    for family, candidates in groups.items():
        if len(candidates) != 3 or len({json.dumps(c["parameters"], sort_keys=True)
                                        for c in candidates}) != 3:
            raise ValueError(f"expected three distinct candidates for {family}")
        # Every candidate has the same number of validated runs.
        winner = min(candidates, key=lambda c: totals[c["name"]])
        winners.append({**winner, "name": family, "selected_candidate": winner["name"]})
    return {**config, "id": "s8_sweep", "controllers": winners, "seeds": SEEDS,
            "demand": {**config["demand"], "levels_veh_h": LEVELS}}


def frozen_plan():
    rows, manifest = results(TUNING)
    plan = select(yaml.safe_load(TUNING.read_text(encoding="utf-8")), rows)
    plan["tuning"] = {key: manifest[key] for key in (
        "runs_csv_sha256", "subnet_sha256", "harness_code_sha256", "sumo_version")}
    plan["tuning"]["config_sha256"] = sha(TUNING)
    return plan
