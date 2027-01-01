"""Recompute streaming and conflict outcomes from the released Unity traces."""
import csv
import math
from itertools import product
from pathlib import Path
from statistics import median


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def summarize(rows, expected):
    if len(rows) != expected or any(int(r["frame"]) != i for i, r in enumerate(rows)):
        raise ValueError("Missing or out-of-order frame")
    times = sorted(float(r["ms"]) for r in rows)
    if not all(math.isfinite(x) and x > 0 for x in times):
        raise ValueError("Invalid frame interval")
    slow = [r for r in rows if float(r["ms"]) > 50]
    return dict(fps=round(1000*expected/sum(times), 2),
                p50=round(median(times), 2),
                p95=round(times[math.ceil(.95*expected)-1], 2),
                p99=round(times[math.ceil(.99*expected)-1], 2),
                worst=round(times[-1], 2), over50=len(slow),
                detail_max=round(max(float(r["details"]) for r in rows), 2),
                stream_max=round(max(float(r["stream"]) for r in rows), 2))


def junctions(rows):
    cases = {}
    for row in rows:
        key = tuple(row[k] for k in ("actors", "angle", "offset", "step", "reverse", "coordinated"))
        if key in cases or any(row[k] not in ("True", "False") for k in ("coordinated", "reverse", "overlap")):
            raise ValueError("Invalid case")
        cases[key] = row["overlap"] == "True", int(row["uncleared"]), float(row["last_clear_s"])
    expected = set(product(("3", "4", "6"), ("60", "90", "120"), ("-2", "0", "2"),
                           ("0.016667", "0.033333", "0.080000"), ("False", "True"), ("False", "True")))
    if set(cases) != expected:
        raise ValueError("Incomplete crossing matrix")
    for key, (_, missing, time) in cases.items():
        if not 0 <= missing <= int(key[0]) or not 0 < time <= 21:
            raise ValueError("Invalid exposure time or missing count")
    for key, result in cases.items():
        if key[:-1]+(str(key[-1] == "False"),) not in cases:
            raise ValueError("Unpaired policy")
        if key[-1] == "True" and cases[key[:-2]+(str(key[-2] == "False"), "True")] != result:
            raise ValueError("Enumeration order changed outcome")
    changes = [round(cases[k[:-1]+("True",)][2]-v[2], 4) for k, v in cases.items()
               if k[-1] == "False" and not v[1] and not cases[k[:-1]+("True",)][1]]
    print("matched completed", len(changes), "median change", median(changes),
          "faster", sum(t < 0 for t in changes), "tied", changes.count(0),
          "slower", sum(t > 0 for t in changes), "largest increase", max(changes))
    for n, angle in product(("3", "4", "6"), ("60", "90", "120")):
        group = [(k, v) for k, v in cases.items() if k[:2] == (n, angle)]
        offsets = sorted({k[2] for k, v in group if k[-1] == "False" and v[1]})
        print(n, angle, "pairwise failures", sum(v[1] > 0 for k, v in group if k[-1] == "False"),
              "stalled offsets", offsets, "slowest coordinated", max(v[2] for k, v in group if k[-1] == "True"))
    for policy in ("False", "True"):
        runs = [v for k, v in cases.items() if k[-1] == policy]
        print("coordinated", policy, "overlaps", sum(v[0] for v in runs),
              "uncleared runs", sum(v[1] > 0 for v in runs),
              "median completed time", median(v[2] for v in runs if not v[1]))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]/"research/results/explorer/precision"
    junctions(read(root/"crowds.csv"))
    for name in ("baseline", "optimized", "ride4k-times", "endurance-times", "roadside", "streets"):
        print(name, summarize(read(root/("profile-"+name+".csv")),
                              5400 if name in ("endurance-times", "roadside", "streets") else 1800))
