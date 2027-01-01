"""Validate and summarize paired camera samples. No field or simulation outcomes."""
import argparse
import csv
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "research/results/explorer/ride_frames.csv"


def series(path):
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def validate(rows, key):
    if [int(r["frame"]) for r in rows] != list(range(360)):
        raise ValueError("Expected all 360 ordered frames")
    values = [float(r[key]) for r in rows]
    if any(not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("Invalid frame time")
    return values


def combine(files, destination):
    runs = [validate(series(p), "ms") for p in files]
    with destination.open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["frame"] + [p.stem for p in files])
        for i, values in enumerate(zip(*runs)):
            writer.writerow([i, *values])


def describe(path):
    rows = series(path)
    for key in list(rows[0])[1:]:
        times = sorted(validate(rows, key))
        print(key, f"{1000/statistics.mean(times):.2f} fps",
              "p50/p95/p99/max ms", *(f"{times[k]:.2f}" for k in (179,341,356,359)),
              "over 50 ms", sum(t > 50 for t in times))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--combine", nargs="+", type=Path)
    parser.add_argument("--table", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.combine:
        combine(args.combine, args.table)
    describe(args.table)
