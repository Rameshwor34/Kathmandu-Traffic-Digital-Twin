"""Publish second-stage results separately from the original exploratory comparison."""
import csv

from compare_dqn import indexed
from compare_movement import REPORT, read, save, summarize, warnings
from movement_runs import SWEEP, inputs
from movement_stress import choose


def main():
    _, refs, *_ = inputs(SWEEP)
    policies = {}
    for r in refs:
        key = f"{r['pattern']}_{int(r['level_veh_h']):05}/seed_{int(r['seed']):04}"
        policies.setdefault(r["controller"], {})[key] = r
    for name in ("bounded", "deadline"):
        policies["hybrid" if name == "bounded" else name] = indexed(read(name))
    with (REPORT / "runs.csv").open(newline="") as stream:
        for r in csv.DictReader(stream):
            name = "initial" if r["policy"] == "hybrid" else "rule"
            policies.setdefault(name, {})[r["demand"]] = r
    keys = sorted(policies["actuated"])
    if len(keys) != 180 or any(sorted(group) != keys for group in policies.values()):
        raise ValueError("missing S8 cases")
    groups = {"all": keys}
    for level in range(1000, 3001, 500):
        groups[str(level)] = [d for d in keys if f"_{level:05}/" in d]
    summary = summarize(groups, policies)
    fresh = read("fresh")
    confirmation = {}
    for name in ("bounded", "deadline", "actuated", "max_pressure"):
        data = indexed([r for r in fresh if r["policy"] == name])
        if len(data) != 12 or any(int(d[-4:]) not in range(301, 305) for d in data):
            raise ValueError("confirmation split")
        confirmation["hybrid" if name == "bounded" else name] = data
    summary.extend(summarize({"fresh": sorted(confirmation["hybrid"])}, confirmation))
    arterial = read("arterial")
    rule = read("arterial_rule")
    floor = choose(read("arterial_dev"))
    if any(r["floor"] != floor for r in arterial+rule):
        raise ValueError("profile mismatch")
    summary.extend(summarize({"arterial": groups["3000"]}, {
        "hybrid": indexed(arterial), "rule": indexed(rule),
        "actuated": policies["actuated"], "max_pressure": policies["max_pressure"]}))
    save("arterial.csv", [dict(policy=name, **r) for name, rows in (
        ("development", read("arterial_dev")), ("learned", arterial), ("rule", rule)) for r in rows])
    save("final.csv", summary)
    save("final_runs.csv", [dict(policy=name, **r) for name in ("bounded", "deadline")
                            for r in read(name)])
    save("fresh.csv", fresh)
    events = []
    for name in ("bounded", "deadline"):
        for label, rows in [(name + "14", read(name)), ("fresh_"+name,
                            [r for r in fresh if r["policy"] == name])]:
            events.extend(dict(policy=name, **r) for r in warnings(rows, label))
    save("final_events.csv", events)


if __name__ == "__main__":
    main()
