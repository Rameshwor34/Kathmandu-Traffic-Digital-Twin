"""Record one published R2 draw under two controllers for the Unity explorer.

The case is chosen for contrast: among the 64 high-tier runs toward centre at 2,000 veh/h, the
one with the largest max-pressure minus actuated delay. It is an extreme, not a typical run.
Each recording must reproduce its published metrics before it is packed. Demand is synthetic.
"""
import argparse
import gzip
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
import run_r2  # noqa: E402
from analyse_robustness import read  # noqa: E402
from ktdt.bake_replay import bake  # noqa: E402
from traffic_twin.experiments.subnet import find_gateways  # noqa: E402
from traffic_twin.robustness import batch, settings as st  # noqa: E402
from traffic_twin.sumo.net_audit import parse_sumo_net  # noqa: E402

TIER, PATTERN, LEVEL = "high", "to_centre", 2000
START, END = 2220, 2400
ARMS = ("actuated", "max_pressure")


def choose(rows):
    """(draw, seed) with the largest gap, from the published run table."""
    delay = {}
    for r in rows:
        if (r["pattern"], int(r["level_veh_h"])) == (PATTERN, LEVEL):
            delay[int(r["draw"]), int(r["seed"]), r["arm"]] = float(r["mean_delay_s"])
    keys = {k[:2] for k in delay}
    return max(keys, key=lambda k: delay[(*k, "max_pressure")] - delay[(*k, "actuated")]), len(keys)


class Recorder:
    def __init__(self, controller, approaches):
        self.controller, self.approaches, self.frames = controller, approaches, []

    def start(self, conn, signals):
        self.signals = signals
        self.controller.start(conn, signals)

    def step(self, conn, time):
        if START <= time <= END:
            get = conn.vehicle
            vehicles = []
            for name in sorted(get.getIDList()):
                x, y = get.getPosition(name)
                if x < -1e6:  # being teleported, so not on any road
                    continue
                vehicles.append([int(name[1:]), round(x, 1), round(y, 1), round(get.getAngle(name)),
                                 round(max(0.0, get.getSpeed(name)), 2), get.getTypeID(name)])
            self.frames.append(dict(
                time=int(time), vehicles=vehicles, exits=conn.simulation.getArrivedNumber(),
                queues=[sum(conn.edge.getLastStepHaltingNumber(e) for e in self.approaches[s])
                        for s in self.signals],
                states=[conn.trafficlight.getRedYellowGreenState(s) for s in self.signals]))
        self.controller.step(conn, time)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=batch.ROOT / "unity/KTDT/Assets/StreamingAssets")
    args = parser.parse_args()
    published = read(run_r2.OUT / f"runs_{TIER}.csv")
    (draw, seed), pool = choose(published)
    study = batch.load_study("r1")
    config = yaml.safe_load((batch.ROOT / "configs/robustness/r2.yaml").read_text(encoding="utf-8"))
    net, signals, _ = batch.network(study.plan.corridor)
    gateways = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    item = next(i for i in run_r2.sample(study, config, gateways, TIER)
                if (i["pattern"], i["level"], i["draw"]) == (PATTERN, LEVEL, draw))
    run_r2.write_draw((study, item, gateways))
    chosen = json.loads((run_r2.R1 / "selection.json").read_text(encoding="utf-8"))["families"]
    settings = {f: st.make(f, chosen[f]["global"]["values"]) for f in st.FAMILIES}
    approaches = batch.approach_edges(net, signals, study.plan.queue_reach_m)
    offset = [float(v) for v in ET.parse(
        batch.NET).find("location").get("netOffset").split(",")]
    original, runs = batch.make_controller, {}
    for job, head in run_r2.jobs_for(study, [item], settings, batch.design_shares(study), ("replay", "replay")):
        if head["seed"] != seed or head["arm"] not in ARMS:
            continue
        kept = []

        def wrapped(kind, parameters, context):
            kept.append(Recorder(original(kind, parameters, context), approaches))
            return kept[-1]

        batch.make_controller = wrapped
        job["folder"] = str(batch.CACHE / "paper_replay" / head["arm"])
        try:
            row = batch.execute(job)
        finally:
            batch.make_controller = original
        want = next(r for r in published if (r["pattern"], int(r["level_veh_h"]), int(r["seed"]), r["arm"])
                    == (PATTERN, LEVEL, seed, head["arm"]))
        wrong = [k for k in want if k in row and k not in ("seed", "pattern", "level_veh_h") and str(row[k]) != want[k]]
        if wrong or len(kept[0].frames) != END - START + 1:
            raise ValueError(f"{head['arm']} does not reproduce R2: {wrong}")
        runs["paper_" + head["arm"]] = dict(frames=kept[0].frames, delay=row["mean_delay_s"])
    label = (f"SYNTHETIC. R2 high tier, {PATTERN} {LEVEL} veh/h nominal, draw {draw}, seed {seed}. "
             f"Largest gap of {pool} runs. Mean delay: " + ", ".join(
                 f"{k[6:]} {v['delay']:.1f} s" for k, v in runs.items()))
    scene = dict(version=1, demand=label, signals=signals, offset=offset, runs=runs)
    source = batch.CACHE / "paper_replay/scene.json.gz"
    source.write_bytes(gzip.compress(json.dumps(scene, allow_nan=False, separators=(",", ":")).encode(), mtime=0))
    print(label)
    for name in runs:
        bake(source, None, args.out / f"{name}.ktdt", name)


if __name__ == "__main__":
    main()
