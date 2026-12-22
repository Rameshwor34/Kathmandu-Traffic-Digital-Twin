"""Validate and summarize the 2x2 diagnosis of the overload fallback (offline CSV checks)."""
import argparse
import csv
import json
from collections import Counter

import numpy as np

import report_replication as base

OUT = base.OUT.parent / "diagnosis"
SEEDS, PATTERNS = base.SEEDS, base.PATTERNS
NEW_ARMS = ("bounded150", "deadline")
# policy: (margin set by the network vote, 8 or 12, rather than fixed at 10; wait in seconds that triggers priority)
DESIGN = {"bounded": (True, 60), "bounded150": (True, 150),
          "deadline": (False, 60), "fallback": (False, 150)}
METRICS = {
    "measured_starts": lambda r: int(r["teleports"]),
    "full_starts": lambda r: int(r["full_teleports"]),
    "incomplete": lambda r: int(r["unfinished"]) + int(r["never_inserted"]),
    "mean_delay_s": lambda r: float(r["mean_delay_s"]),
}
# Weights on the four policies. Each effect is averaged over the 36 cases.
EFFECTS = {
    "fixed margin, limit 60": {"deadline": 1, "bounded": -1},
    "fixed margin, limit 150": {"fallback": 1, "bounded150": -1},
    "raise limit, learned margin": {"bounded150": 1, "bounded": -1},
    "raise limit, fixed margin": {"fallback": 1, "deadline": -1},
    "interaction": {"fallback": 1, "bounded150": -1, "deadline": -1, "bounded": 1},
}


def read(name):
    with (OUT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def validate_new(runs, events):
    """Apply the replication checks to each new arm paired with the published bounded runs."""
    old = [r for r in base.read("runs.csv") if r["policy"] == "bounded"]
    old_events = [e for e in base.read("events.csv") if e["policy"] == "bounded"]
    if {r["policy"] for r in runs} != set(NEW_ARMS) or {e["policy"] for e in events} - set(NEW_ARMS):
        raise ValueError("unexpected arm")
    for arm in NEW_ARMS:
        # The base validator knows two labels, so check each arm in the second slot.
        # Text values match the published CSV rows whether these are fresh or stored.
        renamed = [{**{k: str(v) for k, v in r.items()}, "policy": "fallback"}
                   for r in runs if r["policy"] == arm]
        warned = [{**{k: str(v) for k, v in e.items()}, "policy": "fallback"}
                  for e in events if e["policy"] == arm]
        base.validate(old + renamed, old_events + warned)


def cube(runs):
    """metric -> policy -> array of seed by pattern, over all four policies."""
    index = {(r["policy"], r["demand"]): r for r in base.read("runs.csv") + list(runs)}
    return {m: {p: np.array([[get(index[p, base.demand(s, k)]) for k in PATTERNS] for s in SEEDS],
                            dtype=float) for p in DESIGN} for m, get in METRICS.items()}


def summarize(runs, events):
    validate_new(runs, events)
    data = cube(runs)
    summary, effects = [], []
    for column, group in ((slice(None), "all"), *((slice(i, i + 1), p) for i, p in enumerate(PATTERNS))):
        for policy, (margin, limit) in DESIGN.items():
            cells = {m: data[m][policy][:, column] for m in METRICS}
            summary.append(dict(
                group=group, policy=policy, margin="learned" if margin else "fixed", limit_s=limit,
                cases=cells["mean_delay_s"].size,
                measured_starts=int(cells["measured_starts"].sum()),
                affected_runs=int((cells["measured_starts"] > 0).sum()),
                full_starts=int(cells["full_starts"].sum()),
                incomplete=int(cells["incomplete"].sum()),
                mean_delay_s=round(float(cells["mean_delay_s"].mean()), 3)))
    for metric in METRICS:
        for name, weights in EFFECTS.items():
            values = sum(w * data[metric][p] for p, w in weights.items())
            mean, low, high = base.paired_interval(values)
            per_seed = values.mean(axis=1)
            # Total contrast after omitting each seed in turn.
            left_out = (per_seed.sum() - per_seed) / (len(per_seed) - 1)
            effects.append(dict(
                metric=metric, effect=name, mean=round(mean, 6), low=round(low, 6),
                high=round(high, 6), excludes_zero="yes" if low > 0 or high < 0 else "no",
                leave_one_out_low=round(float(left_out.min()), 6) + 0.0,
                leave_one_out_high=round(float(left_out.max()), 6) + 0.0))
    everything = base.read("events.csv") + list(events)
    counts = Counter((e["lane"], e["policy"]) for e in everything)
    totals = Counter(e["lane"] for e in everything)
    lanes = [dict(lane=lane, total=n, **{p: counts[lane, p] for p in DESIGN})
             for lane, n in sorted(totals.items(), key=lambda x: (-x[1], x[0]))]
    return summary, effects, lanes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="publish the validated local cache")
    args = parser.parse_args()
    if args.export:
        data = json.loads((base.ROOT / ".ktdt_cache/movement/recovery.json").read_text(encoding="utf-8"))
        runs, events = data["runs"], data["events"]
    else:
        runs, events = read("runs.csv"), read("events.csv")
    tables = {name + ".csv": base.csv_text(rows) for name, rows in
              zip(("summary", "effects", "lanes"), summarize(runs, events))}
    if args.export:
        OUT.mkdir(parents=True, exist_ok=True)
        tables.update({"runs.csv": base.csv_text(runs),
                       "events.csv": base.csv_text(events, base.EVENT_FIELDS)})
        for name, text in tables.items():
            (OUT / name).write_text(text, encoding="utf-8", newline="\n")
    else:
        for name, text in tables.items():
            if (OUT / name).read_text(encoding="utf-8") != text:
                raise ValueError(f"summary differs from published {name}")
    print(tables["summary.csv"] + tables["effects.csv"] + tables["lanes.csv"][:700])


if __name__ == "__main__":
    main()
