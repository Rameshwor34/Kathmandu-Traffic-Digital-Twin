"""Produce paired results using certified S8 outputs and the frozen hybrid runs."""
from collections import defaultdict
import csv
import json

import numpy as np

from dqn_study import CACHE, ROOT, SWEEP, inputs, sha

REPORT = ROOT / "research/results/dqn"
METRICS = ("mean_delay_s", "p95_delay_s", "mean_queue_veh", "throughput_veh_h")
COUNTS = ("teleports", "collisions", "unfinished", "never_inserted")


def write(name, rows):
    with (REPORT / name).open("w", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def indexed(rows):
    out = {r["demand"]: r for r in rows}
    if len(out) != len(rows):
        raise ValueError("duplicate demand")
    return out


def compare(group, policies):
    hybrid = policies["hybrid"]
    output = []
    for name, rows in policies.items():
        if rows.keys() != hybrid.keys():
            raise ValueError("unpaired cases")
        pairs = defaultdict(list)
        for demand, row in rows.items():
            if row["routes_sha256"] != hybrid[demand]["routes_sha256"]:
                raise ValueError("unpaired routes")
            pairs[demand.split("/")[-1]].append(
                hybrid[demand]["mean_delay_s"] - float(row["mean_delay_s"]))
        diffs = np.array([np.mean(v) for v in pairs.values()])
        # Keep all patterns and volumes from one seed together.
        lo = hi = ""
        if len(diffs) >= 10:
            rng = np.random.default_rng(1821)
            sample = rng.choice(diffs, size=(10000, len(diffs))).mean(axis=1)
            lo, hi = np.quantile(sample, [.025, .975]).round(3)
        means = {k: round(np.mean([float(r[k]) for r in rows.values()]), 3) for k in METRICS}
        totals = {k: sum(int(r[k]) for r in rows.values()) for k in COUNTS}
        output.append(dict(group=group, policy=name, n=len(rows), **means, **totals,
                           hybrid_minus_policy_s=round(float(diffs.mean()), 3),
                           low=lo, high=hi,
                           hybrid_wins=sum(d < 0 for values in pairs.values() for d in values)))
    return output


def main():
    plan, rows, *_ = inputs(SWEEP)
    manifest = json.loads((REPORT.parent / "s8/manifest.json").read_text())
    if sha(ROOT / "data/sim_out/s8_sweep/runs.csv") != manifest["runs_csv_sha256"]:
        raise ValueError("unpublished S8 data")
    sources = defaultdict(dict)
    for r in rows:
        key = f"{r['pattern']}_{int(r['level_veh_h']):05}/seed_{int(r['seed']):04}"
        sources[r["controller"]][key] = r
    regular, stress, ablate, off, extra = [
        indexed(json.loads((CACHE / f"{name}.json").read_text()))
        for name in ("test", "stress", "ablate", "sensitivity", "additional")]
    pilot = indexed(json.loads((REPORT / "pilot.json").read_text()))
    hybrid = {**regular, **stress, **extra}
    expected = {r.demand_id for r in plan.runs}
    if (set(hybrid) != expected or len(regular) != 72 or len(stress) != 36
            or len(extra) != 72 or set(ablate) != set(pilot) or len(pilot) != 12):
        raise ValueError("incomplete experiment")
    affected = {d for d, r in regular.items() if r["full_teleports"]}
    if set(off) != set(stress) | affected:
        raise ValueError("missing sensitivity case")
    output = []
    groups = {"pilot12": pilot, "regular72": regular, "stress36": stress, "all180": hybrid}
    for level in (1000, 1500, 2000, 2500):
        groups[str(level)] = [d for d in hybrid if f"_{level:05}/" in d]
    for group, keys in groups.items():
        policies = {k: {d: v[d] for d in keys} for k, v in {**sources, "hybrid": hybrid}.items()}
        if group == "pilot12":
            policies.update(pilot=pilot, no_network=ablate)
        output.extend(compare(group, policies))
    detail, events = [], []
    for name, data in (("hybrid", hybrid), ("no_network", ablate), ("timer_off", off)):
        for demand, row in data.items():
            if row["routes_sha256"] != hybrid[demand]["routes_sha256"]:
                raise ValueError("route mismatch")
            if name == "timer_off" and row["full_teleports"]:
                raise ValueError("unexpected teleport")
            if sum(row["reasons"].values()) != row["teleports"]:
                raise ValueError("teleport totals")
            result = dict(policy=name, demand=demand, routes_sha256=row["routes_sha256"])
            result.update({k: row[k] for k in (*METRICS, *COUNTS, "full_teleports", "load_growth")})
            result.update({"choice_"+str(k): row["choices"].get(str(k), 0) for k in (6, 12, 18)})
            result["durbar_six"] = row["greens"]["durbar_marg"].get("6", 0)
            result["durbar_total"] = sum(row["greens"]["durbar_marg"].values())
            detail.append(result)
            if name == "hybrid":
                log = CACHE / "learned" / demand / "sumo.log"
                warnings = [line for line in log.read_text().splitlines() if "Teleporting vehicle" in line]
                if len(warnings) != row["full_teleports"]:
                    raise ValueError("wrong log")
                for line in warnings:
                    events.append(dict(demand=demand, warning=line))
    validation = []
    for mode in ("6", "12", "18", "wide", "learned"):
        runs = indexed(json.loads((CACHE / f"validation_{mode}.json").read_text()))
        if len(runs) != 6 or not all(d.endswith("/seed_0102") for d in runs):
            raise ValueError("invalid validation split")
        for row in runs.values():
            keys = ("demand", "routes_sha256", "mean_delay_s", "teleports", "full_teleports",
                    "unfinished", "never_inserted", "collisions")
            validation.append(dict(mode=mode, **{k: row[k] for k in keys}))
    write("validation.csv", validation)
    write("comparison.csv", output)
    write("runs.csv", detail)
    write("events.csv", events)


if __name__ == "__main__":
    main()
