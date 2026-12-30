"""Link recorded first-hour Cologne teleports to scheduled routes without simulating new runs."""
import argparse
import collections
import itertools
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from analyse_challenge import OLD, OUT, read, render
from clearance_core import CACHE
from traffic_twin.experiments.demand import read_routes
from traffic_twin.robustness import batch

EVENT = re.compile(r"Teleporting vehicle '([^']+)'; waited too long \(([^)]+)\), lane='([^']+)'")


def audit(root):
    net = root / "resco_benchmark/environments/cologne8/cologne8.net.xml"
    if batch.sha(net) != json.loads((OLD / "template.json").read_text())["net"]:
        raise ValueError("wrong network")
    tree = ET.parse(net)
    turns = {(c.get("from"), c.get("to")): c.get("tl")
             for c in tree.findall("connection") if c.get("tl")}
    lanes = {l.get("id"): e.get("id") for e in tree.findall("edge") for l in e.findall("lane")}
    seed = None
    for r in read(OLD / "cologne.csv"):
        if seed != r["seed"]:
            seed = r["seed"]
            src = CACHE / "demand" / f"{seed}.rou.xml"
            if batch.sha(src) != r["routes_sha256"]:
                raise ValueError(seed)
            paths = read_routes(src)
            routes = {v: route for v, _, route in paths}
            cohort = {v for v, t, _ in paths if 600 <= t < 2400}
            if len(routes) != len(paths) or len(cohort) != int(r["cohort"]):
                raise ValueError("cohort")
            counts = collections.Counter()
            bypass = 0
            for v in cohort:
                counts[routes[v]] += 1
                bypass += not any(m in turns for m in itertools.pairwise(routes[v]))
        calls = (CACHE / r["key"] / "3600.log").read_text(errors="replace")
        events = EVENT.findall(calls)
        if len(events) != int(r["all_teleports"]):
            raise ValueError("warning count")
        tls = []
        for v, reason, lane in events:
            route = routes[v]
            edge = lanes[lane]
            if route.count(edge) != 1:
                raise ValueError((v, edge, route))
            i = route.index(edge)
            tls.append(turns.get((edge, route[i+1])) if i+1 < len(route) else None)
        yield dict(key=r["key"], cohort=len(cohort), bypass=bypass, distinct_paths=len(counts),
                   starts=len(tls), cohort_starts=sum(v in cohort for v, _, _ in events),
                   skipped_signal=tls.count("256201389"), unassigned=tls.count(None),
                   lane_22917421_5=sum(l == "22917421#5_0" for _, _, l in events),
                   signal_247379907=tls.count("247379907"),
                   cluster_1098574052=tls.count("cluster_1098574052_1098574061_247379905"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resco", type=Path, default=batch.ROOT.parent / "KTDT Research Data/RESCO")
    (OUT / "cologne_exposure.csv").write_text(render(list(audit(parser.parse_args().resco))),
                                              encoding="utf-8", newline="\n")
