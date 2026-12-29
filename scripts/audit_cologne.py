"""Post hoc stage-use audit. Replay unchanged records without entering them as new trials."""
import argparse
import csv
import itertools
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import clearance_core as core
from run_cologne import external_controller, template
from traffic_twin.experiments.demand import read_routes
from traffic_twin.experiments.signals import SafetyMonitor
from traffic_twin.robustness import batch


class Recorder(SafetyMonitor):
    def __init__(self, timing):
        super().__init__(timing)
        self.seen = set()
        Recorder.current = self

    def observe(self, signal, state):
        self.seen.add((signal, state))
        super().observe(signal, state)


def visits(programs, links, seen, counts):
    for signal, states in programs.items():
        served = set()
        missing = []
        for i, (_, state) in enumerate(states):
            moves = {links[signal, j] for j, char in enumerate(state) if char in "Gg"}
            if (signal, state) in seen:
                served |= moves
            else:
                missing.append((i, moves))
        for i, moves in missing:
            yield dict(signal=signal, stage=i,
                       scheduled=sum(counts[signal, m] for m in moves),
                       exclusive_unserved=sum(counts[signal, m] for m in moves - served))


def replay(item):
    row, design, net, links = item
    seed = int(row["seed"])
    routes = core.CACHE / "demand" / f"{seed}.rou.xml"
    if batch.sha(routes) != row["routes_sha256"]:
        raise ValueError(row["key"])
    job = dict(external=design, net=net, routes=routes, seed=seed, family=row["arm"],
               candidate=int(row["candidate"]), level=float(row["level"]))
    folder = core.CACHE / "audit" / row["key"]
    folder.mkdir(parents=True, exist_ok=True)
    core.SafetyMonitor = Recorder
    trips = read_routes(routes)
    cohort = {v: t for v, t, _ in trips if 600 <= t < 2400}
    metrics, _ = core.drive(job, *external_controller(job), folder, 3600, cohort)
    if any(str(value) != row[k] for k, value in metrics.items()):
        raise ValueError(("stage audit changed a score", row["key"]))
    lights = {move: s for (s, _), move in links.items()}
    counts = Counter((lights[m], m) for _, _, route in trips
                     for m in itertools.pairwise(route) if m in lights)
    rows = list(visits(design["programs"], links, Recorder.current.seen, counts))
    if len(rows) != int(row["unvisited"]):
        raise ValueError(row["key"])
    return [dict(key=row["key"], **r) for r in rows]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--resco", type=core.Path, default=batch.ROOT.parent / "KTDT Research Data/RESCO")
    args = p.parse_args()
    net, design, _, _ = template(args.resco.resolve())
    links = {(c.get("tl"), int(c.get("linkIndex"))): (c.get("from"), c.get("to"))
             for c in ET.parse(net).findall("connection") if c.get("tl")}
    jobs = []
    for file in ("development.csv", "cologne.csv"):
        with (core.OUT / file).open() as f:
            jobs.extend((r, design, net, links) for r in csv.DictReader(f) if int(r["unvisited"]))
    with ProcessPoolExecutor(args.workers) as pool:
        core.write("stage_audit.csv", [r for result in pool.map(replay, jobs) for r in result])
