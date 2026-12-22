"""Validate and summarize the frozen fallback replication, including offline CSV checks."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from statistics import fmean

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research/results/movement/replication"
SEEDS = range(401, 413)
PATTERNS = ("balanced", "north_south", "to_centre")
POLICIES = ("bounded", "fallback")
EVENT_FIELDS = ("policy", "demand", "vehicle", "time_s", "reason", "lane", "measured", "through_route")


def demand(seed, pattern):
    return f"{pattern}_03000/seed_{seed:04}"


def validate(runs, events):
    expected = {(policy, demand(s, p)) for s in SEEDS for p in PATTERNS for policy in POLICIES}
    indexed = {(r["policy"], r["demand"]): r for r in runs}
    if set(indexed) != expected or len(indexed) != len(runs):
        raise ValueError("expected exactly one run per policy and demand")
    seen, full, measured = set(), Counter(), Counter()
    for event in events:
        key = (event["policy"], event["demand"])
        t = float(event["time_s"])
        record = (key, event["vehicle"], t)
        if key not in expected or record in seen or not 0 <= t < 3600:
            raise ValueError(f"unknown, duplicate or out-of-run warning {record}")
        seen.add(record)
        within = 600 <= t < 2400
        if int(event["measured"]) != int(within):
            raise ValueError(f"incorrect measurement flag {record}")
        full[key] += 1
        measured[key] += int(within)
    hashes = set()
    for key, row in indexed.items():
        if (int(row["teleports"]), int(row["full_teleports"])) != (measured[key], full[key]):
            raise ValueError(f"unreconciled warnings {key}")
        counts = [int(row[k]) for k in ("finished", "unfinished", "never_inserted")]
        if min(counts) < 0 or sum(counts) != int(row["cohort"]) or not sum(counts):
            raise ValueError(f"invalid cohort {key}")
        if not math.isfinite(float(row["mean_delay_s"])) or float(row["mean_delay_s"]) < 0:
            raise ValueError(f"invalid delay {key}")
        paired = indexed["bounded", key[1]]
        digest = row["routes_sha256"]
        if (not re.fullmatch("[0-9a-f]{64}", digest) or digest != paired["routes_sha256"]
                or row["cohort"] != paired["cohort"]):
            raise ValueError(f"unpaired routes or cohort {key}")
        hashes.add(digest)
    if len(hashes) != len(SEEDS) * len(PATTERNS):
        raise ValueError("a route file was reused across distinct cases")
    return indexed


def paired_interval(differences):
    # Input axes are seed, then pattern. Never split a seed across bootstrap samples.
    by_seed = np.mean(differences, axis=1)
    samples = np.random.default_rng(1821).choice(by_seed, (10000, len(by_seed))).mean(axis=1)
    lo, hi = np.quantile(samples, [.025, .975])
    return float(by_seed.mean()), float(lo), float(hi)


def summarize(runs, events):
    indexed = validate(runs, events)
    summaries, contrasts = [], []
    for group in ("all", *PATTERNS):
        patterns = PATTERNS if group == "all" else (group,)
        cases = [demand(seed, pattern) for seed in SEEDS for pattern in patterns]
        for policy in POLICIES:
            rows = [indexed[policy, d] for d in cases]
            summaries.append(dict(
                group=group, policy=policy, cases=len(rows),
                measured_starts=sum(int(r["teleports"]) for r in rows),
                affected_runs=sum(int(r["teleports"]) > 0 for r in rows),
                full_starts=sum(int(r["full_teleports"]) for r in rows),
                incomplete=sum(int(r["unfinished"]) + int(r["never_inserted"]) for r in rows),
                collisions=sum(int(r["collisions"]) for r in rows),
                mean_delay_s=round(sum(float(r["mean_delay_s"]) for r in rows) / len(rows), 3),
            ))
        for metric in ("teleports", "mean_delay_s"):
            diff = np.array([float(indexed["fallback", d][metric]) - float(indexed["bounded", d][metric])
                             for d in cases]).reshape(len(SEEDS), len(patterns))
            delta, lo, hi = paired_interval(diff)
            primary = group == "all" and metric == "teleports"
            contrasts.append(dict(
                group=group, metric=metric, fallback_minus_bounded=round(delta, 6),
                low=round(lo, 6), high=round(hi, 6), lower=int((diff < 0).sum()),
                tied=int((diff == 0).sum()), higher=int((diff > 0).sum()),
                reduction_supported=("yes" if hi < 0 else "no") if primary else "",
            ))
    return summaries, contrasts


def csv_text(rows, fields=None):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def read(name):
    with (OUT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def audit_cache(runs, events):
    """Cross-check local SUMO outputs independently of the simulation runner."""
    cache = ROOT / ".ktdt_cache/movement"
    for row in runs:
        policy, case = row["policy"], row["demand"]
        directory = cache / ("replication_" + policy) / case
        route = cache / "demand" / case / "routes.rou.xml"
        if hashlib.sha256(route.read_bytes()).hexdigest() != row["routes_sha256"]:
            raise ValueError(f"changed routes for {case}")
        departures = {v.attrib["id"]: float(v.attrib["depart"])
                      for v in ET.parse(route).iter("vehicle")}
        trip_file = directory / "tripinfo.xml"
        with trip_file.open(encoding="utf-8") as stream:
            header = stream.read(8192)
        settings = {
            "seed": str(int(case[-4:])), "end": "3600", "time-to-teleport": "300",
            "tripinfo-output.write-unfinished": "true",
        }
        if ("libsumo 1.29.0" not in header or any(
                f'<{tag} value="{value}"' not in header for tag, value in settings.items())):
            raise ValueError(f"simulation settings differ for {policy} {case}")
        trips = [v.attrib for v in ET.parse(trip_file).iter("tripinfo")]
        by_id = {v["id"]: v for v in trips}
        if len(trips) != len(by_id) or not by_id.keys() <= departures.keys():
            raise ValueError(f"duplicate or unknown trip IDs for {policy} {case}")
        completion, delays = Counter(), []
        for vehicle, depart in departures.items():
            if not 600 <= depart < 2400:
                continue
            if vehicle not in by_id:
                completion["never_inserted"] += 1
                delays.append(3600 - depart)
            else:
                trip = by_id[vehicle]
                completion["finished" if float(trip["arrival"]) >= 0 else "unfinished"] += 1
                delays.append(float(trip["timeLoss"]) + float(trip["departDelay"]))
        if (round(fmean(delays), 3) != float(row["mean_delay_s"])
                or any(completion[k] != int(row[k]) for k in ("finished", "unfinished", "never_inserted"))):
            raise ValueError(f"trip metrics differ for {policy} {case}")
        log = (directory / "sumo.log").read_text(encoding="utf-8")
        starts = [line for line in log.splitlines() if "Teleporting vehicle" in line]
        expected = [
            f"Warning: Teleporting vehicle '{e['vehicle']}'; waited too long ({e['reason']}), "
            f"lane='{e['lane']}', time={float(e['time_s']):.2f}."
            for e in events if (e["policy"], e["demand"]) == (policy, case)
        ]
        if Counter(starts) != Counter(expected):
            raise ValueError(f"warnings differ for {policy} {case}")


def plot_pairs(runs):
    """Show seed-to-seed variation without aggregating away ties."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    index = {(r["policy"], r["demand"]): r for r in runs}
    fig, axes = plt.subplots(1, 2, figsize=(10, 6.2))
    fig.subplots_adjust(top=.76, bottom=.16, left=.09, right=.94, wspace=.26)
    ink, teal, rust = "#192f44", "#006f70", "#ab401e"
    fig.text(.045, .92, "How the fallback changed each seed’s results",
             fontsize=17, weight="bold", color=ink)
    fig.text(.045, .865, "Fallback minus bounded DQN    /    Three demand patterns per seed    /    3,000 vehicles per hour",
             fontsize=10, color=ink)
    for ax, metric, title in zip(axes, ("teleports", "mean_delay_s"),
                                 ("Measured teleport starts · total", "Mean delay · seconds")):
        for seed in SEEDS:
            differences = [float(index["fallback", demand(seed, p)][metric])
                           - float(index["bounded", demand(seed, p)][metric]) for p in PATTERNS]
            value = sum(differences) if metric == "teleports" else fmean(differences)
            color = teal if value < 0 else rust if value > 0 else ink
            ax.barh(seed, value, height=.48, color=color)
            if value == 0:
                ax.scatter(0, seed, color=ink, s=15, zorder=3)
            label = ("0" if not value else f"{value:+.0f}" if metric == "teleports" else f"{value:+.1f}")
            ax.annotate(label, (value, seed), xytext=(-6 if value < 0 else 6, 0),
                        textcoords="offset points", va="center", ha="right" if value < 0 else "left",
                        color=color, fontsize=9)
        ax.set_title(title, loc="left", color=ink, weight="bold", fontsize=11, pad=12)
        ax.set_yticks(list(SEEDS))
        ax.set_ylim(412.6, 400.4)
        ax.axvline(0, color=ink, lw=.8)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e7ebef")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, colors=ink, labelsize=9)
        limit = max(abs(x) for x in ax.get_xlim()) * 1.22
        ax.set_xlim(-limit, limit)
    fig.text(.045, .045, "Negative values favor the fallback. Positive values favor bounded DQN. Synthetic SUMO demand.",
             color=ink, fontsize=10)
    fig.savefig(OUT / "paired.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="publish validated local cache to study CSVs")
    parser.add_argument("--audit-cache", action="store_true", help="verify raw routes, trips and logs")
    parser.add_argument("--plot", action="store_true", help="draw per-seed contrasts after verification")
    args = parser.parse_args()
    if args.export:
        data = json.loads((ROOT / ".ktdt_cache/movement/replication.json").read_text())
        runs, events = data["runs"], data["events"]
    else:
        runs, events = read("runs.csv"), read("events.csv")
    summaries, contrasts = summarize(runs, events)
    if args.audit_cache or args.export:
        audit_cache(runs, events)
    tables = {"summary.csv": csv_text(summaries), "contrasts.csv": csv_text(contrasts)}
    if args.export:
        OUT.mkdir(parents=True, exist_ok=True)
        tables.update({"runs.csv": csv_text(runs), "events.csv": csv_text(events, EVENT_FIELDS)})
        for name, text in tables.items():
            (OUT / name).write_text(text, encoding="utf-8", newline="\n")
    else:
        for name, text in tables.items():
            if (OUT / name).read_text(encoding="utf-8") != text:
                raise ValueError(f"summary differs from published {name}")
    if args.plot:
        plot_pairs(runs)
    print(tables["summary.csv"] + tables["contrasts.csv"])


if __name__ == "__main__":
    main()
