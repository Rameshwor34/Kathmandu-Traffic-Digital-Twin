"""Graph construction invariants for the extracted road graph.

The invariants here describe what an OSM-derived directed multigraph must always
satisfy. They are deliberately *structural*: they say nothing about traffic, and
a graph that satisfies every one of them is still just a road network.

A violation is a defect in construction, not a data-quality observation, so the
checks raise instead of warning.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable

import networkx as nx
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry
from shapely.wkt import loads as load_wkt

DEFAULT_GEOMETRY_TOLERANCE = 1e-6


class GraphInvariantError(ValueError):
    """Raised when the extracted graph violates a structural invariant."""


@dataclass(frozen=True)
class GraphInvariantReport:
    """Measured facts established while checking the invariants."""

    node_count: int
    edge_count: int
    self_loop_count: int
    parallel_edge_pair_count: int
    edges_with_geometry: int
    edges_without_geometry: int
    weak_component_count: int
    largest_weak_component_nodes: int
    crs: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "node_count",
            "edge_count",
            "self_loop_count",
            "parallel_edge_pair_count",
            "edges_with_geometry",
            "edges_without_geometry",
            "weak_component_count",
            "largest_weak_component_nodes",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or value < 0:
                raise GraphInvariantError(f"{name} must be a non-negative integer")
        if self.edges_with_geometry + self.edges_without_geometry != self.edge_count:
            raise GraphInvariantError(
                "edges with and without geometry must sum to the edge count"
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "directed_edge_count": self.edge_count,
            "self_loop_count": self.self_loop_count,
            "parallel_edge_pair_count": self.parallel_edge_pair_count,
            "edges_with_geometry": self.edges_with_geometry,
            "edges_without_geometry": self.edges_without_geometry,
            "weak_component_count": self.weak_component_count,
            "largest_weak_component_nodes": self.largest_weak_component_nodes,
            "crs": self.crs,
            "warnings": list(self.warnings),
        }


def _as_geometry(value: Any) -> BaseGeometry:
    if isinstance(value, BaseGeometry):
        return value
    if isinstance(value, str):
        try:
            return load_wkt(value)
        except (GEOSException, ValueError, TypeError) as exc:
            raise GraphInvariantError(f"edge geometry is not valid WKT: {exc}") from exc
    raise GraphInvariantError(
        f"edge geometry must be a shapely geometry or WKT string, got {type(value).__name__}"
    )


def _coordinate(node_data: dict[str, Any], node_id: Any, axis: str) -> float:
    if axis not in node_data:
        raise GraphInvariantError(f"node {node_id} is missing the {axis} coordinate")
    try:
        value = float(node_data[axis])
    except (TypeError, ValueError) as exc:
        raise GraphInvariantError(
            f"node {node_id} has a non-numeric {axis} coordinate"
        ) from exc
    if not math.isfinite(value):
        raise GraphInvariantError(f"node {node_id} has a non-finite {axis} coordinate")
    return value


def parallel_edge_pairs(graph: nx.MultiDiGraph) -> int:
    """Count unordered node pairs carrying more than one directed edge."""
    pairs = 0
    seen: set[tuple[Any, Any]] = set()
    for u, v in graph.edges():
        if (u, v) in seen:
            continue
        seen.add((u, v))
        if graph.number_of_edges(u, v) > 1:
            pairs += 1
    return pairs


def assert_graph_invariants(
    graph: nx.MultiDiGraph,
    *,
    require_directed: bool = True,
    require_multigraph: bool = True,
    expected_crs: Iterable[str] | None = None,
    geometry_tolerance: float = DEFAULT_GEOMETRY_TOLERANCE,
) -> GraphInvariantReport:
    """Verify structural invariants and return the measured graph shape.

    Args:
        graph: The extracted graph, which is not modified.
        require_directed: Require a directed graph. One-way semantics are
            meaningless in an undirected graph.
        require_multigraph: Require parallel-edge support. Distinct OSM ways
            between the same nodes must not be silently merged.
        expected_crs: Acceptable CRS values for ``graph.graph["crs"]``.
        geometry_tolerance: Absolute tolerance when matching geometry endpoints
            to node coordinates.

    Raises:
        GraphInvariantError: any structural violation.
    """
    if require_directed and not graph.is_directed():
        raise GraphInvariantError("extracted graph must be directed")
    if require_multigraph and not graph.is_multigraph():
        raise GraphInvariantError("extracted graph must preserve parallel edges")

    node_count = graph.number_of_nodes()
    edge_count = graph.number_of_edges()
    if node_count == 0 or edge_count == 0:
        raise GraphInvariantError(
            f"extracted graph is empty (nodes={node_count}, edges={edge_count})"
        )

    crs = graph.graph.get("crs") if hasattr(graph, "graph") else None
    if expected_crs is not None:
        allowed = tuple(expected_crs)
        if crs is None:
            raise GraphInvariantError(
                "graph metadata is missing a CRS; coordinates would be ambiguous"
            )
        if not any(str(crs).lower() == str(value).lower() for value in allowed):
            raise GraphInvariantError(
                f"graph CRS {crs!r} is not one of the expected values {allowed}"
            )

    coordinates: dict[Any, tuple[float, float]] = {}
    for node_id, data in graph.nodes(data=True):
        coordinates[node_id] = (
            _coordinate(data, node_id, "x"),
            _coordinate(data, node_id, "y"),
        )

    identities: set[tuple[Any, Any, Any]] = set()
    self_loops = 0
    with_geometry = 0
    without_geometry = 0
    endpoint_mismatches: list[str] = []

    for u, v, key, data in graph.edges(keys=True, data=True):
        identity = (u, v, key)
        if identity in identities:
            raise GraphInvariantError(f"duplicate edge identity {identity}")
        identities.add(identity)
        if u == v:
            self_loops += 1

        geometry_value = data.get("geometry")
        if geometry_value is None:
            without_geometry += 1
            continue

        geometry = _as_geometry(geometry_value)
        if geometry.is_empty:
            raise GraphInvariantError(f"edge {identity} has empty geometry")
        with_geometry += 1

        start = geometry.coords[0]
        end = geometry.coords[-1]
        start_node = coordinates[u]
        end_node = coordinates[v]
        if not (
            math.isclose(start[0], start_node[0], abs_tol=geometry_tolerance)
            and math.isclose(start[1], start_node[1], abs_tol=geometry_tolerance)
        ):
            endpoint_mismatches.append(f"{identity} start")
        if not (
            math.isclose(end[0], end_node[0], abs_tol=geometry_tolerance)
            and math.isclose(end[1], end_node[1], abs_tol=geometry_tolerance)
        ):
            endpoint_mismatches.append(f"{identity} end")

    if endpoint_mismatches:
        preview = ", ".join(endpoint_mismatches[:5])
        raise GraphInvariantError(
            "edge geometry does not join its endpoint node coordinates: " + preview
        )

    components = list(nx.weakly_connected_components(graph))
    largest = max((len(component) for component in components), default=0)

    warnings: list[str] = []
    if self_loops:
        warnings.append(f"graph contains {self_loops} self-loop edge(s)")
    if len(components) > 1:
        warnings.append(
            f"graph has {len(components)} weakly connected components; "
            "connectivity is not the same as geographic contiguity"
        )

    return GraphInvariantReport(
        node_count=node_count,
        edge_count=edge_count,
        self_loop_count=self_loops,
        parallel_edge_pair_count=parallel_edge_pairs(graph),
        edges_with_geometry=with_geometry,
        edges_without_geometry=without_geometry,
        weak_component_count=len(components),
        largest_weak_component_nodes=largest,
        crs=None if crs is None else str(crs),
        warnings=tuple(warnings),
    )


__all__ = [
    "DEFAULT_GEOMETRY_TOLERANCE",
    "GraphInvariantError",
    "GraphInvariantReport",
    "assert_graph_invariants",
    "parallel_edge_pairs",
]
