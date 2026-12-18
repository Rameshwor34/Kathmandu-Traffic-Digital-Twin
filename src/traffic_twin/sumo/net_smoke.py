"""Routable-trip smoke run on a converted network (S5).

Earlier smoke and M12 runs used short random walks (about 0.5 km), which never
test whether vehicles can cross the network. Here every trip joins two random
edges of the largest strongly connected component for its own vehicle class, so
a route must exist, and SUMO itself computes it at departure. Teleports and
vehicles that never enter or never finish then point at network problems.

The demand is SYNTHETIC: random origins and destinations with an assumed vehicle
mix. Its travel times say nothing about Kathmandu traffic.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from traffic_twin.sumo.demand import VehicleType
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX, DEFAULT_VEHICLE_TYPES
from traffic_twin.sumo.net_audit import (
    SIGNAL_CLUSTER_RADIUS_M,
    SumoNet,
    largest_scc,
    usable_edge_graph,
)
from traffic_twin.sumo.smoke import find_sumo_executable, run_sumo_timed

_TELEPORT = re.compile(r"Teleporting vehicle .*lane='([^']+)'")


class NetSmokeError(RuntimeError):
    """Raised when a smoke run cannot be built or its output is unusable."""


@dataclass(frozen=True)
class Trip:
    id: str
    vehicle_type: str
    depart: float
    from_edge: str
    to_edge: str


def generate_trips(
    core_edges: Mapping[str, Sequence[str]],
    *,
    n_trips: int,
    seed: int,
    depart_window_s: float,
    vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES,
    mix: Mapping[str, float] = DEFAULT_MIX,
) -> list[Trip]:
    """Seeded random trips; ``core_edges`` maps vClass to its largest SCC."""
    if n_trips <= 0:
        raise NetSmokeError("n_trips must be positive")
    if depart_window_s <= 0:
        raise NetSmokeError("depart_window_s must be positive")
    if set(mix) != {t.id for t in vehicle_types}:
        raise NetSmokeError("mix keys must match the vehicle type ids")
    pools: dict[str, list[str]] = {}
    for vehicle_type in vehicle_types:
        pool = sorted(core_edges.get(vehicle_type.vclass, ()))
        if len(pool) < 2:
            raise NetSmokeError(f"no usable component for vClass {vehicle_type.vclass!r}")
        pools[vehicle_type.id] = pool
    rng = random.Random(seed)
    departures = sorted(round(rng.random() * depart_window_s, 1) for _ in range(n_trips))
    weights = [mix[t.id] for t in vehicle_types]
    trips = []
    for index, depart in enumerate(departures):
        chosen = rng.choices(list(vehicle_types), weights=weights, k=1)[0]
        origin, destination = rng.sample(pools[chosen.id], 2)
        trips.append(Trip(f"trip_{index:06d}", chosen.id, depart, origin, destination))
    return trips


def render_trips_xml(
    trips: Sequence[Trip], vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES
) -> str:
    root = ET.Element("routes")
    root.append(ET.Comment(" SYNTHETIC smoke trips: random OD, assumed mix; not observed traffic "))
    for item in vehicle_types:
        ET.SubElement(
            root,
            "vType",
            {
                "id": item.id,
                "vClass": item.vclass,
                "length": f"{item.length:g}",
                "maxSpeed": f"{item.max_speed:g}",
                "accel": f"{item.accel:g}",
                "decel": f"{item.decel:g}",
                "sigma": f"{item.sigma:g}",
            },
        )
    for trip in trips:
        ET.SubElement(
            root,
            "trip",
            {
                "id": trip.id,
                "type": trip.vehicle_type,
                "depart": f"{trip.depart:.1f}",
                "from": trip.from_edge,
                "to": trip.to_edge,
                "departLane": "best",
            },
        )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def parse_statistics(path: str | Path) -> dict[str, Any]:
    """Read vehicle, teleport and safety counts from ``--statistic-output``."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise NetSmokeError(f"could not read SUMO statistics at {path}: {exc}") from exc
    sections = {}
    for name in ("vehicles", "teleports", "safety"):
        element = root.find(name)
        if element is None:
            raise NetSmokeError(f"SUMO statistics at {path} have no <{name}>")
        sections[name] = {k: int(float(v)) for k, v in sorted(element.attrib.items())}
    vehicles = sections["vehicles"]
    sections["vehicles"]["finished"] = vehicles["inserted"] - vehicles["running"]
    return sections


def _mean_route_km(tripinfo: Path) -> float | None:
    lengths = [
        float(elem.get("routeLength", "nan"))
        for _, elem in ET.iterparse(tripinfo, events=("end",))
        if elem.tag == "tripinfo"
    ]
    return round(sum(lengths) / len(lengths) / 1000.0, 3) if lengths else None


def teleport_locations(
    stderr_log: str | Path, net: SumoNet, *, signal_radius_m: float = SIGNAL_CLUSTER_RADIUS_M
) -> dict[str, Any]:
    """Assign each teleport to the junction it waited at, and that to a signal.

    SUMO names the lane: an internal lane belongs to its junction, a normal lane
    to the junction at its downstream end. Distances are from junction centre to
    the nearest signal-controlled junction.
    """
    signals = [j for j in net.junctions.values() if j.type.startswith("traffic_light")]
    counts: Counter[str] = Counter()
    unlocated = 0
    for line in Path(stderr_log).read_text(encoding="utf-8", errors="replace").splitlines():
        match = _TELEPORT.search(line)
        if match is None:
            continue
        lane = match.group(1)
        if lane.startswith(":"):
            junction_id = lane[1:].rsplit("_", 2)[0]
        else:
            edge = net.edges.get(lane.rsplit("_", 1)[0])
            junction_id = edge.to_node if edge else ""
        if junction_id in net.junctions:
            counts[junction_id] += 1
        else:
            unlocated += 1
    rows = []
    for junction_id, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        here = net.junctions[junction_id]
        nearest = min(
            ((math.hypot(here.x - s.x, here.y - s.y), s.id) for s in signals), default=None
        )
        rows.append(
            {
                "junction": junction_id,
                "type": here.type,
                "teleports": count,
                "nearest_signal": nearest[1] if nearest else None,
                "distance_to_signal_m": round(nearest[0], 1) if nearest else None,
            }
        )
    near = sum(
        r["teleports"]
        for r in rows
        if r["distance_to_signal_m"] is not None and r["distance_to_signal_m"] <= signal_radius_m
    )
    return {
        "located": sum(counts.values()),
        "unlocated": unlocated,
        "signal_radius_m": signal_radius_m,
        "near_a_signal": near,
        "junctions_involved": len(rows),
        "top_junctions": rows[:10],
    }


def core_edges_by_class(
    net: SumoNet, vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES
) -> dict[str, list[str]]:
    """Largest SCC of every vehicle class used by the smoke mix."""
    return {
        vclass: sorted(largest_scc(usable_edge_graph(net, vclass)))
        for vclass in sorted({t.vclass for t in vehicle_types})
    }


def run_smoke(
    net_path: str | Path,
    net: SumoNet,
    output_dir: str | Path,
    *,
    n_trips: int = 1000,
    seed: int = 42,
    core_edges: Mapping[str, Sequence[str]] | None = None,
    depart_window_s: float = 900.0,
    end_s: float = 5400.0,
    time_to_teleport_s: float = 300.0,
    timeout_s: float = 1800.0,
    sumo: str | Path | None = None,
) -> dict[str, Any]:
    """Run SUMO on generated trips and report what entered, finished and teleported.

    ``net`` is the parsed form of ``net_path``. Pass ``core_edges`` to fix the
    origin/destination pool, so that variants of a network get identical trips.
    """
    if end_s <= depart_window_s:
        raise NetSmokeError("end_s must be after the departure window")
    executable = find_sumo_executable(sumo)
    workdir = Path(output_dir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    pool = core_edges_by_class(net) if core_edges is None else core_edges
    trips = generate_trips(
        pool, n_trips=n_trips, seed=seed, depart_window_s=depart_window_s
    )
    trips_path = workdir / "smoke.trips.xml"
    trips_path.write_text(render_trips_xml(trips), encoding="utf-8", newline="\n")
    statistics, tripinfo = workdir / "smoke.statistic.xml", workdir / "smoke.tripinfo.xml"
    for stale in (statistics, tripinfo):
        if stale.exists():
            stale.write_text("", encoding="utf-8")  # a failed run must not reuse old output
    command = [
        str(executable),
        "--net-file", str(Path(net_path).resolve()),
        "--route-files", str(trips_path),
        "--begin", "0",
        "--end", f"{end_s:g}",
        "--step-length", "1",
        "--seed", str(seed),
        "--time-to-teleport", f"{time_to_teleport_s:g}",
        "--statistic-output", str(statistics),
        "--tripinfo-output", str(tripinfo),
        "--no-step-log", "true",
        "--duration-log.statistics", "true",
    ]
    run = run_sumo_timed(command, cwd=workdir, timeout_s=timeout_s, poll_interval_s=0.2)
    report: dict[str, Any] = {
        "demand": "SYNTHETIC random OD inside the largest SCC, assumed mix; not observed traffic",
        "status": "TIMED_OUT" if run["timed_out"]
        else ("COMPLETED" if run["returncode"] == 0 else "FAILED"),
        "returncode": run["returncode"],
        "wall_seconds": run["wall_seconds"],
        "parameters": {
            "n_trips": n_trips,
            "seed": seed,
            "depart_window_s": depart_window_s,
            "end_s": end_s,
            "step_length_s": 1.0,
            "time_to_teleport_s": time_to_teleport_s,
            "mix_assumed": dict(DEFAULT_MIX),
        },
    }
    if report["status"] != "COMPLETED":
        report["stderr_tail"] = run["stderr_tail"]
        return report
    report.update(parse_statistics(statistics))
    report["mean_route_km"] = _mean_route_km(tripinfo)
    report["trips_sha256"] = hashlib.sha256(trips_path.read_bytes()).hexdigest()
    report["teleport_locations"] = teleport_locations(workdir / ".smoke_stderr.log", net)
    return report


__all__ = [
    "NetSmokeError",
    "Trip",
    "core_edges_by_class",
    "generate_trips",
    "parse_statistics",
    "render_trips_xml",
    "run_smoke",
    "teleport_locations",
]
