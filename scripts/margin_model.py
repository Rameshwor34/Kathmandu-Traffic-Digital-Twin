"""The planning-factor calculation on its own. Standard library only, no simulator."""
import csv
import json
import math
import statistics
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "research/results/robustness/margin"
GRID = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5, 3.2)
FACTORS = (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0)
TESTS = ("count_x1", "count_xm", "count_ceiling", "true_x1", "true_xm", "actuated")


def error_model():
    """Median spread over the cities for a plan timed from one earlier weekday count."""
    with (OUT / "count_errors.csv").open(encoding="utf8") as f:
        rows = [r for r in csv.DictReader(f) if r["source"] == "count"]
    return {k: statistics.median(float(r[k]) for r in rows) for k in ("common_sd", "own_sd")}


def read(name):
    with (OUT / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def curve(rows):
    """Case-balanced mean delay at every simulated factor."""
    cells = {}
    for r in rows:
        cells.setdefault((float(r["arm"][1:]), r["pattern"], r["level_veh_h"]), []).append(
            float(r["mean_delay_s"]))
    return [statistics.fmean(statistics.fmean(v) for c, v in cells.items() if c[0] == k) for k in GRID]


def expected(values, factor, sd, nodes=401):
    """Mean delay when the counted flow is truth times exp(e), e normal with mean zero. The
    delay curve is linear in log k between grid points and flat beyond both ends."""
    logs = [math.log(k) for k in GRID]
    total = weight = 0.0
    for i in range(nodes):
        z = -4 + 8 * i / (nodes - 1)
        x = math.log(factor) + sd * z
        w = math.exp(-z * z / 2)
        if x <= logs[0]:
            y = values[0]
        elif x >= logs[-1]:
            y = values[-1]
        else:
            j = next(j for j in range(1, len(logs)) if x <= logs[j])
            t = (x - logs[j - 1]) / (logs[j] - logs[j - 1])
            y = values[j - 1] * (1 - t) + values[j] * t
        total, weight = total + w * y, weight + w
    return total / weight


def choose():
    values, model = curve(read("development.csv")), error_model()
    table = [dict(factor=f, no_error_s=round(expected(values, f, 0), 3),
                  count_error_s=round(expected(values, f, model["common_sd"]), 3))
             for f in FACTORS]
    best = min(table, key=lambda r: (r["count_error_s"], r["factor"]))["factor"]
    record = dict(factor=best, model={k: round(v, 4) for k, v in model.items()},
                  curve={f"{k:g}": round(v, 3) for k, v in zip(GRID, values, strict=True)}, table=table)
    (OUT / "choice.json").write_text(json.dumps(record, indent=1) + "\n")
    return record
