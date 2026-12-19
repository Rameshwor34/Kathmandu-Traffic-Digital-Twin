"""Validate replay warnings and report matched S9 sensitivity estimates."""
import csv
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

import numpy as np

from run_experiments import COLUMNS, code_sha256, sumo_version
from run_s9 import ROOT, WORK, cases, fingerprint, sha
from traffic_twin.experiments.demand import read_routes
from traffic_twin.study import SEEDS
from traffic_twin.study_stats import estimate

OUT = ROOT / "research/results/s9"
WARNING = re.compile(r"Teleporting vehicle '([^']+)'; waited too long \(([^)]+)\), "
                     r"lane='([^']+)', time=([\d.]+)\.")
OUTCOMES = ("mean_delay_s", "throughput_veh_h", "mean_queue_veh", "incomplete", "load_growth")


def starts(log, window):
    begin, end = window
    for line in log.splitlines():
        if "Teleporting vehicle " in line:
            match = WARNING.search(line)
            if not match:
                raise ValueError(f"unrecognized warning: {line}")
            vehicle, reason, lane, time = match.groups()
            if begin <= float(time) < end:
                yield reason, lane, int((float(time) - begin) // 600), vehicle


def wrong_lane_events(run, row, events, connections):
    wrong = [(lane, vehicle) for reason, lane, _, vehicle in events if reason == "wrong lane"]
    if not wrong:
        return
    path = WORK.parent / "s8_sweep" / "demand" / run.demand_id / "routes.rou.xml"
    if sha(path) != row["routes_sha256"]:
        raise ValueError(f"route mismatch for {run.run_id}")
    routes = {vehicle: edges for vehicle, _, edges in read_routes(path)}
    for lane, vehicle in wrong:
        edge, index = lane.rsplit("_", 1)
        route = routes[vehicle]
        if route.count(edge) != 1:
            raise ValueError(f"ambiguous movement at {edge}")
        target = route[route.index(edge) + 1]
        allowed = connections[edge][index]
        alternatives = sorted(i for i, ends in connections[edge].items() if target in ends)
        if target in allowed or not alternatives:
            raise ValueError(f"inspect movement {lane} to {target}")
        yield lane, target, " ".join(sorted(allowed)), " ".join(alternatives)


def verify(folder, run, row, expected, mode, timeline):
    data = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    if (data["status"] != "COMPLETED" or data["fingerprint"] != expected
            or data["run_id"] != run.run_id or data["routes_sha256"] != row["routes_sha256"]):
        raise ValueError(f"stale result in {folder}")
    metrics = data["metrics"]
    if mode == "replay":
        for key in COLUMNS[4:-2]:
            value = "" if metrics[key] is None else str(metrics[key])
            if value != row[key]:
                raise ValueError(f"replay differs in {key} for {run.run_id}")
    if (metrics["signal_violations"] or metrics["short_all_red"] or metrics["collisions"]
            or metrics["cohort"] != int(row["cohort"])
            or metrics["finished"] + metrics["unfinished"] + metrics["never_inserted"] != metrics["cohort"]):
        raise ValueError(f"check safety or cohort: {folder}")
    events = list(starts((folder / "sumo.log").read_text(encoding="utf-8"), timeline.window))
    if len(events) != metrics["teleports"] or (mode == "disabled" and events):
        raise ValueError(f"teleport count mismatch in {folder}")
    return metrics, events


def values(row):
    fields = dict(row, incomplete=int(row["unfinished"]) + int(row["never_inserted"]))
    result = {key: float(fields[key]) for key in OUTCOMES}
    if any(not math.isfinite(v) or v < 0 for v in result.values()):
        raise ValueError("invalid metric")
    return result


def summarize(pairs):
    indices = np.random.default_rng(901).integers(len(SEEDS), size=(10000, len(SEEDS)))
    groups = defaultdict(dict)
    for row in pairs:
        groups[row["pattern"], row["level_veh_h"], row["controller"]][row["seed"]] = row
    summary = []
    for (pattern, level, name), group in sorted(groups.items()):
        if set(group) != set(SEEDS):
            raise ValueError("incomplete seed block")
        rows = [group[s] for s in SEEDS]
        result = dict(pattern=pattern, level_veh_h=level, controller=name,
                      affected=sum(r["teleports"] > 0 for r in rows))
        for field in OUTCOMES:
            base, off = [np.array([r[prefix + field] for r in rows]) for prefix in ("base_", "off_")]
            result["base_" + field] = round(float(base.mean()), 6)
            result["off_" + field] = round(float(off.mean()), 6)
            result["delta_" + field] = round(float((off - base).mean()), 6)
            if field == "mean_delay_s":
                delta = off - base
                ci = estimate(delta, delta[indices].mean(axis=1))
                result.update(delta_low=ci["low"], delta_high=ci["high"])
            if field == "load_growth":
                result.update(base_growing=int(sum(base > 1.25)), off_growing=int(sum(off > 1.25)))
        summary.append(result)
    for row in summary:
        cell = [s for s in summary if (s["pattern"], s["level_veh_h"]) ==
                (row["pattern"], row["level_veh_h"])]
        for prefix in ("base_", "off_"):
            key = prefix + "mean_delay_s"
            row[prefix + "rank"] = 1 + sum(s[key] < row[key] for s in cell)
            wins = 0
            for omit in SEEDS:
                scores = {}
                for s in cell:
                    group = groups[s["pattern"], s["level_veh_h"], s["controller"]]
                    scores[s["controller"]] = sum(round(group[i][key]*1000) for i in SEEDS if i != omit)
                wins += scores[row["controller"]] == min(scores.values())
            row[prefix + "loo_first"] = wins
    return summary


def main():
    simulator = sumo_version()
    code = code_sha256(simulator)
    net = ROOT / "data/derived/s6_subnet/corridor.net.xml"
    network = sha(net)
    tree = ET.parse(net)
    connections = defaultdict(lambda: defaultdict(set))
    for link in tree.findall("connection"):
        connections[link.get("from")][link.get("fromLane")].add(link.get("to"))
    wrong = Counter()
    lanes = {lane.get("id"): edge.get("to", "internal") for edge in tree.findall("edge")
             for lane in edge.findall("lane")}
    counts, pairs, replays = Counter(), [], 0
    for mode, plan, run, row, source in cases():
        if simulator != source["sumo_version"] or network != source["subnet_sha256"]:
            raise ValueError("network or SUMO version changed")
        expected = fingerprint(plan, run, net_sha256=network, code_sha256=code)
        metrics, events = verify(WORK / mode / run.run_id, run, row, expected, mode, plan.timeline)
        if mode == "replay":
            replays += 1
            wrong.update(wrong_lane_events(run, row, events, connections))
            for reason, lane, period, _ in events:
                counts[run.controller.name, run.pattern.name, run.level, reason, lane,
                       lanes[lane], plan.timeline.warmup_s + 600 * period] += 1
        else:
            pair = dict(pattern=run.pattern.name, level_veh_h=run.level, controller=run.controller.name,
                        seed=run.seed, teleports=int(row["teleports"]), cohort=metrics["cohort"])
            for prefix, record in (("base_", row), ("off_", metrics)):
                pair.update({prefix + k: v for k, v in values(record).items()})
            pairs.append(pair)
    if (replays, counts.total(), len(pairs)) != (201, 1439, 360):
        raise ValueError("unexpected S8 coverage")
    keys = ("controller", "pattern", "level_veh_h", "reason", "lane", "junction", "interval_start_s")
    fields = ("lane", "planned_next_edge", "connected_edges", "alternative_lane_indices")
    tables = {"wrong_lane": [dict(zip(fields, k), starts=v) for k, v in sorted(wrong.items())],
              "events": [dict(zip(keys, k), starts=v) for k, v in sorted(counts.items())],
              "pairs": pairs, "sensitivity": summarize(pairs)}
    OUT.mkdir(parents=True, exist_ok=True)
    report = dict(label=source["label"], s8_sha256=source["runs_csv_sha256"],
                  simulator=simulator, subnet_sha256=network, harness_sha256=code,
                  replayed=replays, starts=counts.total(), disabled=len(pairs), tables={})
    for name, rows in tables.items():
        path = OUT / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        report["tables"][path.name] = sha(path)
    (OUT / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
