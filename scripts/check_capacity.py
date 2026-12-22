"""Compare the model's discharge capacity with published Kathmandu measurements (no SUMO).

Measured: 19 lane groups at other Kathmandu junctions (research/evidence/README.md).
Modelled: lanes x the R3a saturation flow, converted with the same published PCU values.
This is a plausibility check on capacity. It is not a calibration and uses no traffic counts.
"""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "src"), str(Path(__file__).resolve().parent)]
from analyse_robustness import read, text  # noqa: E402
from traffic_twin.robustness import batch  # noqa: E402
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX  # noqa: E402

ROOT = batch.ROOT
EVIDENCE = ROOT / "research/evidence"
PCU = dict(motorcycle=0.25, passenger_car=1.0, tempo=1.3, bus=2.19, truck=2.65)  # Shrestha and Marsani (2014)
DEFAULT_WIDTH = 3.2


def measured_rate():
    """Saturation flow per metre of width: slope through the origin, and the spread of single sites."""
    rows = read(EVIDENCE / "kathmandu_saturation_flow.csv")
    w, s = (np.array([float(r[k]) for r in rows]) for k in ("width_m", "saturation_flow_pcu_h"))
    return float((w * s).sum() / (w * w).sum()), float((s / w).min()), float((s / w).max())


def table():
    rate, low, high = measured_rate()
    mix = next(r for r in read(ROOT / "research/results/robustness/r3/discharge.csv") if r["fleet"] == "mix")
    lane = float(mix["saturation_flow_veh_h"]) * sum(DEFAULT_MIX[k] * PCU[k] for k in DEFAULT_MIX)
    net, signals, _ = batch.network(batch.load_study("r1").plan.corridor)
    widths = {lane.get("id"): float(lane.get("width", DEFAULT_WIDTH))
              for edge in ET.parse(batch.NET).getroot().findall("edge") for lane in edge.findall("lane")}
    rows = []
    for signal in signals:
        for edge in sorted({c.from_edge for c in net.connections if c.tl == signal}):
            lanes = net.edges[edge].lanes
            width = sum(widths[f"{edge}_{i}"] for i in range(len(lanes)))
            rows.append(dict(junction=signal, approach_edge=edge, lanes=len(lanes), width_m=round(width, 2),
                             model_pcu_h=round(len(lanes) * lane), measured_law_pcu_h=round(rate * width),
                             low_pcu_h=round(low * width), high_pcu_h=round(high * width),
                             model_over_law=round(len(lanes) * lane / (rate * width), 2)))
    return rate, low, high, lane, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", action="store_true")
    export = parser.parse_args().export
    rate, low, high, lane, rows = table()
    print(f"measured {rate:.1f} PCU/h per m (sites {low:.0f} to {high:.0f}); model {lane:.0f} PCU/h per lane")
    print(text(rows))
    if export:
        (EVIDENCE / "capacity_check.csv").write_text(text(rows), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
