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


def validate(rows, key, count=360):
    if [int(r["frame"]) for r in rows] != list(range(count)):
        raise ValueError(f"Expected all {count} ordered frames")
    values = [float(r[key]) for r in rows]
    if any(not math.isfinite(v) or v <= 0 for v in values):
        raise ValueError("Invalid frame time")
    return values


def combine(files, destination, count=360):
    if len({p.stem for p in files}) != len(files):
        raise ValueError("Use distinct run names")
    runs = [validate(series(p), "ms", count) for p in files]
    with destination.open("x", newline="", encoding="utf8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["frame"] + [p.stem for p in files])
        for i, values in enumerate(zip(*runs)):
            writer.writerow([i, *values])


def describe(path, count=360):
    rows = series(path)
    for key in list(rows[0])[1:]:
        samples = validate(rows, key, count)
        times = sorted(samples)
        print(key, f"{1000/statistics.mean(times):.2f} fps",
              "p50/p95/p99/max ms", *(f"{times[math.ceil(count*q)-1]:.2f}" for q in (.5,.95,.99,1)),
              "over 50 ms", sum(t > 50 for t in times))
        if count >= 1800:
            print("  successive 300-frame windows in fps",
                  *(f"{1000/statistics.mean(samples[i:i+300]):.2f}" for i in range(0,count,300)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--combine", nargs="+", type=Path)
    parser.add_argument("--table", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--uhd", action="store_true")
    mode.add_argument("--endurance", action="store_true")
    args = parser.parse_args()
    count = 5400 if args.endurance else 1800 if args.uhd else 360
    names = {360: OUTPUT.name, 1800: "ride_uhd.csv", 5400: "ride_endurance.csv"}
    table = args.table or OUTPUT.with_name(names[count])
    if args.combine:
        combine(args.combine, table, count)
    describe(table, count)
