"""In-process SUMO runner for movement-level controllers, using S8 measurements."""
import sys
from types import SimpleNamespace
import re

from dqn_study import ROOT, NET, SWEEP, inputs, sha
from traffic_twin.experiments.controllers import ActuatedController
from traffic_twin.experiments.runner import cohort_metrics, load_growth, read_routes, SafetyMonitor

WORK = ROOT / ".ktdt_cache/movement"
REPLICATION_SEEDS = range(401, 413)
sys.path.insert(0, str(ROOT / ".ktdt_cache/simlib"))


def actuate(conn, signals, ctx, gap=3, profile=None):
    class Light:
        getIDList = staticmethod(conn.trafficlight.getIDList)
        Phase = conn.trafficlight.Phase
        setProgramLogic = staticmethod(conn.trafficlight.setProgramLogic)
        setProgram = staticmethod(conn.trafficlight.setProgram)

        @staticmethod
        def Logic(name, kind, start, phases, params):
            if profile:
                bounds = next(profile)
                for i, (lower, upper) in enumerate(bounds):
                    phase = phases[3*i]
                    phase.duration = phase.minDur = lower
                    phase.maxDur = upper
            logic = conn.trafficlight.Logic(name, kind, start, phases)
            logic.subParameter = params
            return logic
    ActuatedController({"max_gap_s": gap, "detector_gap_s": 2}, ctx).start(
        SimpleNamespace(trafficlight=Light), signals)


def prepare(seeds=(103, 104, 105), levels=(1500, 2500, 3000)):
    from traffic_twin.experiments.demand import generate_demand, write_routes
    from traffic_twin.experiments.subnet import find_gateways
    from train_m18 import parse_sumo_net
    plan, _, net, *_ = inputs(SWEEP)
    parent = parse_sumo_net(ROOT / "data/derived/valley_sumonet_v2/valley_v2.net.xml")
    gates = find_gateways(parent, net, list(plan.gateway_weight))
    patterns = {r.pattern.name: r.pattern for r in plan.runs}
    for seed in seeds:
        for pattern in patterns.values():
            for level in levels:
                demand = f"{pattern.name}_{level:05}/seed_{seed:04}"
                path = WORK / "demand" / demand / "routes.rou.xml"
                path.parent.mkdir(parents=True, exist_ok=True)
                trips = generate_demand(net, gates, pattern, plan.gateway_weight,
                                        vehicles_per_hour=level, duration_s=plan.timeline.end, seed=seed)
                write_routes(NET, trips, path)
                print(demand, flush=True)


def route(demand):
    seed = int(demand[-4:])
    if seed in (103, 104, 105, 301, 302, 303, 304) or seed in REPLICATION_SEEDS:
        return WORK / "demand" / demand / "routes.rou.xml"
    plan, rows, *_ = inputs(SWEEP)
    path = ROOT / ".ktdt_cache/experiments" / plan.id / "demand" / demand / "routes.rou.xml"
    pattern, level = demand.split("/")[0].rsplit("_", 1)
    matched = [r for r in rows if (r["pattern"], int(r["level_veh_h"]), int(r["seed"])) ==
               (pattern, int(level), seed)]
    if len(matched) != 5 or {r["routes_sha256"] for r in matched} != {sha(path)}:
        raise ValueError(demand)
    return path


def run(demand, label, policy, network=NET):
    import libsumo as sim
    plan, _, _, signals, ctx = inputs(SWEEP)
    if sim.getVersion()[1] != "SUMO 1.29.0":
        raise ValueError("SUMO version mismatch")
    path = route(demand)
    work = WORK / label / demand
    work.mkdir(parents=True, exist_ok=True)
    trip = work / "tripinfo.xml"
    log = work / "sumo.log"
    monitor = SafetyMonitor(plan.signal_timing)
    begin, end = plan.timeline.window
    arrivals = events = collisions = queues = full = 0
    loads = []
    sim.start(["sumo", "-n", str(network), "-r", str(path), "--seed", str(int(demand[-4:])),
               "--end", str(plan.timeline.end), "--time-to-teleport", "300",
               "--tripinfo-output", str(trip), "--tripinfo-output.write-unfinished",
               "--no-step-log", "--error-log", str(log)])
    try:
        policy.start(sim, signals)
        for now in range(1, plan.timeline.end+1):
            sim.simulationStep()
            for s in signals:
                monitor.observe(s, sim.trafficlight.getRedYellowGreenState(s))
            loads.append(sim.vehicle.getIDCount()+len(sim.simulation.getPendingVehicles()))
            policy.step(sim, now)
            starts = sim.simulation.getStartingTeleportNumber()
            full += starts
            if begin < now <= end:
                arrivals += sim.simulation.getArrivedNumber()
                events += starts
                collisions += sim.simulation.getCollidingVehiclesNumber()
                queues += sum(sim.edge.getLastStepHaltingNumber(e)
                              for edges in ctx.approaches.values() for e in edges)
    finally:
        sim.close()
    if monitor.violations or monitor.short_all_red:
        raise ValueError((monitor.violations, monitor.short_all_red))
    warnings = [line for line in log.read_text().splitlines() if "Teleporting vehicle" in line]
    times = [float(re.search(r"time=([0-9.]+)\.$", line).group(1)) for line in warnings]
    if full != len(times) or events != sum(begin <= t < end for t in times):
        raise ValueError("teleport log mismatch")
    departures = {v: t for v, t, _ in read_routes(path)}
    row = cohort_metrics(departures, trip, plan.timeline)
    row.update(demand=demand, routes_sha256=sha(path), teleports=events, full_teleports=full,
               mean_queue_veh=round(queues/plan.timeline.measure_s, 3),
               throughput_veh_h=round(arrivals*3600/plan.timeline.measure_s, 1),
               collisions=collisions, load_growth=round(load_growth(loads, begin), 3))
    print(label, demand, row["mean_delay_s"], events, full, row["unfinished"], flush=True)
    return row


if __name__ == "__main__":
    prepare()
