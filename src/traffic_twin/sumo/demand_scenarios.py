"""Seeded synthetic demand scenarios over a converted SUMO net (M6).

Everything generated here is SYNTHETIC and uncalibrated: routes are seeded
random connected walks over passenger-allowed edges (not an OD matrix, not
assignment, not observed trips), and vehicle-type shares are declared
planning assumptions pending classified counts. The existing
``DemandScenario`` schema enforces ``observed=False``; this module builds on
it rather than replacing it. Re-running with the same seed, net and
parameters reproduces the identical scenario.
"""

from __future__ import annotations

import random
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from traffic_twin.sumo.demand import DemandScenario, VehicleRoute, VehicleType
from traffic_twin.sumo.smoke import passenger_adjacency


class DemandScenarioError(RuntimeError):
    """Raised when a synthetic scenario cannot be generated as specified."""


# Assumed (NOT measured) motorized mix for Kathmandu baseline scenarios.
# Motorcycles dominant per DECISIONS.md; shares pending classified counts.
DEFAULT_MIX: Mapping[str, float] = {
    "motorcycle": 0.45,
    "passenger_car": 0.25,
    "tempo": 0.10,
    "bus": 0.10,
    "truck": 0.10,
}

# Vehicle parameters are ASSUMED modelling values (see DECISIONS.md M6).
# Three-wheelers/tempos have no SUMO vClass of their own and are modelled as
# the passenger class with tempo dimensions; this is documented, not hidden.
DEFAULT_VEHICLE_TYPES: tuple[VehicleType, ...] = (
    VehicleType(id="motorcycle", vclass="motorcycle", length=2.1,
                max_speed=13.89, accel=3.0, decel=4.5, sigma=0.5),
    VehicleType(id="passenger_car", vclass="passenger", length=4.5,
                max_speed=13.89, accel=2.6, decel=4.5, sigma=0.5),
    VehicleType(id="tempo", vclass="passenger", length=2.6,
                max_speed=11.11, accel=2.2, decel=4.0, sigma=0.5),
    VehicleType(id="bus", vclass="bus", length=10.5,
                max_speed=11.11, accel=1.8, decel=4.0, sigma=0.5),
    VehicleType(id="truck", vclass="truck", length=7.5,
                max_speed=11.11, accel=1.5, decel=4.0, sigma=0.5),
)

MAX_WALK_ATTEMPTS = 50
ClassGraphs = Mapping[str, Mapping[str, Sequence[str]]]


def _random_walk(
    adjacency: Mapping[str, Sequence[str]],
    edge_ids: Sequence[str],
    rng: random.Random,
    *,
    target_edges: int,
    min_edges: int,
) -> tuple[str, ...] | None:
    for _attempt in range(MAX_WALK_ATTEMPTS):
        path = [rng.choice(edge_ids)]
        while len(path) < target_edges:
            neighbours = adjacency.get(path[-1], ())
            if not neighbours:
                break
            path.append(rng.choice(neighbours))
        if len(path) >= min_edges:
            return tuple(path)
    return None


def generate_scenario(
    net_path: str | Path,
    *,
    n_vehicles: int = 100,
    seed: int = 42,
    begin: float = 0.0,
    end: float = 3600.0,
    scenario_id: str = "m6_synthetic_baseline",
    mix: Mapping[str, float] | None = None,
    vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES,
    min_path_edges: int = 4,
    max_path_edges: int = 12,
    depart_window_fraction: float = 0.7,
    class_graphs: ClassGraphs | None = None,
) -> DemandScenario:
    """Generate a seeded synthetic scenario on a converted net's edge graph.

    Departures are uniform-random in the first ``depart_window_fraction`` of
    the window (leaving completion time); routes are random connected walks
    of ``min_path_edges..max_path_edges`` edges; vehicle types are drawn from
    ``mix`` shares. All randomness comes from one ``random.Random(seed)``.
    """
    shares = dict(DEFAULT_MIX if mix is None else mix)
    if n_vehicles <= 0:
        raise DemandScenarioError("n_vehicles must be positive")
    if end <= begin:
        raise DemandScenarioError("scenario end must be after begin")
    if min_path_edges < 2 or max_path_edges < min_path_edges:
        raise DemandScenarioError("path edge bounds must satisfy 2 <= min <= max")
    if not (0.0 < depart_window_fraction <= 1.0):
        raise DemandScenarioError("depart_window_fraction must be in (0, 1]")
    type_ids = {t.id for t in vehicle_types}
    if set(shares) != type_ids:
        raise DemandScenarioError(
            f"mix keys {sorted(shares)} must match vehicle type ids {sorted(type_ids)}"
        )
    if any(share <= 0 for share in shares.values()):
        raise DemandScenarioError("all mix shares must be positive")
    if abs(sum(shares.values()) - 1.0) > 1e-6:
        raise DemandScenarioError(f"mix shares must sum to 1, got {sum(shares.values())}")

    if class_graphs is None:
        # Retain the M6 passenger graph and random draw order for historical runs.
        adjacency = passenger_adjacency(net_path)
        edge_ids = sorted(adjacency)
        if len(edge_ids) < 2:
            raise DemandScenarioError(f"net has fewer than 2 passenger edges: {net_path}")
    else:
        starts = {key: sorted(graph) for key, graph in class_graphs.items()}

    ordered_types = [t for t in vehicle_types]
    weights = [shares[t.id] for t in ordered_types]
    rng = random.Random(seed)
    duration = end - begin
    routes: list[VehicleRoute] = []
    for index in range(n_vehicles):
        if class_graphs is not None:
            vehicle_type = rng.choices(ordered_types, weights=weights, k=1)[0]
            adjacency = class_graphs[vehicle_type.vclass]
            edge_ids = starts[vehicle_type.vclass]
            if not edge_ids:
                raise DemandScenarioError(f"no allowed edges for {vehicle_type.vclass}")
        target = rng.randint(min_path_edges, max_path_edges)
        path = _random_walk(adjacency, edge_ids, rng, target_edges=target, min_edges=min_path_edges)
        if path is None:
            raise DemandScenarioError(
                f"could not build a connected walk of >={min_path_edges} edges "
                f"for vehicle {index} in {net_path}"
            )
        depart = begin + rng.random() * depart_window_fraction * duration
        if class_graphs is None:
            vehicle_type = rng.choices(ordered_types, weights=weights, k=1)[0]
        routes.append(
            VehicleRoute(
                id=f"veh_{index:04d}",
                edges=path,
                depart=round(depart, 3),
                vehicle_type=vehicle_type.id,
                depart_lane="best",
            )
        )

    return DemandScenario(
        scenario_id=scenario_id,
        vehicle_types=tuple(vehicle_types),
        routes=tuple(routes),
        begin=begin,
        end=end,
        observed=False,
        seed=seed,
        provenance={
            "generator": "traffic_twin.sumo.demand_scenarios.generate_scenario",
            "source": "synthetic",
            "net_path": str(net_path),
            "mix_shares_assumed_not_measured": shares,
            "min_path_edges": min_path_edges,
            "max_path_edges": max_path_edges,
            "depart_window_fraction": depart_window_fraction,
            "note": (
                "Seeded random connected walks with assumed mix/departures. "
                "Not an OD matrix, not calibrated, not observed traffic."
            ),
        },
    )


def _lane_is_passenger(lane: ET.Element) -> bool:
    allow = (lane.get("allow") or "").split()
    disallow = (lane.get("disallow") or "").split()
    if allow and "passenger" not in allow:
        return False
    return "passenger" not in disallow


def audit_converted_net(net_path: str | Path) -> dict[str, Any]:
    """Measure the effective lane/speed policy embedded in a converted net.

    Streaming parse (the full-pilot net is ~125 MB). Reports counts over
    non-internal edges, lane-count and lane-speed distributions, and a
    per-highway-class summary. This measures what netconvert's typemap plus
    any OSM tags produced; it cannot by itself split observed vs default
    values (see the M2-U2 OSM coverage figures in docs/CHECKPOINT.md).
    """
    by_type: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"edges": 0, "passenger_edges": 0, "lanes": 0, "speed_sum": 0.0, "lane_speeds": 0}
    )
    lane_counts: Counter[int] = Counter()
    speed_counts: Counter[float] = Counter()
    counts = {"edges": 0, "passenger_edges": 0, "junctions": 0, "tl_logics": 0, "connections": 0}

    for _event, elem in ET.iterparse(net_path, events=("end",)):
        if elem.tag == "edge":
            edge_id = elem.get("id", "")
            if not edge_id.startswith(":"):
                counts["edges"] += 1
                lanes = elem.findall("lane")
                lane_counts[len(lanes)] += 1
                passenger = any(_lane_is_passenger(lane) for lane in lanes)
                if passenger:
                    counts["passenger_edges"] += 1
                bucket = by_type[elem.get("type") or "(none)"]
                bucket["edges"] += 1
                bucket["passenger_edges"] += int(passenger)
                bucket["lanes"] += len(lanes)
                for lane in lanes:
                    try:
                        speed = float(lane.get("speed", "nan"))
                    except ValueError:
                        continue
                    if speed == speed:  # not NaN
                        speed_counts[round(speed, 3)] += 1
                        bucket["speed_sum"] += speed
                        bucket["lane_speeds"] += 1
            elem.clear()
        elif elem.tag == "junction":
            counts["junctions"] += 1
            elem.clear()
        elif elem.tag == "tlLogic":
            counts["tl_logics"] += 1
            elem.clear()
        elif elem.tag == "connection":
            counts["connections"] += 1
            elem.clear()

    type_summary = {}
    for type_name in sorted(by_type):
        bucket = by_type[type_name]
        type_summary[type_name] = {
            "edges": bucket["edges"],
            "passenger_edges": bucket["passenger_edges"],
            "lanes_total": bucket["lanes"],
            "mean_lane_speed_mps": (
                round(bucket["speed_sum"] / bucket["lane_speeds"], 4)
                if bucket["lane_speeds"]
                else None
            ),
        }
    return {
        "net_path": str(net_path),
        **counts,
        "lane_count_distribution": {str(k): lane_counts[k] for k in sorted(lane_counts)},
        "lane_speed_mps_distribution": {str(k): speed_counts[k] for k in sorted(speed_counts)},
        "by_highway_type": type_summary,
    }


__all__ = [
    "DEFAULT_MIX",
    "DEFAULT_VEHICLE_TYPES",
    "DemandScenarioError",
    "audit_converted_net",
    "generate_scenario",
]
