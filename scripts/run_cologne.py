"""One prospective transfer experiment on RESCO cologne8. See clearance/plan.md."""
import argparse
import hashlib
import itertools
import json
import random
import statistics
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

from clearance_core import CACHE, OUT, export, run, write
from run_resco_information import routes_by_id
from traffic_twin.experiments.controllers import MaxPressureController
from traffic_twin.experiments.signals import SignalTiming
from traffic_twin.robustness import batch

PIN = "f1ed9a174f8de41fc9d8689373b836bc882570dc"
LEVELS = (0.75, 1.0, 1.25)
GRID = dict(fixed_time=[70, 110, 150], coordinated=[70, 110, 150],
            actuated=[(60, 3), (90, 4), (180, 5)], max_pressure=[10, 20, 30],
            webster=[(1200, 90), (1600, 120), (2000, 150)],
            adaptive=[(10, 20), (10, 30), (20, 30)])


class Adaptive(MaxPressureController):
    """Keep the pressure calculation and change only the time until the next decision."""

    def prepare(self, conn):
        super().prepare(conn)
        self.due = {}

    def decide(self, conn, driver):
        s = driver.signal
        if driver.green_s != self.context.timing.min_green_s and driver.green_s < self.due[s]:
            return
        if self._queues is None:
            self._queues = self.queues(conn)
        heavy = sum(self._queues[s].values()) >= 12
        self.due[s] = driver.green_s + self.parameters["intervals"][int(heavy)]
        values = self.pressures(s, self._queues)
        if max(values) > values[driver.stage]:
            driver.request(values.index(max(values)))


def external_controller(job):
    design = job["external"]
    family = job["family"]
    setting = GRID[family][job["candidate"]]
    parameters = dict(design["defaults"]["max_pressure" if family == "adaptive" else family])
    maximum = 60
    if family in ("coordinated", "fixed_time"):
        parameters.update(default_cycle_s=setting)
        if family == "coordinated":
            parameters.update(targets=design["targets"])
    elif family == "webster":
        parameters.update(saturation_flow_veh_h_lane=setting[0], max_cycle_s=setting[1])
    elif family == "actuated":
        maximum, parameters["max_gap_s"] = setting
    elif family == "max_pressure":
        parameters.update(decision_interval_s=setting)
    else:
        parameters.update(intervals=setting)
    flow = {s: {m: n * job["level"] for m, n in moves.items()}
            for s, moves in design["counts"].items()}
    ctx = batch.ControllerContext(SignalTiming(3, 2, 6, maximum), design["programs"],
                                  design["approaches"], design["downstream"], flow)
    return ctx, (Adaptive(parameters, ctx) if family == "adaptive"
                 else batch.make_controller(family, parameters, ctx))


def template(root):
    folder = root / "resco_benchmark/environments/cologne8"
    git = ["git", "-C", str(root)]
    if subprocess.check_output(git + ["rev-parse", "HEAD"]).decode().strip() != PIN:
        raise ValueError("wrong RESCO revision")
    subprocess.run(git + ["diff", "--exit-code", "HEAD", "--", str(folder)], check=True)
    net = folder / "cologne8.net.xml"
    demand = folder / "cologne8.rou.xml"
    paths = routes_by_id(folder, "cologne8")
    tree = ET.parse(net)
    programs = {t.get("id"): [(float(p.get("duration")), p.get("state")) for p in t.findall("phase")
                               if "y" not in p.get("state").lower() and "g" in p.get("state").lower()]
                for t in tree.findall("tlLogic")}
    x = {j.get("id"): float(j.get("x")) for j in tree.findall("junction")}
    origin = min(x[s] for s in programs)
    targets = {s: (0, round((x[s] - origin) / 10)) for s in programs}
    edges = {e.get("id"): (e.get("from"), e.get("to")) for e in tree.findall("edge")}
    lights = {(c.get("from"), c.get("to")): c.get("tl")
              for c in tree.findall("connection") if c.get("tl")}
    approaches = batch.approach_edges(batch.parse_sumo_net(net), list(programs), 150)
    if len(programs) != 8 or any(a not in approaches[s] for (a, _), s in lights.items()):
        raise ValueError("junction coverage")
    counts = {s: Counter() for s in programs}
    after = defaultdict(Counter)
    source = ET.parse(demand)
    trips = []
    for t in source.findall("trip"):
        key = t.attrib["id"]
        route = paths[key]
        dx = x[edges[route[-1]][1]] - x[edges[route[0]][0]]
        trips.append((key, float(t.attrib["depart"]) - 25200, " ".join(route),
                      (dx > 0) - (dx < 0), t.attrib["type"]))
        moves = [(lights[a, b], a, b) for a, b in itertools.pairwise(route) if (a, b) in lights]
        for s, a, b in moves:
            counts[s][a, b] += 1
        for (s, _, b), (next_s, a, _) in itertools.pairwise(moves):
            after[s, b][next_s, a] += 1
    if len(paths) != 2046 or len(trips) != len(paths) or not all(0 <= t[1] < 3600 for t in trips):
        raise ValueError("invalid template")
    downstream = {k: v.most_common(1)[0][0] for k, v in after.items()}
    design = dict(defaults=batch.load_study("r1").frozen, programs=programs, approaches=approaches,
                  downstream=downstream, counts=counts, targets=targets)
    info = dict(resco=PIN, net=batch.sha(net), demand=batch.sha(demand), offsets=targets,
                template_sha256=hashlib.sha256(json.dumps(trips).encode()).hexdigest(),
                signed_displacements=dict(Counter(t[3] for t in trips)),
                movement_counts={s: sum(c.values()) for s, c in counts.items()},
                downstream=[[s, b, *v] for (s, b), v in sorted(downstream.items())])
    (OUT / "template.json").write_text(json.dumps(info, indent=2) + "\n")
    return net, design, source.findall("vType"), trips


def draws(training):
    for k, level in enumerate(LEVELS):
        if training:
            for rep in range(2):
                yield level, 0, rep, 94101 + 2 * k + rep, 1.0, 0.0
            continue
        for block in range(2):
            rng = random.Random(96101 + k * 2 + block)
            columns = []
            for low, span in ((0.70, 0.60), (-0.25, 0.50)):
                col = [low + span * (i + rng.random()) / 8 for i in range(8)]
                rng.shuffle(col)
                columns.append(col)
            for i, (volume, tilt) in enumerate(zip(*columns)):
                draw = block * 8 + i
                for rep in range(2):
                    yield level, draw, rep, 95101 + 32 * k + 2 * draw + rep, volume, tilt


def routes(types, trips, seed, target, tilt):
    path = CACHE / "demand" / f"{seed}.rou.xml"
    path.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("routes")
    root.extend(types)
    rng = random.Random(seed)
    scale = target * len(trips) / sum(1 + tilt * t[3] for t in trips)
    for key, depart, edges, sign, kind in trips:
        for copy in range(int(scale * (1 + sign * tilt) + rng.random())):
            v = ET.SubElement(root, "vehicle", id=f"{key}_{copy}", type=kind, depart=f"{depart:.2f}")
            ET.SubElement(v, "route", edges=edges)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8")
    return path, len(root) - len(types)


def experiment(inputs, workers, selected=None):
    net, design, types, trips = inputs
    training = selected is None
    code = [batch.sha(Path(__file__)), batch.harness_sha(), batch.runner_sha(),
            batch.sha(OUT / "template.json")]
    jobs, rows = [], []
    for level, draw, rep, seed, vol, tilt in draws(training):
        path, n = routes(types, trips, seed, level * vol, tilt)
        digest = batch.sha(path)
        for family in GRID:
            for index in (range(3) if training else [selected[family]]):
                key = f"c8/{seed}/{family}_{index}"
                meta = dict(key=key, level=level, draw=draw, replicate=rep, seed=seed, volume=vol,
                            tilt=tilt, vehicles=n, routes_sha256=digest, arm=family, candidate=index)
                fingerprint = hashlib.sha256(json.dumps([code, meta]).encode()).hexdigest()
                jobs.append(dict(key=key, external=design, net=net, routes=path, level=level,
                                 family=family, seed=seed, candidate=index, routes_sha256=digest,
                                 fingerprint=fingerprint, training=training))
                rows.append(meta)
    results = run(jobs, workers)
    if not training:
        export("cologne", rows, results)
        return
    table = [{**row, **first} for row, (first, _, _) in zip(rows, results, strict=True)]
    write("development.csv", table)
    choice = {}
    for family in GRID:
        means = [statistics.fmean(r["mean_delay_s"] for r in table
                                  if r["arm"] == family and r["candidate"] == i) for i in range(3)]
        choice[family] = min(range(3), key=means.__getitem__)
    return choice


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resco", type=Path, default=batch.ROOT.parent / "KTDT Research Data/RESCO")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    data = template(args.resco.resolve())
    experiment(data, args.workers, experiment(data, args.workers))
