"""Isolate a hypothetical receiving-lane change at priority junction 5283285602."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
import subprocess
import xml.etree.ElementTree as ET

from movement_dqn import Movement, cases
from movement_runs import NET, WORK, ROOT, SWEEP, actuate, inputs, run, sha
from train_m18 import load_corridor, verify_corridor
from traffic_twin.experiments.controllers import MaxPressureController
from traffic_twin.sumo.netconvert import find_netconvert, strip_generation_header, _tool_environment

ALT = WORK / "through.net.xml"


def build():
    patch = WORK / "through.con.xml"
    patch.write_text("""<connections>
    <delete from="546736547" to="1053862210" fromLane="1" toLane="1"/>
    <connection from="546736547" to="1053862210" fromLane="1" toLane="0"/>
</connections>""")
    tool = find_netconvert()
    subprocess.run([tool, "-s", NET, "-x", patch, "--no-turnarounds", "--lefthand",
                    "-o", ALT], check=True, env=_tool_environment(tool))
    strip_generation_header(ALT)
    before, after = ET.parse(NET), ET.parse(ALT)
    for tag in ("location", "junction", "edge", "connection", "tlLogic"):
        for a, b in zip(before.findall(tag), after.findall(tag), strict=True):
            if ET.tostring(a) != ET.tostring(b):
                key = a.get("id", a.get("from"))
                if key not in ("5283285602", "546736547") and not key.startswith(":5283285602_"):
                    raise ValueError(("unrelated network change", key))
    print("Variant", sha(ALT))


def make_policy(name):
    plan, _, net, _, ctx = inputs(SWEEP)
    if name in ("movement", "bounded", "deadline"):
        policy = Movement(ctx, 14, "learned" if name == "movement" else name, 0, 3000)
    elif name == "actuated":
        class Native:
            def start(self, conn, signals):
                actuate(conn, signals, ctx)

            def step(self, conn, now):
                pass
        policy = Native()
    else:
        links = verify_corridor(net, load_corridor(ROOT / plan.corridor))["links"]
        downstream = {(r["from"], r["edges"][0]): (r["to"], r["edges"][-1]) for r in links}
        params = next(r.controller.parameters for r in plan.runs if r.controller.name == name)
        policy = MaxPressureController(params, replace(ctx, downstream=downstream))
    return policy


def episode(job):
    name, demand = job
    row = run(demand, "merge_" + name, make_policy(name), ALT)
    row.update(policy=name, network=sha(ALT))
    return row


if __name__ == "__main__":
    build()
    jobs = [(name, d) for name in ("movement", "actuated", "max_pressure")
            for d in cases(SWEEP, range(201, 213), [3000])]
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(episode, jobs))
    (WORK / "merge.json").write_text(json.dumps(rows, indent=2))
