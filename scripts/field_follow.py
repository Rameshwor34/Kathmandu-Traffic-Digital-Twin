"""Blank, anonymous field sheets for two one-hour observations and detector review."""

import argparse
import csv
import itertools
import json
from datetime import date, time
from pathlib import Path

from corridor_counts import CLASSES, STATIONS

HEADERS = {
    "visits": (
        "visit",
        "date",
        "junction_id",
        "start_npt",
        "observed_seconds",
        "takeovers",
        "observer_code",
    ),
    "events": (
        "visit",
        "start_offset_s",
        "end_offset_s",
        "left_censored",
        "right_censored",
        "approach_served",
    ),
    "detection": (
        "visit",
        "bin_offset_s",
        "approach",
        "class",
        "manual",
        "matched",
        "false_positive",
        "second_manual",
    ),
}


def create(folder):
    folder.mkdir(parents=True, exist_ok=False)
    for name, header in HEADERS.items():
        with (folder / (name + ".csv")).open(
            "x", newline="", encoding="utf8"
        ) as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(header)
            if name == "visits":
                for i, j in enumerate(("31151322", "313286659"), 1):
                    writer.writerow([i, "", j, "", "", "", ""])


def read(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(HEADERS[name]):
            raise ValueError("wrong columns in " + name)
        for row in reader:
            if None in row or not all(v and v.strip() == v for v in row.values()):
                raise ValueError(
                    f"missing or malformed field in {name} line {reader.line_num}"
                )
            yield row


def num(s):
    if not s.isascii() or not s.isdecimal():
        raise ValueError("expected nonnegative integer")
    return int(s)


def review(folder):
    visits = {}
    for r in read(folder, "visits"):
        v = r["visit"]
        if (
            v in visits
            or r["junction_id"] not in STATIONS
            or num(r["observed_seconds"]) != 3600
        ):
            raise ValueError(
                "need distinct visits of one full hour at corridor junctions"
            )
        if (
            date.fromisoformat(r["date"]).isoformat() != r["date"]
            or time.fromisoformat(r["start_npt"]).strftime("%H:%M") != r["start_npt"]
        ):
            raise ValueError("use YYYY-MM-DD and HH:MM")
        visits[v] = {
            "junction": r["junction_id"],
            "expected": num(r["takeovers"]),
            "events": [],
        }
    if len(visits) != 2 or len({x["junction"] for x in visits.values()}) != 2:
        raise ValueError("two distinct junctions required")
    for r in read(folder, "events"):
        lo, hi = num(r["start_offset_s"]), num(r["end_offset_s"])
        if r["visit"] not in visits or not 0 <= lo < hi <= 3600:
            raise ValueError("invalid takeover interval")
        left, right = num(r["left_censored"]), num(r["right_censored"])
        if (
            left not in (0, 1)
            or right not in (0, 1)
            or (left and lo)
            or (right and hi != 3600)
        ):
            raise ValueError("invalid censoring flags")
        visits[r["visit"]]["events"].append((lo, hi, left, right))
    for x in visits.values():
        events = sorted(x.pop("events"))
        if len(events) != x.pop("expected") or any(
            e[1] > f[0] for e, f in itertools.pairwise(events)
        ):
            raise ValueError("overlap or event count mismatch")
        x.update(
            episodes=len(events),
            observed_starts=sum(1 - left for _, _, left, _ in events),
            occupied_seconds=sum(hi - lo for lo, hi, _, _ in events),
            complete_lengths=[
                hi - lo for lo, hi, left, right in events if not left and not right
            ],
        )
    totals = {}
    seen = set()
    for r in read(folder, "detection"):
        name = r["class"]
        offset = num(r["bin_offset_s"])
        k = (r["visit"], offset, r["approach"], name)
        if (
            r["visit"] not in visits
            or offset not in range(0, 3600, 900)
            or name not in CLASSES
            or k in seen
        ):
            raise ValueError("bad or repeated detection bin")
        seen.add(k)
        truth, hits, fp, second = [
            num(r[x]) for x in ("manual", "matched", "false_positive", "second_manual")
        ]
        if (
            hits > truth
            or (truth == 0) != (second == 0)
            or abs(truth - second) * 10 > second
        ):
            raise ValueError("reconcile matched or independent counts")
        group = totals.setdefault(
            name, {"manual": 0, "hits": 0, "false_positives": 0, "bins": 0}
        )
        for key, n in zip(group, (truth, hits, fp, 1), strict=True):
            group[key] += n
    for g in totals.values():
        g["miss_rate"] = 1 - g["hits"] / g["manual"] if g["manual"] else None
    return {"visits": visits, "detection": totals}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("create", "review"))
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    if args.action == "create":
        create(args.folder)
    else:
        print(json.dumps(review(args.folder), indent=2))
