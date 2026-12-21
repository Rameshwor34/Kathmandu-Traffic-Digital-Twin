"""Generate a separate, synthetic regional SUMO replay using the verified v2 network."""
from collections import defaultdict, Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys
import struct
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"src"), str(ROOT/".ktdt_cache/simlib")]
from ktdt.bake_replay import bake

NET = ROOT/"data/derived/valley_sumonet_v2/valley_v2.net.xml"
CACHE = ROOT/".ktdt_cache/explorer"
OUT = ROOT/"unity/KTDT/Assets/StreamingAssets/regional.ktdt"
SEED = 221
CORRIDOR = {"313286659", "durbar_marg", "31151322", "296319783"}


def allowed(lane, classes=("passenger", "motorcycle")):
    allow = lane.get("allow", "all").split()
    denied = lane.get("disallow", "").split()
    return all(("all" in allow or k in allow) and k not in denied and "all" not in denied
               for k in classes)


def network():
    lengths, lanes, positions = {}, {}, {}
    bus_lanes, bus_edges = set(), defaultdict(list)
    curb = {}
    approaches = {}
    corridors = defaultdict(list)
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
                if (e.get("type") in ("highway.primary", "highway.secondary", "highway.trunk", "highway.tertiary")
                        and allowed(lane, ("bus",)) and allowed(lane)):
                    bus_lanes.add(lane.get("id"))
                    if lane.get("index")=="0":
                        curb[e.get("id")] = lane.get("shape"),float(lane.get("length"))
                if allowed(lane):
                    lengths[e.get("id")] = float(lane.get("length"))
                    lanes[lane.get("id")] = lane.get("shape")
                    if lane.get("index") == "0" and float(lane.get("length")) >= 45 and e.get("type") in (
                            "highway.primary", "highway.secondary", "highway.tertiary", "highway.trunk",
                            "highway.unclassified", "highway.residential"):
                        x, y = map(float, lane.get("shape").split()[0].split(",")[:2])
                        corridors[int(x//1000),int(y//1000)].append(e.get("id"))
        elif e.tag == "junction" and not e.get("id").startswith(":"):
            positions[e.get("id")] = [float(e.get("x")), float(e.get("y"))]
        elif e.tag == "connection" and e.get("dir") not in ("t", "T"):
            a, b = e.get("from"), e.get("to")
            if a+"_"+e.get("fromLane") in bus_lanes and b+"_"+e.get("toLane") in bus_lanes:
                bus_edges[a].append((e.get("dir") == "s", b))
            if a+"_"+e.get("fromLane") in lanes and b+"_"+e.get("toLane") in lanes:
                before[b].append(a)
                after[a].append(b)
                if e.get("tl"):
                    turns[e.get("tl")].append((a, b))
                    # One illustrative head per incoming edge. Prefer a straight movement.
                    key = (e.get("tl"), a)
                    candidate = (e.get("dir") != "s", int(e.get("linkIndex")))
                    if key not in approaches or candidate < approaches[key]:
                        approaches[key] = candidate
        e.clear()
        root.clear()
    heads = []
    for (signal, edge), (_, link) in sorted(approaches.items()):
        if edge+"_0" not in lanes:
            continue
        a,b = [list(map(float, p.split(",")[:2])) for p in lanes[edge+"_0"].split()[-2:]]
        dx, dz = b[0]-a[0], b[1]-a[1]
        length = (dx*dx+dz*dz)**.5
        if length < .01:
            continue
        # Left-hand traffic. Lane 0 is at the left edge of the carriageway.
        heads.append(dict(signal=signal, link=link,
                          x=b[0]-offset[0]-334488.94-2*dz/length,
                          z=b[1]-offset[1]-3066643.29+2*dx/length,
                          dx=dx/length, dz=dz/length))
    return lengths, before, after, turns, positions, offset, heads, corridors, bus_edges, curb


def bus_routes(graph, lengths):
    """Seed longer, predominantly straight runs on the arterial bus-permitted graph."""
    rng = random.Random(SEED+2)
    starts = sorted(edge for edge in graph if lengths[edge] >= 60)
    rng.shuffle(starts)
    count = 0
    for edge in starts:
        route = [edge]
        distance = lengths[edge]
        while distance < 2400:
            choices = [(straight,b) for straight,b in graph.get(route[-1],()) if b not in route]
            if not choices:
                break
            edge = rng.choice([b for straight,b in choices if straight] or [b for _,b in choices])
            route.append(edge)
            distance += lengths[edge]
        if distance >= 1500:
            yield count*3, route
            count += 1
            if count == 100:
                break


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


def place_heads(heads):
    """Keep illustrative signal poles off the visible asphalt around each stop line."""
    import numpy as np
    import shapely as shp
    from bake_explorer import X0, Z0

    centres = np.array([[h["x"], h["z"]] for h in heads])
    nearby = shp.STRtree(shp.points(centres))
    pieces = []
    with (OUT.parent/"Valley"/"streets.bin").open("rb") as f:
        magic, batches = struct.unpack("<4si", f.read(8))
        if magic != b"KTR1":
            raise ValueError("missing regional streets")
        for _ in range(batches):
            code, kind, n = struct.unpack("<3i", f.read(12))
            tile = shp.box(X0+(code%42)*960-60, Z0-(code//42+1)*960-60,
                           X0+(code%42+1)*960+60, Z0-(code//42)*960+60)
            if kind or not len(nearby.query(tile)):
                f.seek(n*32, 1)
                continue
            quads = np.fromfile(f, dtype="<f4", count=8*n).reshape(-1, 4, 2)
            ids = nearby.query(shp.points(quads[:,0]), predicate="dwithin", distance=45)[0]
            pieces.append(quads[np.unique(ids)])
    triangles = np.concatenate(pieces)[:,[0,1,2,2,1,3]].reshape(-1,3,2)
    asphalt = shp.STRtree(shp.polygons(triangles))
    shifts = sorted((side+back, side, back) for side in np.arange(0,8,.25) for back in range(9))
    result = []
    for h, p in zip(heads, centres):
        left = np.array([-h["dz"],h["dx"]])
        forward = np.array([h["dx"],h["dz"]])
        candidates = np.array([p+left*side-forward*back for _,side,back in shifts])
        occupied = asphalt.query(shp.points(candidates), predicate="dwithin", distance=.23)[0]
        free = np.setdiff1d(np.arange(len(candidates)),occupied)
        if not len(free):
            continue
        h["x"], h["z"] = candidates[free[0]]
        result.append(h)
    return result


def spread_routes(corridors, before, after, lengths):
    """Distribute additional local trips independently of the signal demand seed."""
    rng = random.Random(SEED+1)
    for cell in sorted(corridors):
        edges = [a for a in corridors[cell] if before[a] and after[a]]
        if not edges:
            continue
        for start in range(0, 300, 30):
            a = rng.choice(edges)
            seen = {a}
            path = extend(a, before, lengths, seen, rng)[::-1]+[a]+extend(a, after, lengths, seen, rng)
            if len(path) >= 3 and sum(lengths[e] for e in path) >= 300:
                yield start+rng.randrange(30), path, rng.choice(["car", "motorcycle"])


def main():
    import libsumo as sim
    CACHE.mkdir(parents=True, exist_ok=True)
    with NET.open("rb") as f:
        network_hash = hashlib.file_digest(f, "sha256").hexdigest()
    if network_hash != json.loads(NET.with_name("build_manifest.json").read_text())["net_sha256"]:
        raise ValueError("network hash mismatch")
    from transit_stops import nodes, match, calls
    lengths, before, after, turns, positions, offset, heads, corridors, bus_edges, curb = network()
    matches = match(curb,offset,nodes())
    rng = random.Random(SEED)
    routes = CACHE/"regional.rou.xml"
    demand = ET.Element("routes")
    ET.SubElement(demand, "vType", id="car", vClass="passenger")
    ET.SubElement(demand, "vType", id="motorcycle", vClass="motorcycle", length="2.1", width=".8")
    ET.SubElement(demand, "vType", id="bus", vClass="bus", length="8.6", width="2.35",
                  accel="1.3", decel="4", maxSpeed="14")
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
    signal_trips = count
    for depart, path, kind in spread_routes(corridors, before, after, lengths):
        vehicle = ET.SubElement(demand, "vehicle", id=str(count), depart=str(depart),
                                type=kind, departLane="best")
        ET.SubElement(vehicle, "route", edges=" ".join(path))
        count += 1
    distributed = count-signal_trips
    scheduled = {}
    platforms = {}
    for depart, path in bus_routes(bus_edges,lengths):
        vehicle = ET.SubElement(demand, "vehicle", id=str(count), depart=str(depart),
                                type="bus", departLane="best")
        ET.SubElement(vehicle, "route", edges=" ".join(path))
        for edge,stop in calls(path,matches,lengths):
            ET.SubElement(vehicle,"stop",lane=edge+"_0",endPos=str(stop["end"]),duration="12")
            scheduled[str(count),edge+"_0"] = stop["node"]
            platforms[stop["node"]] = stop
        count += 1
    demand[3:] = sorted(demand[3:], key=lambda v: int(v.get("depart")))
    ET.ElementTree(demand).write(routes, encoding="utf-8")
    print("Trips", count, "signal targets", len(turns))
    sim.start(["sumo", "-n", str(NET), "-r", str(routes), "--seed", str(SEED),
               "--no-step-log", "--error-log", str(CACHE/"regional-sumo.log")])
    frames, touched, seen_ids = [], Counter(), set()
    moving = Counter()
    coverage = set()
    dwell = []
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
                if vehicles[-1][4] > 1:
                    coverage.add((int(x//1000), int(y//1000)))
                lane = sim.vehicle.getLaneID(v)
                if (v,lane) in scheduled and sim.vehicle.getStopState(v)&1:
                    dwell.append(dict(frame=step-181,vehicle=v,node=scheduled[v,lane]))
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
    buses = {v[0] for f in frames for v in f["vehicles"] if v[5]=="bus"}
    moving_buses = {v[0] for f in frames for v in f["vehicles"] if v[5]=="bus" and v[4]>1}
    if not moving_buses or not dwell or collisions or teleports:
        raise ValueError(f"Moving buses {len(moving_buses)}, collisions {collisions}, teleports {teleports}")
    data = dict(version=1, signals=signals, offset=offset, demand="Synthetic approaches, local trips and buses, seeds 221/222/223",
                runs={"regional": dict(frames=frames)})
    source.write_bytes(gzip.compress(json.dumps(data).encode(), mtime=0))
    if len(set(touched)-CORRIDOR) < 2 or not all(f["vehicles"] for f in frames):
        raise ValueError("insufficient regional coverage")
    bake(source, None, OUT, controller="regional")
    # Preserve the mapped node for auditing. Display the sign clear of rendered asphalt.
    for sign in place_heads([dict(stop) for stop in platforms.values()]):
        platforms[sign["node"]].update(signX=sign["x"], signZ=sign["z"])
    (OUT.parent/"Valley"/"stops.json").write_text(json.dumps(dict(stops=list(platforms.values()),dwell=dwell)))
    heads = place_heads(heads)
    for head in heads:
        head["signal"] = signals.index(head["signal"])
        if any(head["link"] >= len(f["states"][head["signal"]]) for f in frames):
            raise ValueError("missing signal movement")
    (OUT.parent/"Valley"/"heads.json").write_text(json.dumps(dict(heads=heads), indent=2))
    stats = dict(signal_heads=len(heads), network_sha256=network_hash, seed=SEED, scheduled=count, frame_count=len(frames),
                 signal_trips=signal_trips, distributed_trips=distributed, moving_km_cells=len(coverage),
                 bus_trips=count-signal_trips-distributed, buses=len(buses), moving_buses=len(moving_buses),
                 scheduled_calls=len(scheduled), stop_nodes=len(platforms), dwell_samples=len(dwell),
                 observed_calls=len({(s["vehicle"],s["node"]) for s in dwell}),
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
