"""R3 realism ablations (research/methodology/realism.md). Repeat a step until "complete".

discharge  measure saturation headway and start-up lost time on an isolated approach
startup, sublane, detect10, detect20, step05  rerun the nine nominal cases under one change
detect40, actuated10, actuated20, actuated40  missed vehicles for one controller
choose     pick the lane-sharing setting on development seeds (needs scripts/build_width_copy.py)
widths, filtering  the nine cases on the lane-width copy, without and with lane sharing
tune       choose settings on the lane-count copy (needs scripts/build_capacity_copy.py)
capacity, retuned  the nine cases on the lane-count copy, with R1 and with new settings
tune_apart, apart  the same with turns kept to their own side (build_capacity_copy.py --apart)
tune_wide, wide  the same after widening every range whose best value sat on its edge
tune_imagery, imagery  the network with lanes read from satellite imagery (build_capacity_copy.py --imagery)
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
from analyse_robustness import read, text  # noqa: E402
from traffic_twin.experiments.controllers import ActuatedController, MaxPressureController  # noqa: E402
from traffic_twin.robustness import backend, batch, settings as st  # noqa: E402
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX, DEFAULT_VEHICLE_TYPES  # noqa: E402

ROOT = batch.ROOT
OUT, CACHE = ROOT / "research/results/robustness/r3", batch.CACHE / "r3"
SEEDS, LEVELS = range(511, 521), (1500, 2000, 2500)
CYCLE, GREEN, CYCLES, TARGET = 90, 30, 20, 2.0
EXTRA = {"sublane": ["--lateral-resolution", "0.8"]}
LATERAL = 'laneChangeModel="SL2015" latAlignment="arbitrary" minGapLat="0.5"'
CENTRED = LATERAL.replace("arbitrary", "center")
# Most to least lateral freedom; realism.md R3f takes the first valid one on development seeds.
SHARING = {"all_free": {"*": LATERAL}, "motorcycles_free": {"*": CENTRED, "motorcycle": LATERAL},
           "all_centred": {"*": CENTRED}}
COPY = CACHE / "widths/corridor_widths.net.xml"
CAPACITY_COPY = CACHE / "capacity/corridor_capacity.net.xml"
APART_COPY = CACHE / "apart/corridor_apart.net.xml"
IMAGERY_COPY = CACHE / "imagery/corridor_imagery.net.xml"
RECORDS = {IMAGERY_COPY: "imagery_copy.json", COPY: "width_copy.json", CAPACITY_COPY: "capacity_copy.json", APART_COPY: "apart_copy.json"}
SETTINGS = {"retuned": "capacity_settings.json", "apart": "apart_settings.json", "wide": "wide_settings.json",
            "imagery": "imagery_settings.json"}
ON_COPY = {**dict.fromkeys(("choose", "widths", "filtering"), COPY),
           **dict.fromkeys(("tune", "capacity", "retuned"), CAPACITY_COPY),
           **dict.fromkeys(("tune_apart", "apart", "tune_wide", "wide"), APART_COPY),
           **dict.fromkeys(("tune_imagery", "imagery"), IMAGERY_COPY)}
CYCLES_S = [60, 80, 90, 110, 130, 150, 170]
GRIDS = {"fixed_time": {"cycle_s": CYCLES_S}, "coordinated": {"cycle_s": CYCLES_S},
         "webster": {"saturation_flow": [1000, 1200, 1400, 1600, 1800], "max_cycle_s": [90, 120, 150]},
         "actuated": {"max_green_s": [30, 45, 60, 90, 120, 180], "gap_s": [3, 4, 5]},
         "max_pressure": {"interval_s": [5, 10, 15, 20, 30, 40, 60]}}
# R3l adds these settings to the R3k ones, one or two steps beyond each edge.
WIDER = {"fixed_time": {"cycle_s": [200, 240]},
         "webster": {"saturation_flow": [1800, 2000, 2200], "max_cycle_s": [60, 75, 90]},
         "actuated": {"max_green_s": [90, 120, 180, 240, 300], "gap_s": [5, 6, 8]}}
VALID_ARMS = ("actuated", "max_pressure", "webster")


def copy_sha(path=COPY):
    """Hash without netconvert's dated header comment."""
    body = re.sub(rb"<!--.*?-->", b"", path.read_bytes(), count=1, flags=re.S)
    return hashlib.sha256(body.replace(b"\r\n", b"\n")).hexdigest()


def checked_copy(path=COPY):
    name = RECORDS[path]
    expected = json.loads((OUT / name).read_text(encoding="utf-8"))["sha256"]
    if copy_sha(path) != expected:
        raise ValueError(f"the network copy differs from {name}")
    return expected


def with_types(source, attributes):
    """Add attributes to every vType. "*" is the default; a type name overrides it."""
    def add(match):
        name = re.search(r'id="(\w+)"', match[1])[1]
        return f'{match[1]} {attributes.get(name, attributes["*"])}/>'
    return re.sub(r"(<vType [^>]*?)/>", add, source)


def valid(rows):
    """realism.md validity check: no collision, signal violation or unfinished trip at 1,500 veh/h."""
    kept = [r for r in rows if int(r["level_veh_h"]) == 1500 and r["family"] in VALID_ARMS]
    return bool(kept) and not any(int(float(r[k])) for r in kept
                                  for k in ("collisions", "signal_violations", "unfinished"))


def sumo_tool(name):
    return str(Path(os.environ["SUMO_HOME"]) / "bin" / (name + (".exe" if os.name == "nt" else "")))


def approach_network():
    folder = CACHE / "approach"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "a.nod.xml").write_text(
        '<nodes><node id="w" x="0" y="0"/><node id="s" x="1000" y="0" type="traffic_light"/>'
        '<node id="e" x="1500" y="0"/><node id="n" x="1000" y="200"/></nodes>')
    (folder / "a.edg.xml").write_text(
        '<edges><edge id="in" from="w" to="s" numLanes="1" speed="13.89"/>'
        '<edge id="out" from="s" to="e" numLanes="1" speed="13.89"/>'
        '<edge id="side" from="n" to="s" numLanes="1" speed="13.89"/></edges>')
    net = folder / "a.net.xml"
    subprocess.run([sumo_tool("netconvert"), "-n", str(folder / "a.nod.xml"), "-e", str(folder / "a.edg.xml"),
                    "-o", str(net), "--no-turnarounds", "true"], check=True, capture_output=True)
    return net


def discharge_run(job):
    """Headways by queue position for one fleet and seed. Position 1 starts at green onset."""
    net, fleet, seed, delay = job
    sim = backend.load_libsumo()
    folder = CACHE / "approach" / f"{fleet}_{seed}_{delay:g}"
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    names = [t.id for t in DEFAULT_VEHICLE_TYPES]
    chosen = (rng.choice(names, 900, p=[DEFAULT_MIX[n] for n in names]) if fleet == "mix" else [fleet] * 900)
    types = "".join(
        f'<vType id="{t.id}" vClass="{t.vclass}" length="{t.length}" maxSpeed="{t.max_speed}" accel="{t.accel}" '
        f'decel="{t.decel}" sigma="{t.sigma}" startupDelay="{delay:g}"/>' for t in DEFAULT_VEHICLE_TYPES)
    (folder / "r.rou.xml").write_text("<routes>" + types + '<route id="r" edges="in out"/>' + "".join(
        f'<vehicle id="v{i}" type="{k}" route="r" depart="{i}"/>' for i, k in enumerate(chosen)) + "</routes>")
    log = folder / "det.xml"
    (folder / "d.add.xml").write_text(
        f'<additional><instantInductionLoop id="d" lane="in_0" pos="-0.1" file="{log.as_posix()}"/></additional>')
    sim.start(["sumo", "-n", str(net), "-r", str(folder / "r.rou.xml"), "-a", str(folder / "d.add.xml"),
               "--seed", str(seed), "--step-length", "1", "--no-step-log", "true", "--no-warnings", "true",
               "--time-to-teleport", "-1"])
    try:
        links = [k[0][0] for k in sim.trafficlight.getControlledLinks("s")]
        ours = [lane.startswith("in_") for lane in links]
        for now in range((CYCLES + 5) * CYCLE):
            green = now % CYCLE < GREEN
            sim.trafficlight.setRedYellowGreenState("s", "".join("G" if o and green else "r" for o in ours))
            sim.simulationStep()
    finally:
        sim.close()
    times = [float(m) for m in re.findall(r'time="([\d.]+)" state="enter"', log.read_text())]
    rows = []
    for c in range(5, CYCLES + 5):  # the first five cycles build the queue
        start = c * CYCLE
        crossing = [t - start for t in times if start <= t < start + GREEN]
        rows.append(np.diff([0.0, *crossing]).tolist())
    return rows


def measure(net, fleet, delay, workers=4):
    with ProcessPoolExecutor(workers) as pool:
        cycles = [c for run in pool.map(discharge_run, [(net, fleet, s, delay) for s in range(701, 706)])
                  for c in run]
    saturated = [h for c in cycles for h in c[4:]]
    headway = float(np.mean(saturated))
    lost = [sum(c[:4]) - 4 * headway for c in cycles]
    return dict(fleet=fleet, startup_delay_s=round(delay, 3), cycles=len(cycles),
                vehicles_per_green=round(float(np.mean([len(c) for c in cycles])), 2),
                saturation_headway_s=round(headway, 3), saturation_flow_veh_h=round(3600 / headway),
                startup_lost_time_s=round(float(np.mean(lost)), 3))


def discharge():
    net = approach_network()
    rows = [measure(net, f, 0.0) for f in (*[t.id for t in DEFAULT_VEHICLE_TYPES], "mix")]
    if rows[-1]["startup_lost_time_s"] < 1:
        low, high = 0.0, 3.0
        for _ in range(12):
            delay = (low + high) / 2
            row = measure(net, "mix", delay)
            if abs(row["startup_lost_time_s"] - TARGET) <= 0.25:
                break
            low, high = (delay, high) if row["startup_lost_time_s"] < TARGET else (low, delay)
        rows.append(row)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "discharge.csv").write_text(text(rows), encoding="utf-8", newline="\n")
    print(text(rows) + "complete")


class HalfSecond:
    """libsumo at 0.5 s steps behind the runner's one-second interface.

    Event counters cover one step in SUMO, so they are summed over both half steps.
    """

    COUNTERS = ("getArrivedNumber", "getStartingTeleportNumber", "getCollidingVehiclesNumber")

    def __init__(self, sim):
        self._sim, self._sums = sim, dict.fromkeys(self.COUNTERS, 0)
        self.simulation = self._Simulation(self)

    class _Simulation:
        def __init__(self, owner):
            self._owner = owner

        def __getattr__(self, name):
            if name in HalfSecond.COUNTERS:
                return lambda: self._owner._sums[name]
            return getattr(self._owner._sim.simulation, name)

    def __getattr__(self, name):
        return getattr(self._sim, name)

    def start(self, command):
        command = list(command)
        command[command.index("--step-length") + 1] = "0.5"
        return self._sim.start(command)

    def simulationStep(self):  # noqa: N802
        self._sums = dict.fromkeys(self.COUNTERS, 0)
        for _ in range(2):
            self._sim.simulationStep()
            for name in self.COUNTERS:
                self._sums[name] += getattr(self._sim.simulation, name)()


class PartialDetection(MaxPressureController):
    """Max-pressure that never sees a fixed random subset of vehicles."""

    def missed(self, vehicle):
        return missed(vehicle, self.parameters["miss"], self.parameters["seed"])

    def queues(self, conn):
        from types import SimpleNamespace
        edge = SimpleNamespace(getLastStepVehicleIDs=lambda e: [
            v for v in conn.edge.getLastStepVehicleIDs(e) if not self.missed(v)])
        return super().queues(SimpleNamespace(edge=edge, vehicle=conn.vehicle))


def missed(vehicle, miss, seed):
    """The same vehicles are invisible to max-pressure and to actuated control."""
    digest = hashlib.sha256(f"{seed}|{vehicle}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64 < miss


def with_unseen(source, miss, seed):
    """Move missed vehicles to a copy of their type that the actuated detectors ignore."""
    source = re.sub(r'( *)(<vType id="(\w+)"[^>]*/>)', lambda m: m[0] + "\n" + m[1] + m[2].replace(
        f'id="{m[3]}"', f'id="{m[3]}_unseen"'), source)

    def mark(match):
        name = re.search(r' id="([^"]+)"', match[0])[1]
        return re.sub(r' type="(\w+)"', r' type="\1_unseen"', match[0]) if missed(name, miss, seed) else match[0]
    return re.sub(r"<vehicle [^>]*>", mark, source)


class PartialActuated(ActuatedController):
    """SUMO's actuated logic whose detectors track only the listed vehicle types."""

    def start(self, conn, signals):
        from types import SimpleNamespace
        light, seen = conn.trafficlight, " ".join(t.id for t in DEFAULT_VEHICLE_TYPES)

        class Light:
            def __getattr__(self, name):
                return getattr(light, name)

            def Logic(self, *args):  # noqa: N802
                return light.Logic(*args[:4], {**args[4], "vTypes": seen})
        super().start(SimpleNamespace(trafficlight=Light()), signals)


def altered_execute(job):
    """batch.execute with extra SUMO options or a changed controller. The runner stays frozen."""
    options, original_load, original_make = EXTRA.get(job["condition"], []), backend.load_libsumo, batch.make_controller

    class Proxy:
        def __init__(self, sim):
            self._sim = sim

        def __getattr__(self, name):
            return getattr(self._sim, name)

        def start(self, command):
            return self._sim.start([*command, *options])

    original_net = batch.NET
    if job["condition"] in ON_COPY:
        batch.NET = ON_COPY[job["condition"]]
        batch.network.cache_clear()
    if job["condition"] in ("choose", "filtering"):
        options = EXTRA["sublane"]
    wrapper = HalfSecond if job["condition"] == "step05" else Proxy
    backend.load_libsumo = lambda: wrapper(original_load())
    if "miss" in job["parameters"]:
        batch.make_controller = lambda kind, parameters, context: (
            PartialActuated if kind == "actuated" else PartialDetection)(parameters, context)
    try:
        return batch.execute(job)
    finally:
        backend.load_libsumo, batch.make_controller = original_load, original_make
        if batch.NET != original_net:
            batch.NET = original_net
            batch.network.cache_clear()


def ablation(condition, workers, budget):
    import time
    record = json.loads((OUT.parent / "r1/equivalence.json").read_text(encoding="utf-8"))
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    study = batch.load_study("r1")
    chosen = json.loads((OUT.parent / "r1/selection.json").read_text(encoding="utf-8"))["families"]
    cells = [(p, level, s) for p in study.patterns for level in LEVELS for s in SEEDS]
    published = {r["demand"]: r["routes_sha256"] for r in read(OUT.parent / "r1/confirmation.csv")}
    shares, code, routes = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha()), {}
    attribute = {"*": LATERAL} if condition == "sublane" else None
    copy = checked_copy(ON_COPY[condition]) if condition in ON_COPY else None
    if condition == "filtering":
        attribute = SHARING[json.loads((OUT / "sharing_choice.json").read_text(encoding="utf-8"))["chosen"]]
    if condition == "startup":
        calibrated = read(OUT / "discharge.csv")[-1]
        if float(calibrated["startup_delay_s"]) == 0:
            raise ValueError("R3a found enough lost time, so R3b is not run")
        attribute = {"*": f'startupDelay="{calibrated["startup_delay_s"]}"'}
    for name, item in batch.prepare(study, cells, workers).items():
        if item["sha256"] != published[name]:
            raise ValueError(f"routes differ from R1 for {name}")
        if condition.startswith("actuated"):
            path = CACHE / condition / "routes" / name / "routes.rou.xml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(with_unseen(item["path"].read_text(encoding="utf-8"), int(condition[-2:]) / 100,
                                        int(name[-4:])), encoding="utf-8", newline="\n")
            item = {"path": path, "sha256": batch.sha(path)}
        if attribute:
            path = CACHE / condition / "routes" / name / "routes.rou.xml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(with_types(item["path"].read_text(encoding="utf-8"), attribute),
                            encoding="utf-8", newline="\n")
            item = {"path": path, "sha256": batch.sha(path)}
        routes[name] = item
    families = (("max_pressure",) if condition.startswith("detect") else
                ("actuated",) if condition.startswith("actuated") else st.FAMILIES)
    jobs = []
    tuned = json.loads((OUT / SETTINGS[condition]).read_text(encoding="utf-8")) if condition in SETTINGS else None
    for f in families:
        setting = st.make(f, tuned[f]["values"] if tuned else chosen[f]["global"]["values"])
        for c in cells:
            job = batch.make_job(study, setting, c, routes[batch.demand_id(*c)], shares, code)
            if condition.startswith(("detect", "actuated")):
                job["parameters"] = {**job["parameters"], "miss": int(condition[-2:]) / 100, "seed": c[2]}
            job.update(condition=condition, folder=str(CACHE / condition / setting.id / job["demand"]))
            job["fingerprint"] = hashlib.sha256(json.dumps(
                [job["fingerprint"], condition, EXTRA.get(condition), job["parameters"],
                 *([copy] if copy else [])]).encode()).hexdigest()
            jobs.append(job)
    rows, started = [batch.stored(j) for j in jobs], time.monotonic()
    todo = [i for i, r in enumerate(rows) if r is None]
    with ProcessPoolExecutor(workers) as pool:
        for k in range(0, len(todo), workers * 3):
            if time.monotonic() - started > budget:
                break
            part = todo[k:k + workers * 3]
            for i, r in zip(part, pool.map(altered_execute, [jobs[i] for i in part])):
                rows[i] = r
    done = sum(r is not None for r in rows)
    print(f"{condition}: {done}/{len(rows)} runs")
    if done == len(rows):
        batch.check_pairing(rows)
        (OUT / f"runs_{condition}.csv").write_text(
            text([dict(condition=condition, **r) for r in rows]), encoding="utf-8", newline="\n")
        print("complete")


def choose(workers):
    """R3f: the freest lane-sharing setting that passes the validity check on development seeds."""
    study, copy = batch.load_study("r1"), checked_copy()
    chosen = json.loads((OUT.parent / "r1/selection.json").read_text(encoding="utf-8"))["families"]
    cells = [(p, 1500, s) for p in study.patterns for s in range(501, 507)]
    shares, code = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha())
    routes, out, pick = batch.prepare(study, cells, workers), [], None
    for name, attributes in SHARING.items():
        jobs = []
        for f in VALID_ARMS:
            setting = st.make(f, chosen[f]["global"]["values"])
            for c in cells:
                demand = batch.demand_id(*c)
                path = CACHE / "choose" / name / "routes" / demand / "routes.rou.xml"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(with_types(routes[demand]["path"].read_text(encoding="utf-8"), attributes),
                                encoding="utf-8", newline="\n")
                job = batch.make_job(study, setting, c, {"path": path, "sha256": batch.sha(path)}, shares, code)
                job.update(condition="choose", folder=str(CACHE / "choose" / name / setting.id / demand))
                job["fingerprint"] = hashlib.sha256(json.dumps(
                    [job["fingerprint"], name, copy]).encode()).hexdigest()
                jobs.append(job)
        with ProcessPoolExecutor(workers) as pool:
            rows = [batch.stored(j) for j in jobs]
            todo = [i for i, r in enumerate(rows) if r is None]
            for i, r in zip(todo, pool.map(altered_execute, [jobs[i] for i in todo])):
                rows[i] = r
        out += [dict(sharing=name, **r) for r in rows]
        print(name, "valid" if valid(rows) else "invalid", {k: sum(int(r[k]) for r in rows) for k in (
            "collisions", "teleports", "unfinished", "signal_violations")}, flush=True)
        if pick is None and valid(rows):
            pick = name
    (OUT / "runs_choose.csv").write_text(text(out), encoding="utf-8", newline="\n")
    (OUT / "sharing_choice.json").write_text(json.dumps(
        {"chosen": pick, "seeds": [501, 506], "candidates": SHARING}, indent=1) + "\n", encoding="utf-8")
    print("chosen:", pick)


def tune(workers, budget, condition="tune"):
    """R3j and R3k: lowest mean delay per family on the lane-count copy, development seeds only."""
    import time
    study, copy, started = batch.load_study("r1"), checked_copy(ON_COPY[condition]), time.monotonic()
    cells = [(p, level, s) for p in study.patterns for level in (1500, 2500) for s in range(501, 507)]
    shares, code = batch.design_shares(study), (batch.harness_sha(), batch.runner_sha())
    routes, jobs = batch.prepare(study, cells, workers), []
    grids, known, ranges = {f: st.expand(f, axes) for f, axes in GRIDS.items()}, [], GRIDS
    if condition in ("tune_wide", "tune_imagery"):
        if condition == "tune_wide":  # R3k runs are reused, only new settings run
            known = read(OUT / "runs_tune_apart.csv")
        tried = {x.id for group in grids.values() for x in group}
        extra = {f: [x for x in st.expand(f, axes) if x.id not in tried] for f, axes in WIDER.items()}
        grids = {f: [*group, *extra.get(f, [])] for f, group in grids.items()}
        ranges = {f: {a: sorted({x[a] for x in group}) for a in GRIDS[f]} for f, group in grids.items()}
    done_before = {r["setting"] for r in known}
    for setting in [x for group in grids.values() for x in group if x.id not in done_before]:
        for c in cells:
            job = batch.make_job(study, setting, c, routes[batch.demand_id(*c)], shares, code)
            job.update(condition=condition, folder=str(CACHE / condition / setting.id / job["demand"]))
            job["fingerprint"] = hashlib.sha256(json.dumps([job["fingerprint"], copy]).encode()).hexdigest()
            jobs.append(job)
    rows = [batch.stored(j) for j in jobs]
    todo = [i for i, r in enumerate(rows) if r is None]
    with ProcessPoolExecutor(workers) as pool:
        for k in range(0, len(todo), workers * 6):
            if time.monotonic() - started > budget:
                break
            part = todo[k:k + workers * 6]
            for i, r in zip(part, pool.map(altered_execute, [jobs[i] for i in part])):
                rows[i] = r
    done = sum(r is not None for r in rows)
    print(f"{condition}: {done}/{len(rows)} runs")
    if done < len(rows):
        return
    batch.check_pairing(rows)
    picked = {}
    for f, settings in grids.items():
        best = st.best(settings, [*known, *rows])
        picked[f] = {"setting": best.id, "values": dict(best.values), "edges": st.edges(best, ranges[f])}
    (OUT / f"runs_{condition}.csv").write_text(text(rows), encoding="utf-8", newline="\n")
    (OUT / SETTINGS[{"tune": "retuned"}.get(condition, condition[5:])]).write_text(json.dumps(picked, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({f: (v["setting"], v["edges"]) for f, v in picked.items()}), "complete")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("discharge", "startup", "sublane", "detect10", "detect20", "step05",
                                         "detect40", "actuated10", "actuated20", "actuated40",
                                         "choose", "widths", "filtering", "tune", "capacity", "retuned",
                                         "tune_apart", "apart", "tune_wide", "wide",
                                         "tune_imagery", "imagery"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget-s", type=float, default=1e9)
    args = parser.parse_args()
    if args.step == "discharge":
        discharge()
    elif args.step == "choose":
        choose(args.workers)
    elif args.step.startswith("tune"):
        tune(args.workers, args.budget_s, args.step)
    else:
        ablation(args.step, args.workers, args.budget_s)


if __name__ == "__main__":
    main()
