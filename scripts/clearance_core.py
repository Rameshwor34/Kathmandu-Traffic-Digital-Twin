"""Dual-horizon SUMO audit. Keep both tripinfo files, cache only verified pairs."""
import csv
import gzip
import hashlib
import json
import math
import statistics
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from traffic_twin.experiments.demand import read_routes
from traffic_twin.experiments.signals import SafetyMonitor
from traffic_twin.robustness import backend, batch

CACHE = batch.CACHE / "clearance"
OUT = batch.ROOT / "research/results/robustness/clearance"


def write(name, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def snapshot(path, cohort, stop):
    trips = {v: ("outside", -1, stop - t) for v, t in cohort.items()}
    with gzip.open(path) as f:
        for el in ET.parse(f).iter("tripinfo"):
            v = el.attrib["id"]
            if v in cohort:
                arrival = float(el.attrib["arrival"])
                cost = float(el.attrib["timeLoss"]) + float(el.attrib["departDelay"])
                if not math.isfinite(cost) or trips[v][0] != "outside":
                    raise ValueError((v, cost))
                trips[v] = ("finished" if arrival >= 0 else "unfinished", arrival, cost)
    return trips


def diagnostics(sim, context, signals, controller, external, actuated):
    loops = set()
    if external and actuated:
        loops = {sim.inductionloop.getLaneID(i) for i in sim.inductionloop.getIDList()}
    missing = 0
    stages = set()
    for s in signals:
        links = sim.trafficlight.getControlledLinks(s)
        for _, state in context.programs[s]:
            if "g" not in state.lower() or "y" in state.lower():
                continue
            stages.add((s, state))
            if external and actuated:
                lanes = {link[0] for i, c in enumerate(state) if c in "Gg" for link in links[i]}
                missing += int(lanes.isdisjoint(loops))
    return stages, len(loops), missing


def drive(job, context, controller, folder, end, cohort):
    sim = backend.load_libsumo()
    path = folder / f"{end}.xml.gz"
    log = folder / f"{end}.log"
    log.write_text("")
    external = "external" in job
    signals = list(context.programs)
    monitor = SafetyMonitor(context.timing)
    conn = SimpleNamespace(trafficlight=backend._TrafficLight(sim.trafficlight), edge=sim.edge,
                           vehicle=sim.vehicle, simulation=sim.simulation)
    tele = coll = total_t = total_c = 0
    seen = set()
    try:
        sim.start(["sumo", "-n", str(job.get("net", batch.NET)), "-r", str(job["routes"]),
                   "--begin", "0", "--end", str(end), "--step-length", "1",
                   "--seed", str(job["seed"]), "--time-to-teleport", str(job.get("timeout", 300)),
                   "--tripinfo-output", str(path), "--tripinfo-output.write-unfinished", "true",
                   "--no-step-log", "true", "--error-log", str(log),
                   *(["--tls.actuated.jam-threshold", "30"] if external else [])])
        controller.start(conn, signals)
        stages, loops, missing = diagnostics(sim, context, signals, controller, external,
                                              job["family"] == "actuated")
        for now in range(1, end + 1):
            sim.simulationStep()
            for s in signals:
                state = sim.trafficlight.getRedYellowGreenState(s)
                monitor.observe(s, state)
                if now <= 3600:
                    seen.add((s, state))
            t = sim.simulation.getStartingTeleportNumber()
            c = sim.simulation.getCollidingVehiclesNumber()
            total_t += t
            total_c += c
            if 600 < now <= 2400:
                tele += t
                coll += c
            controller.step(conn, float(now))
            if now >= 3600 and now % 10 == 0 and not sim.simulation.getMinExpectedNumber():
                break
    finally:
        sim.close()
    trips = snapshot(path, cohort, now)
    warnings = log.read_text(errors="replace").lower().splitlines()
    metrics = dict(stop_s=now, cohort=len(trips),
                   finished=sum(t[0] == "finished" for t in trips.values()),
                   unfinished=sum(t[0] == "unfinished" for t in trips.values()),
                   never_inserted=sum(t[0] == "outside" for t in trips.values()),
                   mean_delay_s=round(statistics.fmean(t[2] for t in trips.values()), 3),
                   teleports=tele, collisions=coll, all_teleports=total_t, all_collisions=total_c,
                   signal_violations=sum(monitor.violations.values()), short_all_red=monitor.short_all_red,
                   detector_warnings=sum("detector" in w for w in warnings),
                   unsafe_warnings=sum("unsafe" in w for w in warnings),
                   stages=len(stages), unvisited=len(stages - seen), loop_lanes=loops,
                   missing_coverage=missing)
    return metrics, trips


def residuals(first, last):
    if first.keys() != last.keys():
        raise ValueError("cohort identity mismatch")
    residual = []
    for key, (status, arrival, delay) in first.items():
        state, time, cost = last[key]
        delta = round(cost - delay, 3)
        if status == "finished":
            if state != status or time != arrival or abs(delta) > 0.02:
                raise ValueError(("completed trip changed", key))
        elif delta < -0.02 or (state == "finished" and time < 3600):
            raise ValueError(("inconsistent residual", key, first[key], last[key]))
        else:
            residual.append([key, status, state, delta])
    return residual


def local(job):
    net, signals, downstream = batch.network(job["corridor"])
    reach = job["parameters"].get("reach_m", job["reach"])
    ctx = batch.ControllerContext(job["timing"], {s: net.tl_logics[s]["phases"] for s in signals},
                                  batch.approach_edges(net, signals, reach), downstream, job["flow"])
    return ctx, batch.make_controller(job["family"], job["parameters"], ctx)


def verify(original, prefix):
    for key in ("cohort", "finished", "unfinished", "never_inserted", "teleports", "collisions",
                "signal_violations", "short_all_red", "mean_delay_s"):
        if abs(float(original[key]) - prefix[key]) > (0.001001 if key == "mean_delay_s" else 0):
            raise ValueError((key, original, prefix))


def execute(job):
    folder = CACHE / job["key"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "pair.json"
    if batch.sha(Path(job["routes"])) != job["routes_sha256"]:
        raise ValueError(job["key"])
    fingerprint = hashlib.sha256((job["fingerprint"] + batch.sha(Path(__file__))).encode()).hexdigest()
    if path.exists():
        cache = json.loads(path.read_text())
        if cache["id"] == fingerprint:
            return cache["data"]
    cohort = {v: t for v, t, _ in read_routes(job["routes"]) if 600 <= t < 2400}
    build = local
    if "external" in job:
        from run_cologne import external_controller
        build = external_controller
    first, old = drive(job, *build(job), folder, 3600, cohort)
    if "original" in job:
        verify(job["original"], first)
    last, new = first, old
    if first["finished"] < len(cohort) and not job.get("training"):
        last, new = drive(job, *build(job), folder, 7200, cohort)
        for k in ("teleports", "collisions"):
            if first[k] != last[k]:
                raise ValueError(job["key"])
    data = [first, last, residuals(old, new)]
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"id": fingerprint, "data": data}))
    tmp.replace(path)
    return data


def run(jobs, workers):
    with ProcessPoolExecutor(workers) as pool:
        rows = []
        for i, result in enumerate(pool.map(execute, jobs), 1):
            rows.append(result)
            if i == 1 or i % 25 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)}", flush=True)
    return rows


def export(name, metadata, results):
    runs, tails = [], []
    for row, (first, last, residual) in zip(metadata, results, strict=True):
        runs.append({**row, **first, **{"end_" + k: v for k, v in last.items()}})
        tails.extend(dict(key=row["key"], vehicle=v, initial=start, final=end, extra_s=x)
                     for v, start, end, x in residual)
    write(name + ".csv", runs)
    if tails:
        write(name + "_trips.csv", tails)
