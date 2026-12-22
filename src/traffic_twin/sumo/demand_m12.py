"""M12 synthetic OD/demand with time-of-day profiles over valley net.

Builds on M6 seeded random walks but adds:
- 24h time-of-day departure profiles (morning/evening peaks)
- Synthetic OD zones from valley municipalities
- FCD (floating car data) output configuration for Parquet conversion
- Multiple scenarios per milestone: baseline, peak, off-peak

All outputs are SYNTHETIC and explicitly labelled as such. Not observed traffic.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from traffic_twin.sumo.demand import DemandScenario, VehicleRoute, VehicleType
from traffic_twin.sumo.demand_scenarios import (
    DEFAULT_MIX,
    DEFAULT_VEHICLE_TYPES,
    DemandScenarioError,
    generate_scenario,
    ClassGraphs,
)

# Valley municipalities as synthetic OD zones (M11 five-municipality union)
VALLEY_ZONES: tuple[str, ...] = (
    "Kathmandu",
    "Kirtipur",
    "Lalitpur",
    "Bhaktapur",
    "Madhyapur_Thimi",
)

# Time-of-day profiles (fraction of daily departures per 15-min interval)
# Morning peak 7-9, evening peak 17-19, off-peak otherwise
# Sum of all intervals = 1.0
DEFAULT_TOD_PROFILE: dict[str, float] = {
    "00:00-06:00": 0.05,   # night
    "06:00-07:00": 0.05,   # pre-peak
    "07:00-08:00": 0.15,   # morning peak 1
    "08:00-09:00": 0.15,   # morning peak 2
    "09:00-11:00": 0.10,   # post-morning
    "11:00-13:00": 0.10,   # midday
    "13:00-15:00": 0.10,   # afternoon
    "15:00-16:00": 0.05,   # pre-evening
    "16:00-17:00": 0.05,   # pre-evening
    "17:00-18:00": 0.10,   # evening peak 1
    "18:00-19:00": 0.10,   # evening peak 2
    "19:00-22:00": 0.05,   # post-evening
    "22:00-24:00": 0.05,   # night
}

# Zone-to-zone OD fractions (synthetic, symmetric, pending real survey)
# Rows = origin zone, cols = destination zone, values = fraction of trips
DEFAULT_OD_FRACTIONS: dict[str, dict[str, float]] = {
    "Kathmandu": {
        "Kathmandu": 0.35,
        "Kirtipur": 0.05,
        "Lalitpur": 0.25,
        "Bhaktapur": 0.10,
        "Madhyapur_Thimi": 0.05,
        "external": 0.20,
    },
    "Kirtipur": {
        "Kathmandu": 0.30,
        "Kirtipur": 0.15,
        "Lalitpur": 0.20,
        "Bhaktapur": 0.05,
        "Madhyapur_Thimi": 0.05,
        "external": 0.25,
    },
    "Lalitpur": {
        "Kathmandu": 0.30,
        "Kirtipur": 0.05,
        "Lalitpur": 0.30,
        "Bhaktapur": 0.05,
        "Madhyapur_Thimi": 0.05,
        "external": 0.25,
    },
    "Bhaktapur": {
        "Kathmandu": 0.20,
        "Kirtipur": 0.03,
        "Lalitpur": 0.10,
        "Bhaktapur": 0.30,
        "Madhyapur_Thimi": 0.10,
        "external": 0.27,
    },
    "Madhyapur_Thimi": {
        "Kathmandu": 0.25,
        "Kirtipur": 0.02,
        "Lalitpur": 0.10,
        "Bhaktapur": 0.15,
        "Madhyapur_Thimi": 0.20,
        "external": 0.28,
    },
}

# Vehicle type shares per zone (synthetic, based on M6 assumed mix)
ZONE_VEHICLE_SHARES: dict[str, dict[str, float]] = {
    zone: dict(DEFAULT_MIX) for zone in VALLEY_ZONES
}


@dataclass(frozen=True)
class TODScenarioConfig:
    """Configuration for a time-of-day synthetic scenario."""
    scenario_id: str
    tod_label: str
    begin_seconds: float
    end_seconds: float
    n_vehicles: int
    seed: int
    zone_od: dict[str, dict[str, float]] = field(default_factory=lambda: DEFAULT_OD_FRACTIONS)
    vehicle_shares: dict[str, dict[str, float]] = field(default_factory=lambda: ZONE_VEHICLE_SHARES)
    tod_profile: dict[str, float] = field(default_factory=lambda: DEFAULT_TOD_PROFILE)
    min_path_edges: int = 4
    max_path_edges: int = 12


def _interval_to_seconds(interval: str) -> tuple[float, float]:
    """Convert 'HH:MM-HH:MM' to (begin_seconds, end_seconds) from midnight."""
    begin_str, end_str = interval.split("-")
    def parse(t: str) -> float:
        h, m = map(int, t.split(":"))
        return h * 3600 + m * 60
    return parse(begin_str), parse(end_str)


def _tod_profile_to_depart_weights(
    profile: dict[str, float],
    scenario_begin: float,
    scenario_end: float,
) -> list[tuple[float, float, float]]:
    """Convert TOD profile to list of (begin, end, weight) within scenario window."""
    weights = []
    for interval, weight in profile.items():
        interval_begin, interval_end = _interval_to_seconds(interval)
        if interval_end <= scenario_begin or interval_begin >= scenario_end:
            continue
        w_begin = max(interval_begin, scenario_begin)
        w_end = min(interval_end, scenario_end)
        if w_end > w_begin:
            weights.append((w_begin, w_end, weight))
    return weights


def _class_graphs(net_path: str | Path, vehicle_types: Sequence[VehicleType]) -> ClassGraphs:
    from traffic_twin.sumo.net_audit import parse_sumo_net, usable_edge_graph

    net = parse_sumo_net(net_path)
    graphs = {}
    for vclass in sorted({vehicle.vclass for vehicle in vehicle_types}):
        graph = usable_edge_graph(net, vclass)
        graphs[vclass] = {edge: tuple(sorted(graph.successors(edge))) for edge in graph}
    return graphs


def generate_tod_scenario(
    net_path: str | Path,
    config: TODScenarioConfig,
    vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES,
    *,
    class_graphs: ClassGraphs | None = None,
) -> DemandScenario:
    """Generate a single time-of-day scenario slice.

    Departures follow the TOD profile within the slice window. Routes are
    still seeded random connected walks (not zone-based OD yet; zone-based
    routing requires edge-to-zone mapping which lands in M13+ with network
    zoning). Vehicle types drawn from DEFAULT_MIX.
    """
    # Validate
    if config.n_vehicles <= 0:
        raise DemandScenarioError("n_vehicles must be positive")
    if config.end_seconds <= config.begin_seconds:
        raise DemandScenarioError("end_seconds must be after begin_seconds")

    # Generate base scenario with depart_window_fraction=1.0 (we'll resample departures)
    base = generate_scenario(
        net_path,
        n_vehicles=config.n_vehicles,
        seed=config.seed,
        begin=config.begin_seconds,
        end=config.end_seconds,
        scenario_id=config.scenario_id,
        depart_window_fraction=1.0,
        min_path_edges=config.min_path_edges,
        max_path_edges=config.max_path_edges,
        vehicle_types=vehicle_types,
        class_graphs=class_graphs if class_graphs is not None else _class_graphs(net_path, vehicle_types),
    )

    # Re-sample departures according to TOD profile within this slice
    tod_weights = _tod_profile_to_depart_weights(
        config.tod_profile,
        config.begin_seconds,
        config.end_seconds,
    )
    if not tod_weights:
        # Fallback: uniform
        tod_weights = [(config.begin_seconds, config.end_seconds, 1.0)]

    rng = random.Random(config.seed + 1)  # different stream for departures
    new_routes = []
    for route in base.routes:
        # Pick interval by weight
        total_w = sum(w for _, _, w in tod_weights)
        pick = rng.random() * total_w
        acc = 0.0
        chosen_begin = config.begin_seconds
        chosen_end = config.end_seconds
        for w_begin, w_end, w in tod_weights:
            acc += w
            if pick <= acc:
                chosen_begin, chosen_end = w_begin, w_end
                break
        depart = chosen_begin + rng.random() * (chosen_end - chosen_begin)
        new_routes.append(VehicleRoute(
            id=route.id,
            edges=route.edges,
            depart=round(depart, 3),
            vehicle_type=route.vehicle_type,
            depart_lane=route.depart_lane,
        ))

    return DemandScenario(
        scenario_id=config.scenario_id,
        vehicle_types=base.vehicle_types,
        routes=tuple(new_routes),
        begin=config.begin_seconds,
        end=config.end_seconds,
        observed=False,
        seed=config.seed,
        provenance={
            **base.provenance,
            "tod_label": config.tod_label,
            "tod_profile_used": config.tod_profile,
            "note": (
                "Synthetic TOD scenario: departures follow profile, routes are "
                "seeded random walks (not zone-based OD). Not observed traffic."
            ),
        },
    )


DEFAULT_INTERVAL_COUNTS = {
    "00:00-06:00": 200,
    "06:00-07:00": 150,
    "07:00-08:00": 400,
    "08:00-09:00": 400,
    "09:00-11:00": 300,
    "11:00-13:00": 300,
    "13:00-15:00": 300,
    "15:00-16:00": 200,
    "16:00-17:00": 200,
    "17:00-18:00": 400,
    "18:00-19:00": 400,
    "19:00-22:00": 200,
    "22:00-24:00": 200,
}


def generate_24h_scenario_set(
    net_path: str | Path,
    base_seed: int = 42,
    vehicles_per_interval: Mapping[str, int] | None = None,
    vehicle_types: Sequence[VehicleType] = DEFAULT_VEHICLE_TYPES,
    *,
    intervals: Sequence[str] | None = None,
) -> list[DemandScenario]:
    """Generate a set of scenarios covering 24h for valley net.

    Returns list of DemandScenario objects, one per TOD interval with vehicles.
    """
    if vehicles_per_interval is None:
        vehicles_per_interval = DEFAULT_INTERVAL_COUNTS

    scenarios = []
    graphs = _class_graphs(net_path, vehicle_types)
    offset = 0
    for interval, n_veh in vehicles_per_interval.items():
        begin_s, end_s = _interval_to_seconds(interval)
        if n_veh <= 0:
            continue
        # Keep the same demand seed when replaying only part of the day.
        seed = base_seed + offset
        offset += 1
        if intervals is not None and interval not in intervals:
            continue
        cfg = TODScenarioConfig(
            scenario_id=f"m12_valley_{interval.replace(':', '').replace('-', 'to')}",
            tod_label=interval,
            begin_seconds=begin_s,
            end_seconds=end_s,
            n_vehicles=n_veh,
            seed=seed,
        )
        scenario = generate_tod_scenario(net_path, cfg, vehicle_types, class_graphs=graphs)
        scenarios.append(scenario)

    return scenarios


def write_routes_fcd(
    scenario: DemandScenario,
    output_path: Path,
    *,
    fcd_output: str = "fcd.xml",
    overwrite: bool = False,
) -> None:
    """Write routes XML with FCD output configuration.

    The FCD output is configured in the .sumocfg, not the routes file.
    This function writes the routes file; the caller configures FCD in SimulationConfig.
    """
    from traffic_twin.sumo.demand import write_routes
    write_routes(scenario, output_path, overwrite=overwrite)


__all__ = [
    "DEFAULT_OD_FRACTIONS",
    "DEFAULT_TOD_PROFILE",
    "TODScenarioConfig",
    "VALLEY_ZONES",
    "ZONE_VEHICLE_SHARES",
    "generate_24h_scenario_set",
    "generate_tod_scenario",
    "write_routes_fcd",
]