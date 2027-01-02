"""Simulate a busier synthetic street scene in SUMO for the detailed city view.

The regional replay (scripts/bake_regional_traffic.py) spreads about a thousand vehicles over the whole
valley, so many streets look empty. This scene adds invented trips between main roads of the mapped
core. It is for the picture only: demand is synthetic, no count was used, and no result rests on it.

    python scripts/core120_busy.py --net valley_v2.net.xml --out .ktdt_cache/core120/traffic_busy.bin
"""

import argparse
import json
import random
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from itertools import accumulate
from pathlib import Path

ORIGIN = (334488.94, 3066643.29)
BOX = (-5200, -6300, 5600, 2900)  # west, south, east, north of trip ends, metres from the scene origin
SEED, WARM, LENGTH = 1202, 420, 181
KINDS = ("motorcycle", "car", "bus")
WEIGHT = {"primary": 5, "trunk": 5, "secondary": 4, "tertiary": 3, "unclassified": 0.15, "residential": 0.03}
TYPES = (
    '<vType id="car" vClass="passenger" sigma="0.6"/>'
    '<vType id="motorcycle" vClass="motorcycle" length="2.1" width="0.8" minGap="1.2" sigma="0.6" speedFactor="normc(1.05,0.12,0.7,1.5)"/>'
    '<vType id="bus" vClass="bus" length="8.6" width="2.35" accel="1.3" decel="4" maxSpeed="14"/>'
)


def allows(lane, kind):
    allow, deny = lane.get("allow", "").split(), lane.get("disallow", "").split()
    return (not allow or kind in allow or "all" in allow) and kind not in deny and "all" not in deny


def main_edges(net):
    """Edges whose ends lie in the core, with a pick weight; buses only where both directions of use allow them."""
    edges, offset = [], None
    events = ET.iterparse(net, events=("start", "end"))
    root = next(events)[1]
    for action, e in events:
        if action != "end" or e.tag == "lane":
            continue
        if e.tag == "location":
            offset = [float(v) for v in e.get("netOffset").split(",")]
        elif e.tag == "edge" and not e.get("function"):
            kind = (e.get("type") or "").split(".")[-1].removesuffix("_link")
            lanes = [lane for lane in e.findall("lane") if allows(lane, "passenger") and allows(lane, "motorcycle")]
            if lanes and kind in WEIGHT:
                x, y = (float(v) for v in lanes[0].get("shape").split()[0].split(",")[:2])
                x, y = x - offset[0] - ORIGIN[0], y - offset[1] - ORIGIN[1]
                size = float(lanes[0].get("length"))
                if size > 25 and BOX[0] < x < BOX[2] and BOX[1] < y < BOX[3]:
                    bus = kind in ("primary", "trunk", "secondary", "tertiary") and any(allows(lane, "bus") for lane in lanes)
                    near = 4 if abs(x + 500) < 2300 and abs(y + 1200) < 2300 else 1
                    edges.append((e.get("id"), x, y, size**0.5 * WEIGHT[kind] * near, bus))
        e.clear()
        root.clear()
    return edges, offset


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--net", type=Path, required=True)
    parser.add_argument("--heads", type=Path, help="heads.json, to check the signal count")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trips", type=int, default=6000)
    args = parser.parse_args()
    import libsumo as sim
    import sumo

    edges, offset = main_edges(args.net)
    rng = random.Random(SEED)
    pools = {k: [e for e in edges if k != "bus" or e[4]] for k in KINDS}
    sums = {k: list(accumulate(e[3] for e in pool)) for k, pool in pools.items()}
    rows = []
    for _ in range(args.trips):
        kind = rng.choices(KINDS, (70, 26, 4))[0]
        for _ in range(40):
            a, b = (rng.choices(pools[kind], cum_weights=sums[kind])[0] for _ in range(2))
            far = ((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5
            if 900 < far < 5200:
                break
        rows.append((rng.uniform(0, WARM + LENGTH - 20), kind, a[0], b[0]))
    rows.sort()
    with tempfile.TemporaryDirectory() as folder:
        trips, routes = Path(folder) / "busy.trips.xml", Path(folder) / "busy.rou.xml"
        trips.write_text("<routes>" + TYPES + "".join(
            f'<trip id="{i}" depart="{t:.1f}" type="{k}" from="{a}" to="{b}" departLane="best" departSpeed="max" departPos="random"/>'
            for i, (t, k, a, b) in enumerate(rows)) + "</routes>")  # fmt: skip
        tool = Path(sumo.SUMO_HOME) / "bin/duarouter"
        subprocess.run([str(tool), "-n", str(args.net), "-r", str(trips), "-o", str(routes), "--ignore-errors", "--no-warnings",
                        "--no-step-log", "--routing-algorithm", "astar", "--seed", str(SEED), "--weights.random-factor", "1.4"], check=True)  # fmt: skip
        sim.start(["sumo", "-n", str(args.net), "-r", str(routes), "--seed", str(SEED), "--no-step-log", "--no-warnings",
                   "--time-to-teleport", "120", "--lateral-resolution", "0.8", "--collision.action", "warn"])  # fmt: skip
        signals = sorted(sim.trafficlight.getIDList())
        data, crashes, jumps, seen = b"", 0, 0, Counter()
        for t in range(WARM + LENGTH):
            sim.simulationStep()
            crashes += sim.simulation.getCollidingVehiclesNumber()
            jumps += sim.simulation.getStartingTeleportNumber()
            if t < WARM:
                continue
            states = [sim.trafficlight.getRedYellowGreenState(s) for s in signals]
            text = "|".join(states).encode()
            rows = []
            for v in sim.vehicle.getIDList():
                x, y = sim.vehicle.getPosition(v)
                x, y = x - offset[0] - ORIGIN[0], y - offset[1] - ORIGIN[1]
                if -5823 < x < 6176 and -6748 < y < 3331:
                    rows.append(struct.pack("<iffffi", int(v), x, y, sim.vehicle.getAngle(v), sim.vehicle.getSpeed(v),
                                            KINDS.index(sim.vehicle.getTypeID(v))))  # fmt: skip
                    seen[sim.vehicle.getTypeID(v)] += 1
            data += struct.pack("<iii", t, len(text), len(rows)) + text + b"".join(rows)
        arrived = sim.simulation.getMinExpectedNumber()
        sim.close()
    heads = json.loads(args.heads.read_text())["heads"] if args.heads else []
    if heads and max(h["signal"] for h in heads) >= len(signals):
        raise ValueError("Signal heads do not match this network")
    args.out.write_bytes(b"KTB1" + struct.pack("<i", LENGTH) + data)
    print(json.dumps(dict(seed=SEED, trips=args.trips, edges=len(edges), signals=len(signals), frames=LENGTH,
                          vehicles_per_frame={k: round(n / LENGTH) for k, n in seen.items()}, collisions_reported=crashes,
                          teleports=jumps, still_expected=arrived, bytes=args.out.stat().st_size)))  # fmt: skip


if __name__ == "__main__":
    main()
