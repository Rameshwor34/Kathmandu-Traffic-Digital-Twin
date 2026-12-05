"""Deterministic junction mapping from the road graph.

Each graph node becomes exactly one SUMO junction, or is reported as a warning and
excluded. Compatibility is preserved in one direction only: every SUMO junction
records the OSM node it came from, so a conversion can be audited backwards.

Coordinates are transformed into the projected CRS and written in **metres**.
SUMO networks are metric; writing degrees would silently produce a network roughly
100,000 times too small.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping

import networkx as nx

from traffic_twin.analysis.contracts import AnalysisError, require_crs
from traffic_twin.sumo.network_schema import (
    NODE_TYPE_PRIORITY,
    NODE_TYPE_TRAFFIC_LIGHT,
    ConversionWarning,
    SumoNode,
    sanitize_id,
)

DEFAULT_TARGET_CRS = "EPSG:32645"
SIGNAL_TAG = "highway"
SIGNAL_VALUE = "traffic_signals"


class JunctionMappingError(ValueError):
    """Raised when junctions cannot be derived from the graph."""


@dataclass(frozen=True)
class JunctionMapping:
    """The graph-node to SUMO-junction mapping, with anything excluded."""

    nodes: tuple[SumoNode, ...]
    by_graph_node: Mapping[str, SumoNode]
    warnings: tuple[ConversionWarning, ...]

    def __post_init__(self) -> None:
        if not self.nodes:
            raise JunctionMappingError("a converted network needs at least one junction")

    def junction_id(self, graph_node: Any) -> str | None:
        node = self.by_graph_node.get(str(graph_node))
        return None if node is None else node.id


def sumo_junction_id(graph_node: Any) -> str:
    """Stable SUMO junction id for a graph node."""
    return f"j{sanitize_id(graph_node)}"


def _projector(graph: nx.MultiDiGraph, target_crs: str):
    from pyproj import CRS, Transformer
    from pyproj.exceptions import CRSError

    source_crs = require_crs(graph)
    try:
        source = CRS.from_user_input(source_crs)
        target = CRS.from_user_input(target_crs)
    except (CRSError, TypeError, ValueError) as exc:
        raise JunctionMappingError(f"could not parse CRS values: {exc}") from exc

    if source.is_geographic:
        transformer = Transformer.from_crs(source, target, always_xy=True)
        return lambda lon, lat: transformer.transform(lon, lat)
    # Already projected: SUMO works in metres, so coordinates pass through.
    return lambda x, y: (x, y)


def build_junctions(
    graph: nx.MultiDiGraph,
    *,
    target_crs: str = DEFAULT_TARGET_CRS,
) -> JunctionMapping:
    """Map every graph node with usable coordinates to a SUMO junction."""
    if not isinstance(graph, nx.MultiDiGraph):
        raise JunctionMappingError("junction mapping requires a directed multigraph")
    if graph.number_of_nodes() == 0:
        raise JunctionMappingError("junction mapping requires a non-empty graph")

    project = _projector(graph, target_crs)

    nodes: list[SumoNode] = []
    by_graph_node: dict[str, SumoNode] = {}
    warnings: list[ConversionWarning] = []

    for node_id, data in sorted(graph.nodes(data=True), key=lambda item: str(item[0])):
        key = str(node_id)
        try:
            lon = float(data["x"])
            lat = float(data["y"])
        except (KeyError, TypeError, ValueError):
            warnings.append(
                ConversionWarning(
                    code="missing_coordinate",
                    message="graph node has no usable coordinate and was excluded",
                    context={"graph_node": key},
                )
            )
            continue
        if not math.isfinite(lon) or not math.isfinite(lat):
            warnings.append(
                ConversionWarning(
                    code="missing_coordinate",
                    message="graph node coordinate is not finite and was excluded",
                    context={"graph_node": key},
                )
            )
            continue

        try:
            x, y = project(lon, lat)
        except (TypeError, ValueError) as exc:
            warnings.append(
                ConversionWarning(
                    code="missing_coordinate",
                    message=f"graph node could not be projected: {exc}",
                    context={"graph_node": key},
                )
            )
            continue

        is_signal = str(data.get(SIGNAL_TAG, "")) == SIGNAL_VALUE
        node = SumoNode(
            id=sumo_junction_id(node_id),
            x=float(x),
            y=float(y),
            type=NODE_TYPE_TRAFFIC_LIGHT if is_signal else NODE_TYPE_PRIORITY,
            source_osm_node=key,
        )
        nodes.append(node)
        by_graph_node[key] = node

    if not nodes:
        raise JunctionMappingError(
            "no graph node had a usable coordinate; nothing could be converted"
        )

    return JunctionMapping(
        nodes=tuple(nodes), by_graph_node=by_graph_node, warnings=tuple(warnings)
    )


__all__ = [
    "DEFAULT_TARGET_CRS",
    "JunctionMapping",
    "JunctionMappingError",
    "build_junctions",
    "sumo_junction_id",
]
