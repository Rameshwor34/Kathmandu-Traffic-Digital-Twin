"""Typed structures for a converted SUMO network.

Every converted element keeps its **source identity** (the OSM node or way it came
from) so a later audit can trace a junction or edge back to OpenStreetMap. The
schema also separates three kinds of fact that are easy to conflate:

* geometry and topology derived from the source graph,
* attribute values copied from source tags,
* attribute values produced by a declared modelling policy.

`ConversionWarning` exists for the fourth case: something that could not be
converted, which must be reported rather than silently dropped.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

NODE_TYPE_PRIORITY = "priority"
NODE_TYPE_TRAFFIC_LIGHT = "traffic_light"
NODE_TYPES = (NODE_TYPE_PRIORITY, NODE_TYPE_TRAFFIC_LIGHT, "dead_end", "internal")

WARNING_CODES = (
    "missing_coordinate",
    "missing_node_reference",
    "invalid_geometry",
    "unsupported_road_class",
    "invented_signal_program",
    "signal_program_unavailable",
    "turn_restrictions_unsupported",
    "duplicate_id",
    "lane_policy_default_applied",
)


class SchemaError(ValueError):
    """Raised when converted structures are internally inconsistent."""


@dataclass(frozen=True)
class ConversionWarning:
    """A conversion problem that was handled rather than hidden."""

    code: str
    message: str
    context: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.code not in WARNING_CODES:
            raise SchemaError(f"unknown warning code: {self.code!r}")
        if not isinstance(self.message, str) or not self.message.strip():
            raise SchemaError("warning message must be a non-empty string")

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "context": {str(key): self.context[key] for key in sorted(self.context)},
        }


@dataclass(frozen=True)
class SumoNode:
    """A SUMO junction derived from one graph node."""

    id: str
    x: float
    y: float
    type: str = NODE_TYPE_PRIORITY
    source_osm_node: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise SchemaError("node id must be a non-empty string")
        for coordinate in (self.x, self.y):
            if not math.isfinite(float(coordinate)):
                raise SchemaError(f"node {self.id} coordinate must be finite")
        if self.type not in NODE_TYPES:
            raise SchemaError(f"unsupported node type: {self.type!r}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "x": round(float(self.x), 3),
            "y": round(float(self.y), 3),
            "type": self.type,
            "source_osm_node": self.source_osm_node,
        }


@dataclass(frozen=True)
class SumoLane:
    """One SUMO lane. Index 0 is the rightmost lane."""

    index: int
    speed: float
    length: float
    allow: str | None = None

    def __post_init__(self) -> None:
        if self.index < 0:
            raise SchemaError("lane index must not be negative")
        if not math.isfinite(self.speed) or self.speed <= 0:
            raise SchemaError("lane speed must be finite and positive")
        if not math.isfinite(self.length) or self.length <= 0:
            raise SchemaError("lane length must be finite and positive")

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "index": self.index,
            "speed": round(self.speed, 3),
            "length": round(self.length, 3),
        }
        if self.allow is not None:
            payload["allow"] = self.allow
        return payload


@dataclass(frozen=True)
class SumoEdge:
    """A directed SUMO edge derived from one directed graph edge."""

    id: str
    from_node: str
    to_node: str
    lanes: tuple[SumoLane, ...]
    source_osmid: str | None = None
    highway: str | None = None
    priority: int = 1
    shape: tuple[tuple[float, float], ...] = ()
    lanes_origin: str = "default"
    speed_origin: str = "default"

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise SchemaError("edge id must be a non-empty string")
        if not self.lanes:
            raise SchemaError(f"edge {self.id} must have at least one lane")
        indices = [lane.index for lane in self.lanes]
        if indices != list(range(len(self.lanes))):
            raise SchemaError(f"edge {self.id} lane indices must be 0..n-1 in order")
        for lane in self.lanes:
            if not math.isfinite(lane.length) or lane.length <= 0:
                raise SchemaError(f"edge {self.id} lane length must be positive")
        if self.lanes_origin not in ("observed", "default", "assumed"):
            raise SchemaError("lanes_origin must be observed, default or assumed")
        if self.speed_origin not in ("observed", "default", "assumed"):
            raise SchemaError("speed_origin must be observed, default or assumed")

    @property
    def length(self) -> float:
        return self.lanes[0].length

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "from": self.from_node,
            "to": self.to_node,
            "num_lanes": len(self.lanes),
            "priority": self.priority,
            "source_osmid": self.source_osmid,
            "highway": self.highway,
            "lanes": [lane.as_dict() for lane in self.lanes],
            "shape": [[round(x, 3), round(y, 3)] for x, y in self.shape],
            "lanes_origin": self.lanes_origin,
            "speed_origin": self.speed_origin,
        }


@dataclass(frozen=True)
class SumoConnection:
    """A permitted movement from one edge to another through a junction."""

    from_edge: str
    to_edge: str
    from_lane: int = 0
    to_lane: int = 0

    def __post_init__(self) -> None:
        if self.from_lane < 0 or self.to_lane < 0:
            raise SchemaError("connection lane indices must not be negative")

    def as_dict(self) -> dict[str, Any]:
        return {
            "from": self.from_edge,
            "to": self.to_edge,
            "fromLane": self.from_lane,
            "toLane": self.to_lane,
        }


@dataclass(frozen=True)
class SumoTrafficLight:
    """A signal-controlled junction. Timings are never derived from OSM."""

    id: str
    node_id: str
    program_id: str = "osm_derived"
    phases: tuple[Mapping[str, Any], ...] = ()
    synthetic: bool = True
    source_osm_node: str | None = None

    def __post_init__(self) -> None:
        if not self.id or not self.node_id or not self.program_id:
            raise SchemaError("traffic light id, node id and program id are required")
        if self.phases and not self.synthetic:
            raise SchemaError(
                f"traffic light {self.id} has phases but is not labelled synthetic; "
                "OSM does not carry signal timings"
            )
        for phase in self.phases:
            if "duration" not in phase or "state" not in phase:
                raise SchemaError("every phase needs a duration and a state")

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "node_id": self.node_id,
            "program_id": self.program_id,
            "synthetic": self.synthetic,
            "phases": [dict(phase) for phase in self.phases],
            "source_osm_node": self.source_osm_node,
        }


@dataclass(frozen=True)
class SumoNetwork:
    """A complete converted network plus its provenance and warnings."""

    nodes: tuple[SumoNode, ...]
    edges: tuple[SumoEdge, ...]
    connections: tuple[SumoConnection, ...] = ()
    traffic_lights: tuple[SumoTrafficLight, ...] = ()
    warnings: tuple[ConversionWarning, ...] = ()
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Structural self-consistency, before any XML is written."""
        node_ids = [node.id for node in self.nodes]
        if len(set(node_ids)) != len(node_ids):
            raise SchemaError("duplicate junction ids")
        edge_ids = [edge.id for edge in self.edges]
        if len(set(edge_ids)) != len(edge_ids):
            raise SchemaError("duplicate edge ids")

        known_nodes = set(node_ids)
        known_edges = set(edge_ids)
        for edge in self.edges:
            for endpoint in (edge.from_node, edge.to_node):
                if endpoint not in known_nodes:
                    raise SchemaError(
                        f"edge {edge.id} references unknown junction {endpoint}"
                    )
        for connection in self.connections:
            if connection.from_edge not in known_edges:
                raise SchemaError(
                    f"connection references unknown from-edge {connection.from_edge}"
                )
            if connection.to_edge not in known_edges:
                raise SchemaError(
                    f"connection references unknown to-edge {connection.to_edge}"
                )
        for light in self.traffic_lights:
            if light.node_id not in known_nodes:
                raise SchemaError(
                    f"traffic light {light.id} references unknown junction {light.node_id}"
                )

    def counts(self) -> dict[str, int]:
        return {
            "junction_count": len(self.nodes),
            "edge_count": len(self.edges),
            "lane_count": sum(len(edge.lanes) for edge in self.edges),
            "connection_count": len(self.connections),
            "traffic_light_count": len(self.traffic_lights),
            "warning_count": len(self.warnings),
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "counts": self.counts(),
            "nodes": [node.as_dict() for node in self.nodes],
            "edges": [edge.as_dict() for edge in self.edges],
            "connections": [connection.as_dict() for connection in self.connections],
            "traffic_lights": [light.as_dict() for light in self.traffic_lights],
            "warnings": [warning.as_dict() for warning in self.warnings],
            "provenance": {str(key): self.provenance[key] for key in sorted(self.provenance)},
        }

    def warning_codes(self) -> list[str]:
        return sorted({warning.code for warning in self.warnings})


def sanitize_id(value: Any) -> str:
    """Produce a SUMO-safe identifier from an arbitrary source id.

    SUMO ids are strings, but embedded quotes or whitespace break XML attributes
    and downstream tools, so anything outside ``[A-Za-z0-9_.:-]`` becomes ``_``.
    """
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-")
    text = str(value)
    cleaned = "".join(character if character in allowed else "_" for character in text)
    if not cleaned:
        raise SchemaError("cannot build an identifier from an empty value")
    return cleaned


__all__ = [
    "ConversionWarning",
    "NODE_TYPES",
    "NODE_TYPE_PRIORITY",
    "NODE_TYPE_TRAFFIC_LIGHT",
    "SchemaError",
    "SumoConnection",
    "SumoEdge",
    "SumoLane",
    "SumoNetwork",
    "SumoNode",
    "SumoTrafficLight",
    "WARNING_CODES",
    "sanitize_id",
]
