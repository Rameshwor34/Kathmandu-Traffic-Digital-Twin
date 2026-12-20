"""Reconcile high-demand variants against paired routes and raw SUMO warnings."""
from compare_dqn import indexed
from compare_movement import read, save, summarize, warnings
from movement_dqn import demands
from movement_fallback import mode_for_level
from movement_runs import SWEEP, inputs


def main():
    groups = {label: sorted(d for seed in seeds for d in demands(seed)[-3:])
              for label, seeds in (("original", range(201, 213)), ("additional", range(301, 305)))}
    keys = groups["original"] + groups["additional"]
    policies = {"hybrid": indexed([r for r in read("bounded") if "_03000/" in r["demand"]]
                                  + [r for r in read("fresh") if r["policy"] == "bounded"])}
    runs, events = [], []
    for name, log in (("fallback", "fallback14"), ("relief", "relief14"),
                      ("longer", "bounded18"), ("feeder", "feeder"),
                      ("reserve", "reserve14"), ("late", "late14"), ("split", "split12")):
        rows = read(name)
        policies[name] = indexed(rows)
        if set(policies[name]) != set(keys):
            raise ValueError(f"wrong high-demand cases for {name}")
        runs.extend({"policy": name, "extensions": 0, **r} for r in rows)
        events.extend(dict(policy=name, **r) for r in warnings(rows, log))
    summary = summarize(groups, policies)
    for row in summary:
        data = policies[row["policy"]]
        row["full_teleports"] = sum(data[d]["full_teleports"] for d in groups[row["group"]])
    # Each episode starts independently, so identical policy/route pairs can be reused.
    original = indexed(read("bounded"))
    combined = {}
    for demand, row in original.items():
        level = int(demand.split("/")[0].rsplit("_", 1)[1])
        combined[demand] = (policies["fallback"][demand]
                            if mode_for_level(level) == "fallback" else row)
    comparison = {"hybrid": combined, "bounded": original}
    for r in inputs(SWEEP)[1]:
        if r["controller"] in ("actuated", "max_pressure"):
            key = "{}_{:05}/seed_{:04}".format(r["pattern"], int(r["level_veh_h"]), int(r["seed"]))
            comparison.setdefault(r["controller"], {})[key] = r
    if any(len(rows) != 180 or rows.keys() != original.keys() for rows in comparison.values()):
        raise ValueError("incomplete scheduled comparison")
    save("scheduled.csv", summarize({"all": sorted(original)}, comparison))
    save("overload.csv", summary)
    save("overload_runs.csv", runs)
    save("overload_events.csv", events)


if __name__ == "__main__":
    main()
