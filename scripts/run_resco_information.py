"""External screening experiment on RESCO native one-hour trips, with custom plans."""

import argparse
import csv
import hashlib
import math
import statistics
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from functools import lru_cache
from itertools import pairwise
from pathlib import Path

PIN = "f1ed9a174f8de41fc9d8689373b836bc882570dc"
OUT = Path(__file__).resolve().parents[1] / "research/results/robustness/information"


def split(demand, error, sign):
    """A 90 second cycle, with 8 s per stage guaranteed."""
    weights = [v * (1 + sign * (-1) ** i * error / 100) for i, v in enumerate(demand)]
    total = 82 if len(weights) == 2 else 81
    budget = total - 8 * len(weights)
    ideal = [8 + budget * w / sum(weights) for w in weights]
    result = [math.floor(x) for x in ideal]
    for i in sorted(range(len(result)), key=lambda j: result[j] - ideal[j])[
        : total - sum(result)
    ]:
        result[i] += 1
    return result


@lru_cache
def routes_by_id(folder, city):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "routed.xml"
        subprocess.run(
            [
                "duarouter",
                "-n",
                folder / f"{city}.net.xml",
                "-r",
                folder / f"{city}.rou.xml",
                "-o",
                path,
                "--no-step-log",
            ],
            check=True,
            capture_output=True,
        )
        return {
            v.get("id"): v.find("route").get("edges").split()
            for v in ET.parse(path).findall("vehicle")
        }


def stages(net, trips, city, paths):
    logic = net.find("tlLogic")
    phases = logic.findall("phase")
    if city == "cologne1":
        states = [phases[i].get("state") for i in (2, 6)]
    else:
        states = [phases[i].get("state") for i in (0, 2, 4)]
    # A movement in several stages contributes once in total.
    served = {}
    for c in net.findall("connection"):
        if c.get("tl") == logic.get("id"):
            move = c.get("from"), c.get("to")
            served.setdefault(move, set()).update(
                i for i, s in enumerate(states) if s[int(c.get("linkIndex"))] in "Gg"
            )
    counts, excluded = [0.0] * len(states), 0
    for t in trips:
        route = paths[t.get("id")]
        hits = [served[k] for k in pairwise(route) if k in served]
        if not hits:
            excluded += 1
            continue
        if len(hits) != 1 or not hits[0]:
            raise ValueError("ambiguous phase assignment")
        for i in hits[0]:
            counts[i] += 1 / len(hits[0])
    return logic, states, counts, excluded


def run(task):
    folder, city, seed, arm, pct = task
    netfile, rou = folder / f"{city}.net.xml", folder / f"{city}.rou.xml"
    cfg = ET.parse(folder / f"{city}.sumocfg")
    start = int(cfg.find("time/begin").get("value"))
    net, routes = ET.parse(netfile), ET.parse(rou)
    trips = routes.findall("trip")
    logic, states, counts, excluded = stages(
        net, trips, city, routes_by_id(folder, city)
    )
    if excluded != {"cologne1": 4, "ingolstadt1": 171}[city]:
        raise ValueError(f"unmapped sources {city}: {excluded}")
    # Fix paths before simulation. Online trip routing gave different outcomes
    # for identical seed/plan pairs in the Cologne negative control.
    paths = routes_by_id(folder, city)
    for t in trips:
        t.tag = "vehicle"
        for field in ("from", "to", "via"):
            t.attrib.pop(field, None)
        ET.SubElement(t, "route", edges=" ".join(paths[t.get("id")]))
    dynamic = arm == "actuated"
    if arm == "nominal" or dynamic:
        counts = [1] * len(counts)
    green = split(counts, 0 if dynamic else pct, 1 if seed % 2 else -1)
    logic.set("type", "actuated" if dynamic else "static")
    for ph in logic.findall("phase"):
        logic.remove(ph)
    for i, (state, duration) in enumerate(zip(states, green)):
        attrs = {"minDur": "8", "maxDur": "55"} if dynamic else {}
        ET.SubElement(logic, "phase", state=state, duration=str(duration), **attrs)
        amber = "".join("y" if s in "Gg" else "r" for s in state)
        ET.SubElement(logic, "phase", state=amber, duration="3")
        if len(states) == 2:
            ET.SubElement(logic, "phase", state="r" * len(state), duration="1")
    hidden = 0
    if dynamic:
        types = routes.findall("vType")
        ET.SubElement(
            logic, "param", key="vTypes", value=" ".join(t.get("id") for t in types)
        )
        ET.SubElement(logic, "param", key="max-gap", value="5")
        for t in types:
            duplicate = deepcopy(t)
            duplicate.set("id", t.get("id") + "_hidden")
            routes.getroot().insert(0, duplicate)
        for t in trips:
            u = (
                int.from_bytes(
                    hashlib.sha256(f"{seed}|{t.get('id')}".encode()).digest()[:8], "big"
                )
                / 2**64
            )
            if u < pct / 100:
                t.set("type", t.get("type") + "_hidden")
                hidden += 1
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        net.write(d / "net.xml", encoding="utf-8")
        routes.write(d / "trips.xml", encoding="utf-8")
        cmd = [
            "sumo",
            "-n",
            "net.xml",
            "-r",
            "trips.xml",
            "--begin",
            str(start),
            "--seed",
            str(seed),
            "--end",
            str(start + 7200),
            "--tripinfo-output",
            "out.xml",
            "--no-step-log",
            "--duration-log.disable",
            "--tripinfo-output.write-unfinished",
            "--statistic-output",
            "stats.xml",
        ]
        result = subprocess.run(
            cmd, cwd=d, capture_output=True, text=True, timeout=180, check=False
        )
        if result.returncode or "has no controlling detector" in result.stderr:
            raise RuntimeError(result.stderr[:750])
        rows = ET.parse(d / "out.xml").findall("tripinfo")
        if {t.get("id") for t in rows} != {t.get("id") for t in trips} or any(
            float(t.get("arrival")) < 0 for t in rows
        ):
            raise ValueError("incomplete cohort")
        delay = [float(t.get("timeLoss")) + float(t.get("departDelay")) for t in rows]
        stats = ET.parse(d / "stats.xml")
        return {
            "city": city,
            "seed": seed,
            "arm": arm,
            "pct": pct,
            "cohort": len(rows),
            "hidden": hidden,
            "unmapped_for_timing": excluded,
            "green_s": "dynamic" if dynamic else "/".join(map(str, green)),
            "mean_delay_s": round(statistics.mean(delay), 4),
            "p95_delay_s": sorted(delay)[math.ceil(0.95 * len(rows)) - 1],
            "teleports": stats.find("teleports").get("total"),
            "collisions": stats.find("safety").get("collisions"),
            "warnings": result.stderr.count("Warning:"),
            "routes_sha256": hashlib.sha256(rou.read_bytes()).hexdigest(),
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("resco", type=Path)
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    if (
        subprocess.check_output(
            ["git", "-C", args.resco, "rev-parse", "HEAD"], text=True
        ).strip()
        != PIN
    ):
        raise ValueError("unexpected RESCO revision")
    if subprocess.check_output(
        ["git", "-C", args.resco, "status", "--porcelain"], text=True
    ).strip():
        raise ValueError("RESCO checkout has local changes")
    if "1.29.0" not in subprocess.check_output(["sumo", "--version"], text=True):
        raise ValueError("expected SUMO 1.29.0")
    jobs = [
        (args.resco / "resco_benchmark/environments" / city, city, seed, arm, pct)
        for city in ("cologne1", "ingolstadt1")
        for seed in range(601, 607)
        for arm, rates in (
            ("nominal", [0]),
            ("forecast", range(0, 31, 10)),
            ("actuated", range(0, 51, 10)),
        )
        for pct in rates
    ]
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run, jobs))
    OUT.mkdir(exist_ok=True)
    with (OUT / "resco.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(len(results), "completed")


if __name__ == "__main__":
    main()
