"""Synthetic traffic-demand scenarios.

There is no calibrated Kathmandu demand in this project. Every scenario produced
here is **synthetic**, and the schema makes that impossible to forget: a scenario
claims ``observed=True`` and construction fails, because no observation source
exists to justify it.

A scenario is a deterministic list of vehicle types and routes with explicit
departure times, a declared seed and declared provenance, so a run can be repeated
exactly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence
from pathlib import Path

from traffic_twin.sumo.network_schema import SchemaError, SumoNetwork, sanitize_id
from traffic_twin.sumo.writer import atomic_write_text

SYNTHETIC = "synthetic"
SUPPORTED_VCLASSES = ("passenger", "bus", "truck", "motorcycle", "taxi", "emergency")


class DemandError(ValueError):
    """Raised when a demand scenario is internally inconsistent."""


@dataclass(frozen=True)
class VehicleType:
    """A synthetic vehicle class."""

    id: str
    vclass: str = "passenger"
    length: float = 5.0
    max_speed: float = 13.89
    accel: float = 2.6
    decel: float = 4.5
    sigma: float = 0.5

    def __post_init__(self) -> None:
        if not self.id:
            raise DemandError("vehicle type id is required")
        if self.vclass not in SUPPORTED_VCLASSES:
            raise DemandError(f"unsupported vclass: {self.vclass!r}")
        for name in ("length", "max_speed", "accel", "decel", "sigma"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise DemandError(f"vehicle type {self.id} has an invalid {name}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "vclass": self.vclass,
            "length": round(self.length, 3),
            "max_speed": round(self.max_speed, 3),
            "accel": round(self.accel, 3),
            "decel": round(self.decel, 3),
            "sigma": round(self.sigma, 3),
        }


@dataclass(frozen=True)
class VehicleRoute:
    """One synthetic vehicle departing at an explicit time."""

    id: str
    edges: tuple[str, ...]
    depart: float
    vehicle_type: str = "passenger"
    depart_lane: str = "best"

    def __post_init__(self) -> None:
        if not self.id:
            raise DemandError("route id is required")
        if len(self.edges) < 2:
            raise DemandError(f"route {self.id} needs at least two edges")
        if not math.isfinite(self.depart) or self.depart < 0:
            raise DemandError(f"route {self.id} departure must be finite and non-negative")

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.vehicle_type,
            "depart": round(self.depart, 3),
            "departLane": self.depart_lane,
            "edges": list(self.edges),
        }


@dataclass(frozen=True)
class DemandScenario:
    """A complete synthetic scenario with its provenance."""

    scenario_id: str
    vehicle_types: tuple[VehicleType, ...]
    routes: tuple[VehicleRoute, ...]
    begin: float = 0.0
    end: float = 3600.0
    observed: bool = False
    seed: int = 0
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.observed:
            raise DemandError(
                "this project has no observed traffic demand; a scenario cannot be "
                "labelled observed"
            )
        if not self.scenario_id:
            raise DemandError("scenario id is required")
        if not self.vehicle_types:
            raise DemandError("a scenario needs at least one vehicle type")
        type_ids = [item.id for item in self.vehicle_types]
        if len(set(type_ids)) != len(type_ids):
            raise DemandError("duplicate vehicle type ids")
        if not self.routes:
            raise DemandError("a scenario needs at least one route")
        route_ids = [item.id for item in self.routes]
        if len(set(route_ids)) != len(route_ids):
            raise DemandError("duplicate route ids")
        if self.end <= self.begin:
            raise DemandError("scenario end must be after begin")
        if not isinstance(self.seed, int):
            raise DemandError("scenario seed must be an integer")
        for route in self.routes:
            if route.vehicle_type not in type_ids:
                raise DemandError(
                    f"route {route.id} uses undeclared vehicle type {route.vehicle_type}"
                )
            if not (self.begin <= route.depart <= self.end):
                raise DemandError(
                    f"route {route.id} departs outside the scenario window"
                )

    @property
    def labels(self) -> dict[str, Any]:
        return {
            "source": SYNTHETIC,
            "observed": False,
            "scenario_id": self.scenario_id,
            "seed": self.seed,
            "note": (
                "Synthetic demand generated for pipeline testing. It is not a "
                "measurement of Kathmandu traffic."
            ),
        }

    def counts(self) -> dict[str, Any]:
        return {
            "vehicle_type_count": len(self.vehicle_types),
            "route_count": len(self.routes),
            "vclass_counts": {
                vclass: sum(1 for route in self.routes if route.vehicle_type == vclass)
                for vclass in sorted({route.vehicle_type for route in self.routes})
            },
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "labels": self.labels,
            "counts": self.counts(),
            "begin": self.begin,
            "end": self.end,
            "vehicle_types": [item.as_dict() for item in self.vehicle_types],
            "routes": [
                route.as_dict() for route in sorted(self.routes, key=lambda item: (item.depart, item.id))
            ],
            "provenance": {str(key): self.provenance[key] for key in sorted(self.provenance)},
        }

    def unknown_edges(self, network: SumoNetwork) -> list[str]:
        """Edges named by routes that the converted network does not contain."""
        known = {edge.id for edge in network.edges}
        missing = sorted({name for route in self.routes for name in route.edges if name not in known})
        return missing


def scenario_from_edge_sequence(
    *,
    scenario_id: str,
    paths: Sequence[Sequence[str]],
    vehicle_types: Iterable[VehicleType] = (VehicleType("passenger"),),
    begin: float = 0.0,
    end: float = 3600.0,
    seed: int = 0,
) -> DemandScenario:
    """Build a scenario from explicit edge sequences, one vehicle per path."""
    types = tuple(vehicle_types)
    if not types:
        raise DemandError("at least one vehicle type is required")
    routes = tuple(
        VehicleRoute(
            id=f"veh_{index:04d}",
            edges=tuple(path),
            depart=begin + index * 0.0,
            vehicle_type=types[index % len(types)].id,
        )
        for index, path in enumerate(paths)
    )
    return DemandScenario(
        scenario_id=scenario_id,
        vehicle_types=types,
        routes=routes,
        begin=begin,
        end=end,
        seed=seed,
        provenance={"generator": "scenario_from_edge_sequence", "source": SYNTHETIC},
    )


def render_routes_xml(scenario: DemandScenario) -> str:
    """Render a deterministic ``.rou.xml`` document."""
    import xml.etree.ElementTree as ET

    root = ET.Element(
        "routes",
        {
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
            "xsi:noNamespaceSchemaLocation": "http://sumo.dlr.de/xsd/routes_file.xsd",
        },
    )
    for vehicle_type in sorted(scenario.vehicle_types, key=lambda item: item.id):
        ET.SubElement(
            root,
            "vType",
            {
                "id": sanitize_id(vehicle_type.id),
                "vClass": vehicle_type.vclass,
                "length": f"{vehicle_type.length:.3f}",
                "maxSpeed": f"{vehicle_type.max_speed:.3f}",
                "accel": f"{vehicle_type.accel:.3f}",
                "decel": f"{vehicle_type.decel:.3f}",
                "sigma": f"{vehicle_type.sigma:.3f}",
            },
        )
    for route in sorted(scenario.routes, key=lambda item: (item.depart, item.id)):
        vehicle = ET.SubElement(
            root,
            "vehicle",
            {
                "id": sanitize_id(route.id),
                "type": sanitize_id(route.vehicle_type),
                "depart": f"{route.depart:.3f}",
                "departLane": route.depart_lane,
            },
        )
        ET.SubElement(vehicle, "route", {"edges": " ".join(route.edges)})

    ET.indent(root, space="    ")
    return ET.tostring(root, encoding="unicode") + "\n"


def write_routes(scenario: DemandScenario, path: Path, *, overwrite: bool = False) -> Path:
    """Write a synthetic route file atomically."""
    if not scenario.routes:
        raise SchemaError("refusing to write a scenario with no routes")
    return atomic_write_text(Path(path), render_routes_xml(scenario), overwrite=overwrite)


__all__ = [
    "DemandError",
    "DemandScenario",
    "SUPPORTED_VCLASSES",
    "SYNTHETIC",
    "VehicleRoute",
    "VehicleType",
    "render_routes_xml",
    "scenario_from_edge_sequence",
    "write_routes",
]
