"""Export a synchronized, metric-checked SUMO replay for the S10 viewer."""
import gzip
import json
import xml.etree.ElementTree as ET

from run_experiments import ROOT, sumo_version
from traffic_twin.experiments.controllers import ControllerContext, make_controller
from traffic_twin.experiments.demand import expected_movement_flow
from traffic_twin.experiments.plan import load_plan
from traffic_twin.experiments.runner import approach_edges, run_once
from traffic_twin.study import SWEEP, results, sha
from traffic_twin.sumo.corridor import load_corridor, verify_corridor
from traffic_twin.sumo.net_audit import parse_sumo_net
from traffic_twin.sumo.traci_runner import load_traci
from traffic_twin.experiments.subnet import Gateway

START, END = 1800, 1920
DEMAND = "balanced_03000/seed_0201"
NET = ROOT / "data/derived/s6_subnet/corridor.net.xml"
WORK = ROOT / ".ktdt_cache/experiments/s10"
TARGET = ROOT / "viewer/data/corridor.json.gz"


class Recorder:
    def __init__(self, controller, approaches):
        self.controller = controller
        self.approaches = approaches
        self.frames = []
        self.constants = load_traci().constants

    def start(self, conn, signals):
        self.controller.start(conn, signals)
        self.signals = signals

    def step(self, conn, time):
        c = self.constants
        origin = self.signals[0]
        if time == START - 1:
            conn.junction.subscribeContext(origin, c.CMD_GET_VEHICLE_VARIABLE, 3000,
                                           (c.VAR_POSITION, c.VAR_ANGLE, c.VAR_SPEED, c.VAR_TYPE))
        if START <= time <= END:
            vehicles = []
            for name, data in sorted(conn.junction.getContextSubscriptionResults(origin).items()):
                x, y = data[c.VAR_POSITION]
                vehicles.append([int(name[1:]), round(x, 1), round(y, 1), round(data[c.VAR_ANGLE]),
                                 round(data[c.VAR_SPEED], 2), data[c.VAR_TYPE]])
            edges = conn.edge.getAllSubscriptionResults()
            lights = conn.trafficlight.getAllSubscriptionResults()
            self.frames.append(dict(
                time=int(time), vehicles=vehicles, exits=conn.simulation.getArrivedNumber(),
                queues=[sum(edges[e][c.LAST_STEP_VEHICLE_HALTING_NUMBER] for e in self.approaches[s])
                        for s in self.signals],
                states=[lights[s][c.TL_RED_YELLOW_GREEN_STATE] for s in self.signals]))
        if time == END:
            conn.junction.unsubscribeContext(origin, c.CMD_GET_VEHICLE_VARIABLE, 3000)
        self.controller.step(conn, time)


def geometry(signals):
    import geopandas as gpd

    tree = ET.parse(NET)
    dx, dy = map(float, tree.find("location").get("netOffset").split(","))
    buildings = gpd.read_parquet(ROOT / "data/derived/s4_geodata/buildings/buildings.parquet")
    if buildings.crs.to_epsg() != 32645:
        raise ValueError("unexpected building CRS")
    local = buildings.cx[6500-dx:8650-dx, 12850-dy:13900-dy].explode(index_parts=False)
    footprints = []
    for shape, height in zip(local.geometry, local.render_height_m):
        if shape.geom_type == "Polygon":
            ring = [[round(x+dx, 1), round(y+dy, 1)] for x, y in shape.simplify(.6).exterior.coords]
            footprints.append([round(height, 1), ring])
    roads = []
    for edge in tree.findall("edge"):
        if edge.get("function") == "internal":
            continue
        for lane in edge.findall("lane"):
            roads.append([list(map(float, pair.split(","))) for pair in lane.get("shape").split()])
    junctions = []
    for signal in signals:
        node = tree.find(f"junction[@id='{signal}']")
        junctions.append([float(node.get("x")), float(node.get("y"))])
    return dict(offset=[dx, dy], roads=roads, buildings=footprints, junctions=junctions)


def main():
    plan = load_plan(SWEEP)
    rows, manifest = results(SWEEP)
    published = json.loads((ROOT / "research/results/s8/manifest.json").read_text())
    if (sha(NET) != published["subnet_sha256"] or sumo_version() != published["sumo_version"]
            or manifest["runs_csv_sha256"] != published["runs_csv_sha256"]):
        raise ValueError("S8 inputs differ")
    net = parse_sumo_net(NET)
    corridor = load_corridor(ROOT / plan.corridor)
    signals = [j["id"] for j in corridor["junctions"]]
    checked = verify_corridor(net, corridor)
    if checked["problems"]:
        raise ValueError(checked["problems"])
    runs = [r for r in plan.runs if r.demand_id == DEMAND]
    routes = WORK.parent / plan.id / "demand" / DEMAND / "routes.rou.xml"
    gateways = [Gateway(**g) for g in manifest["gateways"]]
    shares = expected_movement_flow(NET, net, gateways, runs[0].pattern, plan.gateway_weight,
                                    signals, WORK / "design.rou.xml")
    approaches = approach_edges(net, signals, plan.queue_reach_m)
    context = ControllerContext(
        timing=plan.signal_timing, programs={s: net.tl_logics[s]["phases"] for s in signals},
        approaches=approaches, downstream={(l["from"], l["edges"][0]): (l["to"], l["edges"][-1])
                                           for l in checked["links"]},
        expected_flow={s: {m: v*runs[0].level for m, v in moves.items()} for s, moves in shares.items()})
    scene = dict(version=1, demand=DEMAND, signals=signals, routes=sha(routes), network=sha(NET),
                 source=published["runs_csv_sha256"], runs={})
    for run in runs:
        name = run.controller.name
        row = next(r for r in rows if r["controller"] == name and r["pattern"] == run.pattern.name
                   and int(r["seed"]) == run.seed and int(r["level_veh_h"]) == run.level)
        if row["routes_sha256"] != scene["routes"]:
            raise ValueError("route mismatch")
        recorder = Recorder(make_controller(run.controller.kind, run.controller.parameters, context),
                            approaches)
        metrics = run_once(net_path=NET, net=net, routes_path=routes, controller=recorder,
                           signals=signals, timeline=plan.timeline, seed=run.seed, workdir=WORK / name,
                           timing=plan.signal_timing, queue_reach_m=plan.queue_reach_m,
                           time_to_teleport_s=plan.time_to_teleport_s)
        for key in metrics.keys() & row.keys():
            if str(metrics[key]) != row[key]:
                raise ValueError(f"{name} differs from S8 on {key}")
        if [f["time"] for f in recorder.frames] != list(range(START, END+1)):
            raise ValueError("incomplete recording")
        scene["runs"][name] = dict(frames=recorder.frames, delay=metrics["mean_delay_s"],
                                   throughput=metrics["throughput_veh_h"])
        print(name, len(recorder.frames), metrics["mean_delay_s"], flush=True)
    scene.update(geometry(signals))
    payload = json.dumps(scene, allow_nan=False, separators=(",", ":")).encode()
    temp = TARGET.with_suffix(".tmp")
    temp.write_bytes(gzip.compress(payload, compresslevel=6, mtime=0))
    temp.replace(TARGET)
    print(TARGET, sha(TARGET))


if __name__ == "__main__":
    main()
