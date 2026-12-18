"""Synthetic gateway-to-gateway demand for corridor experiments (S6).

No observed counts exist, so every number here is an assumption: trips enter at
main roads cut by the subnetwork boundary, choose an exit with a weight given by
road class, lanes and an OD pattern, and follow the free-flow shortest path.
Routes are computed once, before any controller runs, so every controller is
tested on byte-identical traffic for the same pattern, level and seed.
"""

from __future__ import annotations

import random
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import networkx as nx

from traffic_twin.experiments.subnet import Gateway
from traffic_twin.sumo.demand import VehicleType
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX, DEFAULT_VEHICLE_TYPES
from traffic_twin.sumo.net_audit import SumoNet, usable_edge_graph
from traffic_twin.sumo.net_smoke import Trip, render_trips_xml
from traffic_twin.sumo.netconvert import _tool_environment, sumo_home


class DemandGenerationError(RuntimeError):
    """Raised when the requested demand cannot be generated."""


@dataclass(frozen=True)
class OdPattern:
    """Multipliers on the base weight, keyed ``"<from side>-<to side>"``."""

    name: str
    multipliers: Mapping[str, float]


def od_weights(
    net: SumoNet,
    gateways: Sequence[Gateway],
    pattern: OdPattern,
    class_weight: Mapping[str, float],
    vclass: str,
) -> dict[tuple[str, str], float]:
    """Weight of every drivable origin/destination pair for one vehicle class."""
    sides = ("north", "south", "east", "west")
    unknown = set(pattern.multipliers) - {f"{a}-{b}" for a in sides for b in sides}
    if unknown:
        raise DemandGenerationError(f"pattern {pattern.name}: unknown pairs {sorted(unknown)}")
    graph = usable_edge_graph(net, vclass)
    exits = [g for g in gateways if g.direction == "out" and g.edge in graph]
    weights: dict[tuple[str, str], float] = {}
    for origin in gateways:
        if origin.direction != "in" or origin.edge not in graph:
            continue
        reachable = nx.descendants(graph, origin.edge)
        start = net.edges[origin.edge].from_node
        for target in exits:
            if target.edge not in reachable or net.edges[target.edge].to_node == start:
                continue  # unreachable, or straight back out where it came in
            weight = (
                class_weight[origin.road_class] * origin.lanes
                * class_weight[target.road_class] * target.lanes
                * pattern.multipliers.get(f"{origin.side}-{target.side}", 1.0)
            )
            if weight > 0:
                weights[(origin.edge, target.edge)] = weight
    if not weights:
        raise DemandGenerationError(f"pattern {pattern.name}: no drivable pair for {vclass}")
    return weights


def generate_demand(
    net: SumoNet,
    gateways: Sequence[Gateway],
    pattern: OdPattern,
    class_weight: Mapping[str, float],
    *,
    vehicles_per_hour: float,
    duration_s: float,
    seed: int,
    vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES,
    mix: Mapping[str, float] = DEFAULT_MIX,
) -> list[Trip]:
    """Poisson arrivals at ``vehicles_per_hour`` in total over all entries."""
    if vehicles_per_hour <= 0 or duration_s <= 0:
        raise DemandGenerationError("vehicles_per_hour and duration_s must be positive")
    pairs, cumulative = {}, {}
    for vclass in {t.vclass for t in vehicle_types}:
        weights = od_weights(net, gateways, pattern, class_weight, vclass)
        pairs[vclass] = sorted(weights)
        cumulative[vclass] = [weights[p] for p in pairs[vclass]]
    # A string seed is hashed with SHA-512, so it is stable across platforms.
    rng = random.Random(f"{pattern.name}|{vehicles_per_hour:g}|{seed}")
    type_weights = [mix[t.id] for t in vehicle_types]
    trips: list[Trip] = []
    clock = rng.expovariate(vehicles_per_hour / 3600.0)
    while clock < duration_s:
        chosen = rng.choices(list(vehicle_types), weights=type_weights)[0]
        origin, target = rng.choices(pairs[chosen.vclass], weights=cumulative[chosen.vclass])[0]
        trips.append(Trip(f"v{len(trips):06d}", chosen.id, round(clock, 1), origin, target))
        clock += rng.expovariate(vehicles_per_hour / 3600.0)
    if not trips:
        raise DemandGenerationError("the demand level produced no trips")
    return trips


def expected_movement_flow(
    net_path: str | Path,
    net: SumoNet,
    gateways: Sequence[Gateway],
    pattern: OdPattern,
    class_weight: Mapping[str, float],
    signals: Sequence[str],
    output: str | Path,
    *,
    hours: int = 10,
    vehicles_per_hour: float = 2000.0,
) -> dict[str, dict[tuple[str, str], float]]:
    """Share of all entering vehicles that make each movement at each signal.

    Estimated from a separate long sample that no experiment run uses, so a
    controller designed from it has not seen the arrivals it will be tested on.
    Multiply by a demand level to get vehicles/hour.
    """
    trips = generate_demand(
        net, gateways, OdPattern(f"design|{pattern.name}", pattern.multipliers), class_weight,
        vehicles_per_hour=vehicles_per_hour, duration_s=hours * 3600.0, seed=0,
    )
    write_routes(net_path, trips, output)
    counts: dict[str, dict[tuple[str, str], float]] = {s: {} for s in signals}
    for _, _, edges in read_routes(output):
        for a, b in zip(edges, edges[1:]):
            node = net.edges[a].to_node
            if node in counts:
                counts[node][(a, b)] = counts[node].get((a, b), 0.0) + 1.0
    return {s: {m: n / len(trips) for m, n in c.items()} for s, c in counts.items()}


def write_routes(net_path: str | Path, trips: Sequence[Trip], output: str | Path) -> None:
    """Turn trips into fixed free-flow routes with duarouter."""
    home = sumo_home()
    candidates = [home / "bin" / n for n in ("duarouter.exe", "duarouter")] if home else []
    executable = next((c for c in candidates if c.is_file()), None)
    if executable is None:
        raise DemandGenerationError("duarouter not found (install eclipse-sumo)")
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    trips_path = target.with_suffix(".trips.xml")
    trips_path.write_text(render_trips_xml(trips), encoding="utf-8", newline="\n")
    done = subprocess.run(
        [
            str(executable), "--net-file", str(net_path), "--route-files", str(trips_path),
            "--output-file", str(target), "--alternatives-output", "NUL" if
            executable.suffix == ".exe" else "/dev/null", "--no-step-log", "true",
        ],
        capture_output=True, text=True, timeout=600, check=False,
        env=_tool_environment(executable),
    )
    if done.returncode != 0 or not target.is_file():
        raise DemandGenerationError(f"duarouter failed: {done.stderr[-500:]}")
    _strip_header(target)
    routed = sum(1 for _ in read_routes(target))
    if routed != len(trips):
        raise DemandGenerationError(f"only {routed} of {len(trips)} trips were routed")


def _strip_header(path: Path) -> None:
    """Drop duarouter's time-stamped comment so equal demand gives equal bytes."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    start, end = data.find(b"<!-- generated on"), data.find(b"-->")
    if start == -1 or end == -1:
        raise DemandGenerationError(f"no duarouter header found in {path}")
    path.write_bytes(data[:start].rstrip() + b"\n" + data[end + 3 :].lstrip())


def read_routes(path: str | Path) -> list[tuple[str, float, tuple[str, ...]]]:
    """(vehicle id, departure, edges) of every vehicle in a route file."""
    rows = []
    for vehicle in ET.parse(path).getroot().iter("vehicle"):
        route = vehicle.find("route")
        edges = tuple((route.get("edges") or "").split()) if route is not None else ()
        rows.append((vehicle.get("id", ""), float(vehicle.get("depart", "nan")), edges))
    return rows


__all__ = [
    "DemandGenerationError",
    "OdPattern",
    "expected_movement_flow",
    "generate_demand",
    "od_weights",
    "read_routes",
    "write_routes",
]
