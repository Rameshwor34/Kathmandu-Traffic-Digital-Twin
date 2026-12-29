"""Describe SUMO intervention counts separately from the decision endpoint."""
import re
from collections import Counter, defaultdict
from pathlib import Path

from analyse_clearance import OUT, read
from clearance_core import CACHE, write
from traffic_twin.experiments.demand import read_routes
from traffic_twin.robustness import batch

START = re.compile(r"Teleporting vehicle '([^']+)'.*?waited too long \(([^)]+)\)")


def events(lines, cohort, pending):
    tally = Counter()
    unique = set()
    for line in lines:
        if match := START.search(line):
            vehicle, reason = match.groups()
            tally[reason] += 1
            if vehicle in cohort:
                unique.add(vehicle)
                tally["cohort"] += 1
        elif "performs emergency braking" in line:
            tally["braking"] += 1
        elif "ends teleporting" not in line:
            tally["other"] += 1
    return dict(jam=tally["jam"], yield_events=tally["yield"], wrong_lane=tally["wrong lane"],
                cohort_starts=tally["cohort"], cohort_vehicles=len(unique),
                pending_vehicles=len(unique & pending), braking=tally["braking"], other=tally["other"])


def scan(source):
    pending = defaultdict(set)
    if source != "development":
        for r in read(OUT / (source + "_trips.csv")):
            pending[r["key"]].add(r["vehicle"])
    previous = None
    for r in read(OUT / (source + ".csv")):
        key, seed = r["key"], r["seed"]
        if source == "kathmandu":
            case = f"{r['pattern']}_{int(r['level_veh_h']):05d}"
            path = batch.CACHE / "r2/high" / case / f"d{int(r['draw']):02d}/seed_{seed}.rou.xml"
        else:
            path = CACHE / "demand" / f"{seed}.rou.xml"
        if path != previous:
            if batch.sha(path) != r["routes_sha256"]:
                raise ValueError(path)
            cohort = {v for v, t, _ in read_routes(path) if 600 <= t < 2400}
            previous = path
        for prefix, horizon in (("", 3600), ("end_", 7200)):
            if prefix and (source == "development" or r["cohort"] == r["finished"]):
                continue
            log = CACHE / key / f"{horizon}.log"
            result = events(log.read_text(errors="replace").splitlines(), cohort, pending[key])
            if sum(result[k] for k in ("jam", "yield_events", "wrong_lane")) != int(
                    r[prefix + "all_teleports"]):
                raise ValueError(("teleport mismatch", key))
            yield dict(key=key, horizon=horizon, **result)


if __name__ == "__main__":
    write("interventions.csv", [r for table in ("development", "cologne", "kathmandu")
                                for r in scan(table)])
