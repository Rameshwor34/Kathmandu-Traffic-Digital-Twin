"""GraphML round-trip integrity validation.

GraphML is a lossy container. Serialization can stringify numbers, reorder
lists, drop multigraph keys, and rewrite geometry at finite decimal precision.
A reload that "succeeded" therefore proves very little on its own.

This module compares the saved graph against its reloaded form and fails when
anything a later stage depends on has changed: node identity, directed edge
identity and keys, coordinates, traffic-control node tags, policy annotations,
lengths, access tags, and edge geometry.
"""

from __future__ import annotations

import ast
import json
import math
from typing import Any, Iterable, Mapping

import networkx as nx
from shapely.errors import GEOSException
from shapely.wkt import loads as load_wkt

from traffic_twin.extraction.attributes import POLICY_NODE_TAGS

#: OSMnx writes WKT at finite decimal precision, so geometry is compared with a
#: tolerance rather than bit-for-bit equality.
GEOMETRY_TOLERANCE = 1e-6

DEFAULT_REQUIRED_EDGE_ATTRIBUTES = (
    "osmid",
    "highway",
    "traffic_twin_policy_id",
)


class GraphmlError(ValueError):
    """Raised when a GraphML round trip changed simulation-relevant semantics."""


def normalized_value(value: Any) -> Any:
    """Normalize a scalar or list tag without conflating list order."""
    if isinstance(value, dict):
        return tuple(
            sorted(
                (str(key), normalized_value(item)) for key, item in value.items()
            )
        )
    if isinstance(value, (list, tuple)):
        return tuple(normalized_value(item) for item in value)

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return value
        if isinstance(parsed, (dict, list, tuple)):
            return normalized_value(parsed)

    return str(value)


def canonical_ids(values: Iterable[Any], label: str) -> set[str]:
    result = [str(value) for value in values]
    if len(result) != len(set(result)):
        raise GraphmlError(f"GraphML validation found colliding serialized {label}")
    return set(result)


def edge_identities(graph: nx.MultiDiGraph) -> set[tuple[str, str, str]]:
    identities = [
        (str(u), str(v), str(key)) for u, v, key in graph.edges(keys=True)
    ]
    if len(identities) != len(set(identities)):
        raise GraphmlError(
            "GraphML validation found colliding serialized directed edge keys"
        )
    return set(identities)


def edge_attribute_map(
    graph: nx.MultiDiGraph,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    return {
        (str(u), str(v), str(key)): data
        for u, v, key, data in graph.edges(keys=True, data=True)
    }


def geometry_from_graphml(
    value: Any, edge_identity: tuple[str, str, str]
):
    try:
        geometry = load_wkt(value) if isinstance(value, str) else value
    except (TypeError, ValueError, GEOSException) as exc:
        raise GraphmlError(
            f"GraphML validation found malformed geometry on edge {edge_identity}"
        ) from exc

    if not hasattr(geometry, "equals_exact"):
        raise GraphmlError(
            f"GraphML validation found a non-geometry value on edge {edge_identity}"
        )
    return geometry


def _check_structure(graph: nx.MultiDiGraph, reloaded: nx.MultiDiGraph) -> None:
    if not graph.is_directed() or not reloaded.is_directed():
        raise GraphmlError("GraphML roundtrip did not preserve directedness")
    if not graph.is_multigraph() or not reloaded.is_multigraph():
        raise GraphmlError("GraphML roundtrip did not preserve multigraph keys")

    expected_nodes = canonical_ids(graph.nodes, "node IDs")
    actual_nodes = canonical_ids(reloaded.nodes, "node IDs")
    if expected_nodes != actual_nodes:
        raise GraphmlError("GraphML roundtrip changed node IDs")

    if edge_identities(graph) != edge_identities(reloaded):
        raise GraphmlError(
            "GraphML roundtrip changed directed edge identities or keys"
        )


def _check_signal_nodes(graph: nx.MultiDiGraph, reloaded: nx.MultiDiGraph) -> None:
    expected = {
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    }
    actual = {
        str(node_id)
        for node_id, data in reloaded.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    }
    if expected != actual:
        raise GraphmlError("GraphML roundtrip changed traffic-signal node IDs")


def _check_nodes(
    graph: nx.MultiDiGraph,
    reloaded: nx.MultiDiGraph,
    node_tags: Iterable[str],
) -> None:
    source_nodes = {str(node_id): data for node_id, data in graph.nodes(data=True)}
    loaded_nodes = {str(node_id): data for node_id, data in reloaded.nodes(data=True)}

    for node_id, source_data in source_nodes.items():
        loaded_data = loaded_nodes[node_id]
        for coordinate in ("x", "y"):
            try:
                source_value = float(source_data[coordinate])
                loaded_value = float(loaded_data[coordinate])
            except (KeyError, TypeError, ValueError) as exc:
                raise GraphmlError(
                    f"GraphML node {node_id} is missing valid {coordinate} coordinates"
                ) from exc
            if not math.isfinite(source_value) or not math.isfinite(loaded_value):
                raise GraphmlError(
                    f"GraphML node {node_id} has non-finite {coordinate} coordinates"
                )
            if not math.isclose(source_value, loaded_value, rel_tol=0, abs_tol=1e-9):
                raise GraphmlError(
                    f"GraphML roundtrip changed node {node_id} coordinate {coordinate}"
                )

        for key in node_tags:
            if key in source_data and (
                key not in loaded_data
                or normalized_value(source_data[key])
                != normalized_value(loaded_data[key])
            ):
                raise GraphmlError(
                    f"GraphML roundtrip changed node {node_id} tag {key}"
                )


def _check_edges(
    graph: nx.MultiDiGraph,
    reloaded: nx.MultiDiGraph,
    *,
    required: tuple[str, ...],
    access_tags: tuple[str, ...],
) -> None:
    source_edges = edge_attribute_map(graph)
    loaded_edges = edge_attribute_map(reloaded)

    for identity, source_data in source_edges.items():
        loaded_data = loaded_edges[identity]

        for key in required:
            if key not in source_data or key not in loaded_data:
                raise GraphmlError(
                    f"GraphML edge {identity} is missing required attribute {key}"
                )
            if normalized_value(source_data[key]) != normalized_value(
                loaded_data[key]
            ):
                raise GraphmlError(
                    f"GraphML roundtrip changed edge {identity} attribute {key}"
                )

        try:
            source_length = float(source_data["length"])
            loaded_length = float(loaded_data["length"])
        except (KeyError, TypeError, ValueError) as exc:
            raise GraphmlError(
                f"GraphML edge {identity} is missing a valid length"
            ) from exc
        if (
            not math.isfinite(source_length)
            or not math.isfinite(loaded_length)
            or not math.isclose(source_length, loaded_length, rel_tol=1e-12)
        ):
            raise GraphmlError(f"GraphML roundtrip changed edge {identity} length")

        for key in (*access_tags, "lanes", "maxspeed"):
            if key not in source_data:
                continue
            if key not in loaded_data or (
                normalized_value(source_data[key])
                != normalized_value(loaded_data[key])
            ):
                raise GraphmlError(
                    f"GraphML roundtrip changed edge {identity} attribute {key}"
                )

        if "geometry" in source_data:
            if "geometry" not in loaded_data:
                raise GraphmlError(
                    f"GraphML roundtrip removed edge {identity} geometry"
                )
            source_geometry = geometry_from_graphml(source_data["geometry"], identity)
            loaded_geometry = geometry_from_graphml(loaded_data["geometry"], identity)
            if not source_geometry.equals_exact(loaded_geometry, tolerance=GEOMETRY_TOLERANCE):
                raise GraphmlError(
                    f"GraphML roundtrip changed edge {identity} geometry"
                )


def validate_graphml_roundtrip(
    graph: nx.MultiDiGraph,
    reloaded: nx.MultiDiGraph,
    settings: Mapping[str, Any],
    *,
    node_tags: Iterable[str] = POLICY_NODE_TAGS,
    required_edge_attributes: Iterable[str] = DEFAULT_REQUIRED_EDGE_ATTRIBUTES,
) -> None:
    """Assert that saving and reloading preserved every required semantic.

    Raises:
        GraphmlError: directedness, keys, IDs, coordinates, tags, lengths,
            access metadata or geometry changed, or the configured access-tag
            list is unusable.
    """
    _check_structure(graph, reloaded)

    preserve_access_tags = settings.get("preserve_access_tags")
    if not isinstance(preserve_access_tags, list) or any(
        not isinstance(tag, str) for tag in preserve_access_tags
    ):
        raise GraphmlError(
            "GraphML validation requires a list of preserved access tags"
        )

    _check_signal_nodes(graph, reloaded)
    _check_nodes(graph, reloaded, tuple(node_tags))
    _check_edges(
        graph,
        reloaded,
        required=tuple(required_edge_attributes),
        access_tags=tuple(preserve_access_tags),
    )


__all__ = [
    "DEFAULT_REQUIRED_EDGE_ATTRIBUTES",
    "GEOMETRY_TOLERANCE",
    "GraphmlError",
    "canonical_ids",
    "edge_attribute_map",
    "edge_identities",
    "geometry_from_graphml",
    "normalized_value",
    "validate_graphml_roundtrip",
]
