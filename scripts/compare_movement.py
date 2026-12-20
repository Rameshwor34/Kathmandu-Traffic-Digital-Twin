"""Build paired summaries, event tables and lane attribution under unchanged S8 demand."""
from collections import defaultdict
import csv
import json
import re

from compare_dqn import compare, indexed
from movement_dqn import REPORT
from movement_runs import WORK, SWEEP, ROOT, inputs, route, read_routes, sha, NET


def read(name):
    return json.loads((WORK / f"{name}.json").read_text())


def save(name, rows):
    with (REPORT / name).open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summarize(groups, policies):
    out = []
    for label, keys in groups.items():
        paired = {p: {d: runs[d] for d in keys} for p, runs in policies.items()}
        out.extend(compare(label, paired))
    return out


def warnings(rows, label):
    events = []
    for row in rows:
        if not row["full_teleports"]:
            continue
        demand = row["demand"]
        paths = {v: " ".join(edges) for v, _, edges in read_routes(route(demand))}
        log = WORK / label / demand / "sumo.log"
        start = len(events)
        for text in log.read_text().splitlines():
            if "Teleporting vehicle" not in text:
                continue
            v, reason, lane, t = re.search(
                r"Teleporting vehicle '(.+?)'; waited too long \((.+?)\), lane='(.+?)', time=([\d.]+)\.$",
                text).groups()
            crossing = "546736547 1053862210 224839048#0" in paths[v]
            events.append(dict(demand=demand, vehicle=v, time_s=float(t), reason=reason,
                               lane=lane, measured=int(600 <= float(t) < 2400),
                               through_route=int(crossing)))
        if len(events)-start != row["full_teleports"] or sum(
                e["measured"] for e in events[start:]) != row["teleports"]:
            raise ValueError(demand)
    return events


def main():
    _, refs, *_ = inputs(SWEEP)
    manifest = json.loads((REPORT.parent / "s8/manifest.json").read_text())
    if (sha(ROOT / "data/sim_out/s8_sweep/runs.csv") != manifest["runs_csv_sha256"]
            or sha(NET) != manifest["subnet_sha256"]):
        raise ValueError("S8 inventory mismatch")
    policies = defaultdict(dict)
    for r in refs:
        d = f"{r['pattern']}_{int(r['level_veh_h']):05}/seed_{int(r['seed']):04}"
        policies[r["controller"]][d] = r
    with (REPORT.parent / "dqn/runs.csv").open(newline="") as stream:
        policies["previous"] = indexed([r for r in csv.DictReader(stream) if r["policy"] == "hybrid"])
    primary = read("test") + read("stress")
    policies["hybrid"] = indexed(primary)
    policies["rule"] = indexed(read("ablate"))
    expected = set(policies["actuated"])
    if len(expected) != 180 or any(set(data) != expected for data in policies.values()):
        raise ValueError("missing or extra demand")
    groups = {"all": sorted(expected)}
    for level in range(1000, 3001, 500):
        groups[str(level)] = sorted(d for d in expected if f"_{level:05}/" in d)
    summary = summarize(groups, policies)
    merged = read("merge")
    variant = defaultdict(dict)
    for r in merged:
        key = "hybrid" if r["policy"] == "movement" else r["policy"]
        if r["network"] != sha(WORK / "through.net.xml"):
            raise ValueError("wrong variant")
        if r["routes_sha256"] != policies[key][r["demand"]]["routes_sha256"]:
            raise ValueError("changed routes")
        variant[key][r["demand"]] = r
    if set(variant) != {"actuated", "max_pressure", "hybrid"} or len(merged) != 108:
        raise ValueError("incomplete merge experiment")
    summary.extend(summarize({"merge3000": groups["3000"]}, variant))
    save("comparison.csv", summary)
    save("events.csv", warnings(primary, "learned14"))
    save("runs.csv", [dict(policy=k, **r) for k in ("hybrid", "rule")
                      for r in policies[k].values()])
    save("merge.csv", merged)


if __name__ == "__main__":
    main()
