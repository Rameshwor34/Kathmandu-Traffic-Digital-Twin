"""Deterministic road-edge conversion.

One directed graph edge becomes exactly one SUMO edge, so directionality and
parallel ways survive conversion instead of being flattened. Every SUMO edge keeps
its source ``osmid``, and its lane count and speed are recorded with the provenance
that produced them.

Geometry is transformed into the projected CRS and measured there; an edge whose
geometry cannot be measured is reported and excluded rather than given a guessed
length.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

import networkx as nx
from shapely.errors import GEOSException
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry
from shapely.wkt import loads as load_wkt

from traffic_twin.sumo.junctions import JunctionMapping
from traffic_twin.sumo.lane_policy import LaneSpeedPolicy, decide_lane_and_speed
from traffic_twin.sumo.network_schema import (
    ConversionWarning,
    SumoEdge,
    SumoLane,
    sanitize_id,
)

DEFAULT_TARGET_CRS = "EPSG:32645"

#: SUMO edge priority by OSM class. Higher is more important for junction logic.
PRIORITY_BY_CLASS: Mapping[str, int] = {
    "motorway": 13,
    "trunk": 12,
    "primary": 11,
    "secondary": 10,
    "tertiary": 9,
    "unclassified": 8,
    "residential": 7,
    "living_street": 6,
    "service": 5,
    "track": 4,
    "road": 3,
}
DEFAULT_PRIORITY = 3


class EdgeConversionError(ValueError):
    """Raised when edges cannot be derived from the graph."""


@dataclass(frozen=True)
class EdgeConversion:
    """Converted edges plus the mapping back to their source graph edges."""

    edges: tuple[SumoEdge, ...]
    by_graph_edge: Mapping[tuple[str, str, str], SumoEdge]
    warnings: tuple[ConversionWarning, ...]

    def __post_init__(self) -> None:
        if not self.edges:
            raise EdgeConversionError("a converted network needs at least one edge")


def sumo_edge_id(u: Any, v: Any, key: Any, osmid: Any) -> str:
    """Stable SUMO edge id that keeps direction, key and source way visible."""
    return f"e{sanitize_id(osmid)}_{sanitize_id(u)}_{sanitize_id(v)}_{sanitize_id(key)}"


def _as_geometry(value: Any) -> BaseGeometry | None:
    if value is None:
        return None
    if isinstance(value, BaseGeometry):
        return value
    if isinstance(value, str):
        try:
            return load_wkt(value)
        except (GEOSException, ValueError, TypeError):
            return None
    return None


def _projector(graph: nx.MultiDiGraph, target_crs: str):
    from pyproj import CRS, Transformer

    source_crs = str(graph.graph.get("crs") or "EPSG:4326")
    source = CRS.from_user_input(source_crs)
    if not source.is_geographic:
        return None
    target = CRS.from_user_input(target_crs)
    return Transformer.from_crs(source, target, always_xy=True)


def _straight_shape(junctions: JunctionMapping, u: str, v: str) -> tuple[tuple[float, float], ...]:
    start = junctions.by_graph_node[u]
    end = junctions.by_graph_node[v]
    return ((float(start.x), float(start.y)), (float(end.x), float(end.y)))


def build_edges(
    graph: nx.MultiDiGraph,
    junctions: JunctionMapping,
    *,
    policy: LaneSpeedPolicy | None = None,
    target_crs: str = DEFAULT_TARGET_CRS,
) -> EdgeConversion:
    """Convert every directed graph edge whose endpoints and geometry are usable."""
    if not isinstance(graph, nx.MultiDiGraph):
        raise EdgeConversionError("edge conversion requires a directed multigraph")
    if graph.number_of_edges() == 0:
        raise EdgeConversionError("edge conversion requires a non-empty graph")

    from shapely import transform as shapely_transform

    transformer = _projector(graph, target_crs)

    edges: list[SumoEdge] = []
    by_graph_edge: dict[tuple[str, str, str], SumoEdge] = {}
    warnings: list[ConversionWarning] = []

    for u, v, key, data in sorted(
        graph.edges(keys=True, data=True),
        key=lambda item: (str(item[0]), str(item[1]), str(item[2])),
    ):
        source_edge_id = f"{u}->{v}#{key}"
        u_text, v_text = str(u), str(v)
        if u_text not in junctions.by_graph_node or v_text not in junctions.by_graph_node:
            warnings.append(
                ConversionWarning(
                    code="missing_node_reference",
                    message="edge endpoint has no converted junction and the edge was excluded",
                    context={"graph_edge": source_edge_id},
                )
            )
            continue

        node_u = junctions.by_graph_node[u_text]
        node_v = junctions.by_graph_node[v_text]

        geometry = _as_geometry(data.get("geometry"))
        if geometry is not None and transformer is not None:
            try:
                geometry = shapely_transform(geometry, transformer.transform, interleaved=False)
            except (GEOSException, ValueError):
                geometry = None

        if geometry is None or geometry.is_empty:
            shape = _straight_shape(junctions, u_text, v_text)
        else:
            shape = tuple((float(x), float(y)) for x, y in geometry.coords)

        if len(shape) < 2:
            warnings.append(
                ConversionWarning(
                    code="invalid_geometry",
                    message="edge geometry has fewer than two coordinates and was excluded",
                    context={"graph_edge": source_edge_id},
                )
            )
            continue

        length = LineString(shape).length
        if not math.isfinite(length) or length <= 0:
            warnings.append(
                ConversionWarning(
                    code="invalid_geometry",
                    message="edge length is not measurable and the edge was excluded",
                    context={"graph_edge": source_edge_id},
                )
            )
            continue

        decision = decide_lane_and_speed(data, policy=policy)
        lanes = tuple(
            SumoLane(index=index, speed=decision.speed_ms, length=length)
            for index in range(decision.lanes)
        )

        highway = data.get("highway")
        edge = SumoEdge(
            id=sumo_edge_id(u, v, key, data.get("osmid", "unknown")),
            from_node=node_u.id,
            to_node=node_v.id,
            lanes=lanes,
            source_osmid=None if data.get("osmid") is None else str(data.get("osmid")),
            highway=None if highway is None else str(highway),
            priority=PRIORITY_BY_CLASS.get(str(highway), DEFAULT_PRIORITY),
            shape=shape,
            lanes_origin=decision.lanes_origin,
            speed_origin=decision.speed_origin,
        )
        edges.append(edge)
        by_graph_edge[(u_text, v_text, str(key))] = edge

        if decision.lanes_origin != "observed" or decision.speed_origin != "observed":
            warnings.append(
                ConversionWarning(
                    code="lane_policy_default_applied",
                    message="lane count and/or speed came from the modelling policy, not from tags",
                    context={
                        "graph_edge": source_edge_id,
                        "lanes_origin": decision.lanes_origin,
                        "speed_origin": decision.speed_origin,
                    },
                )
            )

    if not edges:
        raise EdgeConversionError(
            "no graph edge could be converted; nothing would be written"
        )

    return EdgeConversion(
        edges=tuple(edges), by_graph_edge=by_graph_edge, warnings=tuple(warnings)
    )


__all__ = [
    "DEFAULT_PRIORITY",
    "DEFAULT_TARGET_CRS",
    "EdgeConversion",
    "EdgeConversionError",
    "PRIORITY_BY_CLASS",
    "build_edges",
    "sumo_edge_id",
]
