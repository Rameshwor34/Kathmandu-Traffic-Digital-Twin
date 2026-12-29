"""Repeat the external topology and actuator preflight with no traffic or scoring."""
import argparse
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

from clearance_core import CACHE, write
from run_cologne import PIN
from traffic_twin.experiments.controllers import ActuatedController, ControllerContext
from traffic_twin.experiments.signals import SignalTiming
from traffic_twin.robustness import backend, batch


def check(root, city):
    net = root / "resco_benchmark/environments" / city / (city + ".net.xml")
    subprocess.run(["git", "-C", str(root), "diff", "--exit-code", "HEAD", "--", str(net)], check=True)
    tree = ET.parse(net)
    programs = {t.get("id"): [(float(p.get("duration")), p.get("state")) for p in t.findall("phase")
                               if "y" not in p.get("state").lower() and "g" in p.get("state").lower()]
                for t in tree.findall("tlLogic")}
    approaches = batch.approach_edges(batch.parse_sumo_net(net), list(programs), 150)
    missing = sum(c.get("from") not in approaches[c.get("tl")]
                  for c in tree.findall("connection") if c.get("tl"))
    log = CACHE / (city + "-screen.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")
    sim = backend.load_libsumo()
    try:
        sim.start(["sumo", "-n", str(net), "--no-step-log", "true", "--tls.actuated.jam-threshold",
                   "30", "--error-log", str(log)])
        ctx = ControllerContext(SignalTiming(3, 2, 6, 60), programs)
        conn = SimpleNamespace(trafficlight=backend._TrafficLight(sim.trafficlight))
        ActuatedController({"max_gap_s": 3, "detector_gap_s": 2}, ctx).start(conn, list(programs))
        count = len(sim.inductionloop.getIDList())
    finally:
        sim.close()
    warning = log.read_text(errors="replace").lower()
    return dict(network=city, net_sha256=batch.sha(net), signals=len(programs),
                missing_approaches=missing, loops=count, unsafe_warnings=warning.count("unsafe green"),
                missing_detector_warnings=warning.count("no controlling detector"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resco", type=Path, default=batch.ROOT.parent / "KTDT Research Data/RESCO")
    root = parser.parse_args().resco.resolve()
    if subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"]).decode().strip() != PIN:
        raise ValueError("wrong RESCO revision")
    write("preflight.csv", [check(root, name) for name in
                            ("cologne3", "cologne8", "ingolstadt7", "ingolstadt21")])
