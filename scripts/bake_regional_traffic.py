"""Generate a separate, synthetic regional SUMO replay using the verified v2 network."""
from collections import defaultdict, Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/".ktdt_cache/simlib")]
from ktdt.bake_replay import bake

NET = ROOT/"data/derived/valley_sumonet_v2/valley_v2.net.xml"
CACHE = ROOT/".ktdt_cache/explorer"
OUT = ROOT/"unity/KTDT/Assets/StreamingAssets/regional.ktdt"
SEED = 221
CORRIDOR = {"313286659", "durbar_marg", "31151322", "296319783"}


def allowed(lane):
    allow = lane.get("allow", "all").split()
    denied = lane.get("disallow", "").split()
    return all(("all" in allow or k in allow) and k not in denied and "all" not in denied
               for k in ("passenger", "motorcycle"))


def network():
    lengths, lanes, positions = {}, set(), {}
    before, after, turns = defaultdict(list), defaultdict(list), defaultdict(list)
    events = ET.iterparse(NET, events=("start", "end"))
    root = next(events)[1]
    for action, e in events:
        if action != "end" or e.tag == "lane":
            continue
        if e.tag == "location":
            offset = list(map(float, e.get("netOffset").split(",")))
        elif e.tag == "edge" and not e.get("function"):
            for lane in e.findall("lane"):
                if allowed(lane):
                    lengths[e.get("id")] = float(lane.get("length"))
                    lanes.add(lane.get("id"))
        elif e.tag == "junction" and not e.get("id").startswith(":"):
            positions[e.get("id")] = [float(e.get("x")), float(e.get("y"))]
        elif e.tag == "connection" and e.get("dir") not in ("t", "T"):
            a, b = e.get("from"), e.get("to")
            if a+"_"+e.get("fromLane") in lanes and b+"_"+e.get("toLane") in lanes:
                before[b].append(a)
                after[a].append(b)
                if e.get("tl"):
                    turns[e.get("tl")].append((a, b))
        e.clear()
        root.clear()
    return lengths, before, after, turns, positions, offset


def extend(start, graph, lengths, seen, rng):
    path = []
    distance = lengths[start]
    while distance < 450:
        choices = [e for e in graph[start] if e not in seen]
        if not choices:
            break
        start = rng.choice(choices)
        seen.add(start)
        path.append(start)
        distance += lengths[start]
    return path


def main():
    import libsumo as sim
    CACHE.mkdir(parents=True, exist_ok=True)
    with NET.open("rb") as f:
        network_hash = hashlib.file_digest(f, "sha256").hexdigest()
    if network_hash != json.loads(NET.with_name("build_manifest.json").read_text())["net_sha256"]:
        raise ValueError("network hash mismatch")
    lengths, before, after, turns, positions, offset = network()
    rng = random.Random(SEED)
    routes = CACHE/"regional.rou.xml"
    demand = ET.Element("routes")
    ET.SubElement(demand, "vType", id="car", vClass="passenger")
    ET.SubElement(demand, "vType", id="motorcycle", vClass="motorcycle", length="2.1", width=".8")
    count = 0
    timetable = sorted((start+rng.randrange(12), signal) for start in range(0, 300, 12)
                       for signal in sorted(turns))
    for depart, signal in timetable:
        a, b = rng.choice(turns[signal])
        seen = {a, b}
        path = (extend(a, before, lengths, seen, rng)[::-1] + [a,b] +
                extend(b, after, lengths, seen, rng))
        vehicle = ET.SubElement(demand, "vehicle", id=str(count), depart=str(depart),
                                type=rng.choice(["car", "motorcycle"]), departLane="best")
        ET.SubElement(vehicle, "route", edges=" ".join(path))
        count += 1
    ET.ElementTree(demand).write(routes, encoding="utf-8")
    print("Trips", count, "signal targets", len(turns))
    sim.start(["sumo", "-n", str(NET), "-r", str(routes), "--seed", str(SEED),
               "--no-step-log", "--error-log", str(CACHE/"regional-sumo.log")])
    frames, touched, seen_ids = [], Counter(), set()
    moving = Counter()
    teleports = collisions = 0
    try:
        signals = sorted(sim.trafficlight.getIDList())
        lanes = {s: sorted(set(sim.trafficlight.getControlledLanes(s))) for s in signals}
        inside = {link[2]: s for s in signals for group in sim.trafficlight.getControlledLinks(s)
                  for link in group if link[2]}
        for step in range(1,302):
            sim.simulationStep()
            teleports += sim.simulation.getStartingTeleportNumber()
            collisions += sim.simulation.getCollidingVehiclesNumber()
            if step < 181:
                continue
            vehicles = []
            for v in sim.vehicle.getIDList():
                x, y = sim.vehicle.getPosition(v)
                vehicles.append([int(v), x, y, sim.vehicle.getAngle(v), sim.vehicle.getSpeed(v),
                                 sim.vehicle.getTypeID(v)])
                lane = sim.vehicle.getLaneID(v)
                if lane in inside:
                    touched[inside[lane]] += 1
                    if vehicles[-1][4] > 1:
                        moving[inside[lane]] += 1
                seen_ids.add(v)
            frames.append(dict(time=step, vehicles=vehicles,
                               states=[sim.trafficlight.getRedYellowGreenState(s) for s in signals],
                               queues=[sum(sim.lane.getLastStepHaltingNumber(l) for l in lanes[s]) for s in signals],
                               exits=sim.simulation.getArrivedNumber()))
    finally:
        sim.close()
    source = CACHE/"regional.json.gz"
    data = dict(version=1, signals=signals, offset=offset, demand="Synthetic approach trips, seed 221",
                runs={"regional": dict(frames=frames)})
    source.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    if len(set(touched)-CORRIDOR) < 2 or not all(f["vehicles"] for f in frames):
        raise ValueError("insufficient regional coverage")
    bake(source, None, OUT, controller="regional")
    stats = dict(network_sha256=network_hash, seed=SEED, scheduled=count, frame_count=len(frames),
                 distinct_vehicles=len(seen_ids), samples=sum(len(f["vehicles"]) for f in frames),
                 signal_count=len(signals), signals_with_internal_lane_samples=len(touched),
                 beyond_corridor=len(set(touched)-CORRIDOR), teleports=teleports,
                 moving_beyond_corridor=len(set(moving)-CORRIDOR), moving_internal_samples=moving,
                 colliding_vehicle_samples=collisions, internal_lane_samples=touched,
                 local_centres={s: [round(x-o-base,2) for x,o,base in zip(positions[s],offset,[334488.94,3066643.29])]
                                for s in touched if s in positions},
                 replay_sha256=hashlib.sha256(OUT.read_bytes()).hexdigest())
    (CACHE/"regional.json").write_text(json.dumps(stats, indent=2)+"\n")
    print("Signals with internal-lane samples",len(touched), "teleports", teleports, "collisions", collisions)


if __name__ == "__main__":
    main()
