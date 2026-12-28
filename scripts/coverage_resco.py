"""Check if a five-minute spillback warning has support on native multi-signal RESCO.

No intervention. Use the shipped routes, programs and one-hour simulation clock.
"""

import argparse
import hashlib
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

from analyse_information import OUT, save
from run_resco_information import PIN


def warnings(api, origins):
    """Proxy on the first receiving edge, for vehicles approaching a different signal."""
    seen = set()
    for edge, signals in origins.items():
        if not api.edge.getLastStepHaltingNumber(edge):
            continue
        for vehicle in api.edge.getLastStepVehicleIDs(edge):
            if (
                api.vehicle.getSpeed(vehicle) >= 0.1
                or api.vehicle.getLanePosition(vehicle) > 7.5
            ):
                continue
            tls = api.vehicle.getNextTLS(vehicle)
            if tls and tls[0][0] not in signals:
                seen.add(edge)
                break
    return seen


def run(task):
    import libsumo as api

    path, city, seed = task
    net = path / (city + ".net.xml")
    routes = path / (city + ".rou.xml")
    cfg = path / (city + ".sumocfg")
    origins = {}
    for link in ET.parse(net).findall("connection"):
        if link.get("tl") and not link.get("to").startswith(":"):
            origins.setdefault(link.get("to"), set()).add(link.get("tl"))
    start = int(ET.parse(cfg).find("time/begin").get("value"))
    api.start(
        [
            "sumo",
            "-c",
            str(cfg),
            "--seed",
            str(seed),
            "--no-step-log",
            "--duration-log.disable",
        ]
    )
    try:
        if "1.29.0" not in api.getVersion()[1] or api.simulation.getTime() != start:
            raise ValueError("unexpected SUMO version or clock")
        signals = len(api.trafficlight.getIDList())
        if signals < 2:
            raise ValueError("need multiple signals")
        times = edges = teleports = collisions = departed = arrived = 0
        affected = set()
        for t in range(1, 3601):
            api.simulationStep()
            departed += api.simulation.getDepartedNumber()
            arrived += api.simulation.getArrivedNumber()
            teleports += api.simulation.getStartingTeleportNumber()
            collisions += api.simulation.getCollidingVehiclesNumber()
            if t > 300:
                hits = warnings(api, origins)
                times += bool(hits)
                edges += len(hits)
                affected.update(hits)
        return {
            "city": city,
            "seed": seed,
            "signals": signals,
            "departed": departed,
            "arrived": arrived,
            "warning_s": times,
            "warning_edge_s": edges,
            "affected_edges": len(affected),
            "teleports": teleports,
            "colliding_vehicle_counts": collisions,
            "routes_sha256": hashlib.sha256(routes.read_bytes()).hexdigest(),
            "net_sha256": hashlib.sha256(net.read_bytes()).hexdigest(),
        }
    finally:
        api.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resco", type=Path)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    git = ["git", "-C", str(args.resco)]
    if subprocess.check_output(
        [*git, "rev-parse", "HEAD"], text=True
    ).strip() != PIN or subprocess.check_output([*git, "status", "--porcelain"]):
        raise ValueError("expected clean pinned checkout")
    jobs = [
        (args.resco.resolve() / "resco_benchmark/environments" / city, city, seed)
        for city in ("cologne3", "ingolstadt7")
        for seed in range(601, 607)
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        results = list(pool.map(run, jobs))
    save(OUT / "resco_coverage.csv", results)
    print(len(results), "native runs")
