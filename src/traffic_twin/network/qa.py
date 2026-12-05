"""Structured, non-mutating QA for OSMnx and NetworkX road graphs."""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Sequence
from statistics import mean, median
from typing import Any

import networkx as nx
from pyproj import CRS, Transformer
from pyproj.exceptions import CRSError
from shapely import transform as transform_geometry
from shapely.errors import GEOSException
from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

from traffic_twin.network.road_policy import POLICY_ID, evaluate_road_tags


_REQUIRED_EDGE_ATTRIBUTES = ("osmid", "highway", "length")
_ACCESS_TAGS = (
    "access",
    "vehicle",
    "motor_vehicle",
    "motorcar",
    "motorcycle",
    "moped",
    "bus",
    "psv",
    "hgv",
    "goods",
)
_CONDITIONAL_TAGS = (
    "access:conditional",
    "vehicle:conditional",
    "motor_vehicle:conditional",
)
_FEATURE_ID_LIMIT = 50


def _stable_value(value: Any) -> str:
    return f"{type(value).__name__}:{value!r}"


def _edge_id(u: Any, v: Any, key: Any) -> str:
    return f"{_stable_value(u)}->{_stable_value(v)}[{_stable_value(key)}]"


def _edge_rows(graph: nx.Graph) -> list[tuple[Any, Any, Any, dict[str, Any]]]:
    if graph.is_multigraph():
        rows = list(graph.edges(keys=True, data=True))
    else:
        rows = [
            (u, v, None, data)
            for u, v, data in graph.edges(data=True)
        ]
    return sorted(
        rows,
        key=lambda row: (
            _stable_value(row[0]),
            _stable_value(row[1]),
            _stable_value(row[2]),
        ),
    )


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _coordinate_is_valid(
    x: float,
    y: float,
    crs: CRS | None,
) -> bool:
    if not math.isfinite(x) or not math.isfinite(y):
        return False
    return not (
        crs is not None
        and crs.is_geographic
        and (not -180 <= x <= 180 or not -90 <= y <= 90)
    )


def _geometry_coordinates(geometry: BaseGeometry) -> list[tuple[float, float]]:
    if geometry.geom_type == "LineString":
        return [(float(coord[0]), float(coord[1])) for coord in geometry.coords]
    if geometry.geom_type == "MultiLineString":
        return [
            (float(coord[0]), float(coord[1]))
            for part in geometry.geoms
            for coord in part.coords
        ]
    return []


def _geometry_endpoints(
    geometry: BaseGeometry,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    if geometry.geom_type == "LineString":
        coordinates = list(geometry.coords)
        if not coordinates:
            return None
        return (
            (float(coordinates[0][0]), float(coordinates[0][1])),
            (float(coordinates[-1][0]), float(coordinates[-1][1])),
        )
    if geometry.geom_type == "MultiLineString":
        parts = list(geometry.geoms)
        if not parts or any(part.is_empty for part in parts):
            return None
        return (
            (float(parts[0].coords[0][0]), float(parts[0].coords[0][1])),
            (float(parts[-1].coords[-1][0]), float(parts[-1].coords[-1][1])),
        )
    return None


def _line_parts(value: Any) -> list[str]:
    if isinstance(value, (list, tuple, set, frozenset)):
        return sorted(str(item) for item in value)
    if value is None:
        return []
    return [str(value)]


def _decode_mapping(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _status_for_issues(issues: list[dict[str, Any]], section: str) -> str:
    section_issues = [item for item in issues if item["section"] == section]
    if any(item["severity"] == "ERROR" for item in section_issues):
        return "FAIL"
    if section_issues:
        return "WARNING"
    return "PASS"


def analyze_road_graph(
    graph: Any,
    *,
    study_area: BaseGeometry | None = None,
    study_area_crs: str | CRS = "EPSG:4326",
    expected_crs: str | CRS = "EPSG:4326",
    truncate_by_edge: bool = True,
) -> dict[str, Any]:
    """Validate graph integrity, spatial semantics, topology, and OSM tags.

    The graph is never modified. Missing OSMnx edge geometries are reported;
    endpoint chords may be used for spatial checks only and are not written
    back to the graph.
    """
    graph_type = type(graph).__name__
    if not isinstance(graph, nx.Graph):
        issue = {
            "section": "integrity",
            "severity": "ERROR",
            "code": "invalid_graph_type",
            "message": "Input must be a NetworkX Graph instance.",
            "feature_ids": [],
            "affected_count": 1,
        }
        return {
            "schema_version": 1,
            "graph": {
                "type": graph_type,
                "directed": None,
                "multigraph": None,
                "node_count": None,
                "edge_count": None,
                "crs": None,
            },
            "integrity": {"status": "FAIL"},
            "spatial": {"status": "NOT_AVAILABLE"},
            "connectivity": {"status": "NOT_AVAILABLE"},
            "attributes": {"status": "NOT_AVAILABLE"},
            "access_policy": {"status": "NOT_AVAILABLE"},
            "warnings": [],
            "errors": [issue],
            "validation_status": "FAIL",
        }

    nodes = sorted(graph.nodes, key=_stable_value)
    edges = _edge_rows(graph)
    node_set = set(nodes)
    issues: list[dict[str, Any]] = []

    def add_issue(
        section: str,
        severity: str,
        code: str,
        message: str,
        feature_ids: Sequence[str] = (),
    ) -> None:
        identifiers = sorted(set(feature_ids))
        issues.append(
            {
                "section": section,
                "severity": severity,
                "code": code,
                "message": message,
                "feature_ids": identifiers[:_FEATURE_ID_LIMIT],
                "affected_count": len(identifiers),
                "feature_ids_truncated": len(identifiers) > _FEATURE_ID_LIMIT,
            }
        )

    if not nodes or not edges:
        add_issue(
            "integrity",
            "ERROR",
            "empty_graph",
            "Road graph must contain at least one node and one edge.",
        )
    if not isinstance(truncate_by_edge, bool):
        add_issue(
            "spatial",
            "ERROR",
            "invalid_truncate_by_edge",
            "truncate_by_edge must be a boolean setting.",
        )

    invalid_node_ids = [
        _stable_value(node)
        for node in nodes
        if isinstance(node, bool)
        or not isinstance(node, (int, str))
        or (isinstance(node, str) and not node.strip())
    ]
    if invalid_node_ids:
        add_issue(
            "integrity",
            "ERROR",
            "invalid_node_identifiers",
            "OSM road graph node identifiers must be non-empty strings or integers.",
            invalid_node_ids,
        )

    missing_endpoint_ids = [
        _edge_id(u, v, key)
        for u, v, key, _ in edges
        if u not in node_set or v not in node_set
    ]
    if missing_endpoint_ids:
        add_issue(
            "integrity",
            "ERROR",
            "missing_edge_endpoints",
            "One or more edges reference nodes absent from the graph.",
            missing_endpoint_ids,
        )

    self_loop_ids = [
        _edge_id(u, v, key) for u, v, key, _ in edges if u == v
    ]
    if self_loop_ids:
        add_issue(
            "integrity",
            "WARNING",
            "self_loops",
            "Self-loop edges are reported for review; they are not removed.",
            self_loop_ids,
        )

    endpoint_pair_counts: Counter[Any] = Counter()
    for u, v, _, _ in edges:
        pair = (u, v) if graph.is_directed() else frozenset((u, v))
        endpoint_pair_counts[pair] += 1
    parallel_pairs = sum(count > 1 for count in endpoint_pair_counts.values())
    parallel_excess = sum(
        count - 1 for count in endpoint_pair_counts.values() if count > 1
    )

    graph_crs_value = graph.graph.get("crs")
    graph_crs: CRS | None = None
    expected_crs_object: CRS | None = None
    try:
        expected_crs_object = CRS.from_user_input(expected_crs)
    except (CRSError, TypeError, ValueError) as exc:
        add_issue(
            "integrity",
            "ERROR",
            "invalid_expected_crs",
            f"Expected CRS is invalid: {exc}",
        )
    if graph_crs_value is None:
        add_issue(
            "integrity",
            "ERROR",
            "missing_graph_crs",
            "Graph CRS is missing.",
        )
    else:
        try:
            graph_crs = CRS.from_user_input(graph_crs_value)
        except (CRSError, TypeError, ValueError) as exc:
            add_issue(
                "integrity",
                "ERROR",
                "invalid_graph_crs",
                f"Graph CRS is invalid: {exc}",
            )
        else:
            if expected_crs_object and not graph_crs.equals(
                expected_crs_object,
                ignore_axis_order=True,
            ):
                add_issue(
                    "integrity",
                    "ERROR",
                    "graph_crs_mismatch",
                    "Graph CRS differs from the configured expected CRS.",
                )

    node_coordinates: dict[Any, tuple[float, float]] = {}
    missing_coordinate_node_ids: list[str] = []
    invalid_coordinate_node_ids: list[str] = []
    for node in nodes:
        data = graph.nodes[node]
        if any(data.get(axis) is None for axis in ("x", "y")):
            missing_coordinate_node_ids.append(_stable_value(node))
            continue
        x = _finite_number(data.get("x"))
        y = _finite_number(data.get("y"))
        if x is None or y is None or not _coordinate_is_valid(x, y, graph_crs):
            invalid_coordinate_node_ids.append(_stable_value(node))
            continue
        node_coordinates[node] = (x, y)
    if missing_coordinate_node_ids:
        add_issue(
            "integrity",
            "ERROR",
            "missing_node_coordinates",
            "Nodes must declare x and y coordinates.",
            missing_coordinate_node_ids,
        )
    if invalid_coordinate_node_ids:
        add_issue(
            "integrity",
            "ERROR",
            "invalid_node_coordinates",
            "Nodes must have finite coordinates valid for the graph CRS.",
            invalid_coordinate_node_ids,
        )

    if node_coordinates:
        x_values = [coordinate[0] for coordinate in node_coordinates.values()]
        y_values = [coordinate[1] for coordinate in node_coordinates.values()]
        graph_bounds = [
            min(x_values),
            min(y_values),
            max(x_values),
            max(y_values),
        ]
    else:
        graph_bounds = None

    missing_geometry_ids: list[str] = []
    empty_geometry_ids: list[str] = []
    invalid_geometry_ids: list[str] = []
    invalid_geometry_coordinate_ids: list[str] = []
    geometry_type_ids: list[str] = []
    endpoint_mismatch_ids: list[str] = []
    edge_geometries: dict[str, BaseGeometry] = {}
    missing_required: dict[str, list[str]] = {
        attribute: [] for attribute in _REQUIRED_EDGE_ATTRIBUTES
    }
    missing_optional: dict[str, list[str]] = {
        "oneway": [],
        **{tag: [] for tag in (*_ACCESS_TAGS, *_CONDITIONAL_TAGS)},
    }
    bad_lengths: dict[str, list[str]] = {
        "missing": [],
        "non_finite_or_invalid": [],
        "zero": [],
        "negative": [],
    }
    length_values: dict[str, float] = {}

    endpoint_tolerance = (
        1e-6 if graph_crs is not None and graph_crs.is_geographic else 1e-3
    )
    for u, v, key, data in edges:
        identity = _edge_id(u, v, key)
        for attribute in _REQUIRED_EDGE_ATTRIBUTES:
            if attribute not in data or data[attribute] is None:
                missing_required[attribute].append(identity)

        raw_length = data.get("length")
        if raw_length is None:
            bad_lengths["missing"].append(identity)
        else:
            length = _finite_number(raw_length)
            if length is None:
                bad_lengths["non_finite_or_invalid"].append(identity)
            elif length == 0:
                bad_lengths["zero"].append(identity)
            elif length < 0:
                bad_lengths["negative"].append(identity)
            else:
                length_values[identity] = length

        for attribute in missing_optional:
            if attribute not in data or data[attribute] is None:
                missing_optional[attribute].append(identity)

        geometry = data.get("geometry")
        if not isinstance(geometry, BaseGeometry):
            missing_geometry_ids.append(identity)
            if u in node_coordinates and v in node_coordinates:
                geometry = LineString(
                    [node_coordinates[u], node_coordinates[v]]
                )
            else:
                geometry = None
        if geometry is None:
            continue
        if geometry.is_empty:
            empty_geometry_ids.append(identity)
            continue
        if geometry.geom_type not in {"LineString", "MultiLineString"}:
            geometry_type_ids.append(identity)
            continue
        if not geometry.is_valid:
            invalid_geometry_ids.append(identity)
        coordinates = _geometry_coordinates(geometry)
        if any(
            not _coordinate_is_valid(x, y, graph_crs)
            for x, y in coordinates
        ):
            invalid_geometry_coordinate_ids.append(identity)
            continue
        edge_geometries[identity] = geometry

        endpoints = _geometry_endpoints(geometry)
        if endpoints is not None and u in node_coordinates and v in node_coordinates:
            start, end = endpoints
            node_u = node_coordinates[u]
            node_v = node_coordinates[v]
            direct_error = max(
                math.dist(start, node_u),
                math.dist(end, node_v),
            )
            reverse_error = max(
                math.dist(start, node_v),
                math.dist(end, node_u),
            )
            if min(direct_error, reverse_error) > endpoint_tolerance:
                endpoint_mismatch_ids.append(identity)

    for attribute, identifiers in missing_required.items():
        if identifiers:
            add_issue(
                "integrity",
                "ERROR",
                f"missing_required_{attribute}",
                f"Required edge attribute {attribute!r} is missing.",
                identifiers,
            )
            add_issue(
                "attributes",
                "ERROR",
                "incomplete_required_edge_attributes",
                "Required edge attributes are absent on one or more edges.",
                identifiers,
            )
    for category, identifiers in bad_lengths.items():
        if identifiers:
            add_issue(
                "integrity",
                "ERROR",
                f"edge_length_{category}",
                f"Edge lengths contain {category.replace('_', ' ')} values.",
                identifiers,
            )
            add_issue(
                "attributes",
                "ERROR",
                "invalid_edge_lengths",
                "Edge lengths must be finite, positive numeric values.",
                identifiers,
            )
    if empty_geometry_ids:
        add_issue(
            "integrity",
            "ERROR",
            "empty_edge_geometries",
            "Edge geometries must not be empty.",
            empty_geometry_ids,
        )
    if invalid_geometry_ids:
        add_issue(
            "integrity",
            "ERROR",
            "invalid_edge_geometries",
            "Edge geometries must be valid; no repair was attempted.",
            invalid_geometry_ids,
        )
    if geometry_type_ids:
        add_issue(
            "integrity",
            "ERROR",
            "unsupported_edge_geometry_types",
            "Road edge geometries must be LineString or MultiLineString.",
            geometry_type_ids,
        )
    if invalid_geometry_coordinate_ids:
        add_issue(
            "integrity",
            "ERROR",
            "non_finite_edge_coordinates",
            "Edge geometries contain non-finite or out-of-range coordinates.",
            invalid_geometry_coordinate_ids,
        )
    if missing_geometry_ids:
        add_issue(
            "integrity",
            "WARNING",
            "missing_edge_geometries",
            "Missing geometries are reported; endpoint chords are used only "
            "for spatial analysis and are not stored in the graph.",
            missing_geometry_ids,
        )
    if endpoint_mismatch_ids:
        add_issue(
            "integrity",
            "ERROR",
            "edge_endpoint_mismatch",
            "Edge geometry endpoints do not agree with their graph nodes.",
            endpoint_mismatch_ids,
        )
    if any(missing_optional.values()):
        add_issue(
            "attributes",
            "WARNING",
            "sparse_optional_attributes",
            "Optional one-way/access tags are missing on one or more edges; "
            "missing tags are not interpreted as permission.",
            [
                identifier
                for identifiers in missing_optional.values()
                for identifier in identifiers
            ],
        )

    spatial_result: dict[str, Any] = {
        "status": "NOT_AVAILABLE",
        "study_area_available": study_area is not None,
        "graph_bounds": graph_bounds,
        "graph_bounds_crs": graph_crs.to_string() if graph_crs else None,
        "outside_area_edge_count": None,
        "outside_area_edge_ids": [],
        "boundary_crossing_edge_count": None,
        "boundary_crossing_edge_ids": [],
        "outside_area_node_count": None,
        "expected_boundary_endpoint_node_count": None,
        "unexpected_outside_node_ids": [],
        "edge_endpoint_mismatch_ids": endpoint_mismatch_ids,
        "truncate_by_edge": truncate_by_edge,
    }
    if study_area is not None:
        if (
            not isinstance(study_area, BaseGeometry)
            or study_area.is_empty
            or not study_area.is_valid
        ):
            add_issue(
                "spatial",
                "ERROR",
                "invalid_study_area",
                "Study area must be a valid, non-empty Shapely geometry.",
            )
        elif graph_crs is None:
            add_issue(
                "spatial",
                "ERROR",
                "unavailable_graph_crs",
                "Spatial QA requires a valid graph CRS.",
            )
        else:
            try:
                area_crs = CRS.from_user_input(study_area_crs)
                transformer = (
                    None
                    if graph_crs.equals(area_crs, ignore_axis_order=True)
                    else Transformer.from_crs(
                        graph_crs,
                        area_crs,
                        always_xy=True,
                    )
                )
            except (CRSError, TypeError, ValueError) as exc:
                add_issue(
                    "spatial",
                    "ERROR",
                    "invalid_study_area_crs",
                    f"Study-area CRS is invalid: {exc}",
                )
            else:
                transform = (
                    (lambda geometry: geometry)
                    if transformer is None
                    else lambda geometry: transform_geometry(
                        geometry,
                        transformer.transform,
                        interleaved=False,
                    )
                )
                outside_edges: list[str] = []
                crossing_edges: list[str] = []
                any_intersection = False
                crossing_endpoint_nodes: set[Any] = set()
                for u, v, key, _ in edges:
                    identity = _edge_id(u, v, key)
                    geometry = edge_geometries.get(identity)
                    if geometry is None:
                        continue
                    try:
                        area_geometry = transform(geometry)
                        if any(
                            not _coordinate_is_valid(x, y, area_crs)
                            for x, y in _geometry_coordinates(area_geometry)
                        ):
                            raise ValueError(
                                "transformed edge coordinates are invalid"
                            )
                        intersects = area_geometry.intersects(study_area)
                        covered = study_area.covers(area_geometry)
                    except (
                        GEOSException,
                        ValueError,
                        TypeError,
                        OverflowError,
                    ):
                        add_issue(
                            "spatial",
                            "ERROR",
                            "edge_spatial_transform_failed",
                            "Edge could not be compared with the study area.",
                            [identity],
                        )
                        continue
                    if intersects:
                        any_intersection = True
                        if not covered:
                            crossing_edges.append(identity)
                            if truncate_by_edge is True:
                                crossing_endpoint_nodes.update((u, v))
                    else:
                        outside_edges.append(identity)

                outside_nodes: list[Any] = []
                unexpected_outside_nodes: list[str] = []
                for node, (x, y) in node_coordinates.items():
                    try:
                        point = Point(x, y)
                        if transformer is not None:
                            point = transform(point)
                        if not _coordinate_is_valid(
                            point.x,
                            point.y,
                            area_crs,
                        ):
                            raise ValueError(
                                "transformed node coordinates are invalid"
                            )
                    except (
                        GEOSException,
                        ValueError,
                        TypeError,
                        OverflowError,
                    ):
                        unexpected_outside_nodes.append(_stable_value(node))
                        continue
                    if not study_area.covers(point):
                        outside_nodes.append(node)
                        if node not in crossing_endpoint_nodes:
                            unexpected_outside_nodes.append(_stable_value(node))

                spatial_result.update(
                    {
                        "status": "PASS",
                        "study_area_crs": area_crs.to_string(),
                        "outside_area_edge_count": len(outside_edges),
                        "outside_area_edge_ids": outside_edges[
                            :_FEATURE_ID_LIMIT
                        ],
                        "outside_area_edge_ids_truncated": (
                            len(outside_edges) > _FEATURE_ID_LIMIT
                        ),
                        "boundary_crossing_edge_count": len(crossing_edges),
                        "boundary_crossing_edge_ids": crossing_edges[
                            :_FEATURE_ID_LIMIT
                        ],
                        "boundary_crossing_edge_ids_truncated": (
                            len(crossing_edges) > _FEATURE_ID_LIMIT
                        ),
                        "outside_area_node_count": len(outside_nodes),
                        "expected_boundary_endpoint_node_count": sum(
                            node in crossing_endpoint_nodes
                            for node in outside_nodes
                        ),
                        "unexpected_outside_node_ids": sorted(
                            unexpected_outside_nodes
                        )[:_FEATURE_ID_LIMIT],
                        "unexpected_outside_node_ids_truncated": (
                            len(unexpected_outside_nodes) > _FEATURE_ID_LIMIT
                        ),
                    }
                )
                if not any_intersection:
                    add_issue(
                        "spatial",
                        "ERROR",
                        "graph_outside_study_area",
                        "No valid graph edge intersects the study area.",
                    )
                if outside_edges:
                    add_issue(
                        "spatial",
                        "WARNING",
                        "edges_outside_study_area",
                        "Edges that do not intersect the study area are "
                        "reported; crossing edges are not treated as anomalies.",
                        outside_edges,
                    )
                if crossing_edges and truncate_by_edge is not True:
                    add_issue(
                        "spatial",
                        "WARNING",
                        "boundary_crossings_with_truncation_disabled",
                        "Boundary-crossing edges are reported for review because "
                        "truncate_by_edge is disabled.",
                        crossing_edges,
                    )
                if unexpected_outside_nodes:
                    add_issue(
                        "spatial",
                        "WARNING",
                        "nodes_outside_study_area",
                        "Outside nodes not incident to a boundary-crossing "
                        "edge are reported for review.",
                        unexpected_outside_nodes,
                    )
    else:
        add_issue(
            "spatial",
            "WARNING",
            "study_area_not_provided",
            "Spatial containment checks were not run because no study area "
            "was provided.",
        )

    neighbor_sets: dict[Any, set[Any]] = {node: set() for node in nodes}
    for u, v, _, _ in edges:
        if u in neighbor_sets and v in neighbor_sets:
            neighbor_sets[u].add(v)
            neighbor_sets[v].add(u)
    neighbor_degrees = [len(neighbor_sets[node]) for node in nodes]
    degree_histogram = dict(sorted(Counter(neighbor_degrees).items()))
    isolated_nodes = [
        _stable_value(node)
        for node in nodes
        if len(neighbor_sets[node]) == 0
    ]
    dead_end_nodes = [
        _stable_value(node)
        for node in nodes
        if len(neighbor_sets[node]) == 1
    ]
    junction_nodes = [
        _stable_value(node)
        for node in nodes
        if len(neighbor_sets[node]) >= 3
    ]

    if graph.is_directed():
        weak_sizes = sorted(
            (len(component) for component in nx.weakly_connected_components(graph)),
            reverse=True,
        )
        strong_sizes = sorted(
            (len(component) for component in nx.strongly_connected_components(graph)),
            reverse=True,
        )
        source_nodes = [
            _stable_value(node)
            for node in nodes
            if graph.in_degree(node) == 0 and graph.out_degree(node) > 0
        ]
        sink_nodes = [
            _stable_value(node)
            for node in nodes
            if graph.out_degree(node) == 0 and graph.in_degree(node) > 0
        ]
        directed_pair_counts = Counter((u, v) for u, v, _, _ in edges)
        reciprocal_edge_count = sum(
            count
            for (u, v), count in directed_pair_counts.items()
            if u != v and (v, u) in directed_pair_counts
        )
        reciprocal_fraction = (
            reciprocal_edge_count / len(edges) if edges else 0.0
        )
    else:
        weak_sizes = sorted(
            (len(component) for component in nx.connected_components(graph)),
            reverse=True,
        )
        strong_sizes = None
        source_nodes = []
        sink_nodes = []
        reciprocal_fraction = None
    if len(weak_sizes) > 1:
        add_issue(
            "connectivity",
            "WARNING",
            "multiple_weak_components",
            "Disconnected components are reported, not automatically treated "
            "as defects; islands, barriers, and mapping gaps may explain them.",
        )

    def component_summary(sizes: list[int] | None) -> dict[str, Any] | None:
        if sizes is None:
            return None
        largest = sizes[0] if sizes else 0
        return {
            "count": len(sizes),
            "sizes_descending": sizes,
            "largest_component_nodes": largest,
            "largest_component_fraction": (
                largest / len(nodes) if nodes else 0.0
            ),
        }

    connectivity = {
        "status": "PASS",
        "weak_components": component_summary(weak_sizes),
        "strong_components": component_summary(strong_sizes),
        "isolated_node_definition": (
            "A node with zero distinct neighbours, counting self-loops as one "
            "neighbour, in the undirected projection of the graph's edges."
        ),
        "isolated_node_count": len(isolated_nodes),
        "isolated_node_ids": isolated_nodes[:_FEATURE_ID_LIMIT],
        "dead_end_node_count": len(dead_end_nodes),
        "dead_end_node_ids": dead_end_nodes[:_FEATURE_ID_LIMIT],
        "junction_node_count": len(junction_nodes),
        "junction_node_ids": junction_nodes[:_FEATURE_ID_LIMIT],
        "undirected_neighbor_degree_distribution": degree_histogram,
        "undirected_neighbor_degree_summary": {
            "minimum": min(neighbor_degrees, default=0),
            "median": median(neighbor_degrees) if neighbor_degrees else 0,
            "mean": mean(neighbor_degrees) if neighbor_degrees else 0,
            "maximum": max(neighbor_degrees, default=0),
        },
        "directed_source_node_count": len(source_nodes),
        "directed_source_node_ids": source_nodes[:_FEATURE_ID_LIMIT],
        "directed_sink_node_count": len(sink_nodes),
        "directed_sink_node_ids": sink_nodes[:_FEATURE_ID_LIMIT],
        "reciprocal_directed_edge_fraction": reciprocal_fraction,
        "interpretation": (
            "Connectivity describes the supplied graph topology. It does not "
            "establish travel accessibility, traffic performance, or demand."
        ),
    }

    highway_counts: Counter[str] = Counter()
    length_by_highway: Counter[str] = Counter()
    oneway_counts: Counter[str] = Counter()
    access_presence: dict[str, int] = {}
    for tag in (*_ACCESS_TAGS, *_CONDITIONAL_TAGS):
        access_presence[tag] = sum(tag in data for _, _, _, data in edges)
    missing_rates = {
        attribute: {
            "missing_count": len(identifiers),
            "edge_count": len(edges),
            "missing_fraction": (
                len(identifiers) / len(edges) if edges else 0.0
            ),
        }
        for attribute, identifiers in {
            **missing_required,
            **missing_optional,
            "geometry": missing_geometry_ids,
        }.items()
    }
    for identity, (_, _, _, data) in zip(
        [_edge_id(u, v, key) for u, v, key, _ in edges],
        edges,
    ):
        classes = _line_parts(data.get("highway"))
        for highway_class in classes:
            highway_counts[highway_class] += 1
            if identity in length_values:
                length_by_highway[highway_class] += length_values[identity]
        oneway_counts[
            "missing" if data.get("oneway") is None else str(data["oneway"])
        ] += 1

    attribute_result = {
        "status": "PASS",
        "required_edge_attributes": list(_REQUIRED_EDGE_ATTRIBUTES),
        "missing_attribute_rates": missing_rates,
        "highway_class_edge_assignments": dict(sorted(highway_counts.items())),
        "length_by_highway_class_meters": {
            key: value for key, value in sorted(length_by_highway.items())
        },
        "oneway_value_counts": dict(sorted(oneway_counts.items())),
        "access_tag_presence_counts": dict(sorted(access_presence.items())),
        "edge_count_with_geometry": len(edges) - len(missing_geometry_ids),
        "missing_geometry_count": len(missing_geometry_ids),
    }

    effective_access_counts: Counter[str] = Counter()
    routing_access_counts: Counter[str] = Counter()
    routing_scope_counts: Counter[str] = Counter()
    policy_membership_counts: Counter[str] = Counter()
    routing_triage_counts: Counter[str] = Counter()
    stored_policy_count = 0
    policy_mismatch_ids: list[str] = []
    annotation_mismatch_ids: list[str] = []
    conditional_edge_count = 0
    for u, v, key, data in edges:
        identity = _edge_id(u, v, key)
        tags = {
            str(tag): value
            for tag, value in data.items()
            if not str(tag).startswith("traffic_twin_")
            and isinstance(value, (str, int, float, bool))
        }
        decision = evaluate_road_tags(tags)
        membership = bool(decision["included_in_general_road_graph"])
        policy_membership_counts[
            "included" if membership else "excluded"
        ] += 1
        access_status = str(decision["effective_access_status"])
        routing_status = str(decision["routing_access_status"])
        effective_access_counts[access_status] += 1
        routing_access_counts[routing_status] += 1
        routing_scope_counts[str(decision["routing_scope"])] += 1
        if decision["conditional_access"]:
            conditional_edge_count += 1
        if routing_status == "explicitly_allowed":
            routing_triage_counts["explicitly_allowed_by_tags"] += 1
        elif routing_status == "restricted_access":
            routing_triage_counts["explicitly_restricted_by_tags"] += 1
        else:
            routing_triage_counts["unknown_or_review_required"] += 1

        if "traffic_twin_policy_id" in data:
            stored_policy_count += 1
            if data["traffic_twin_policy_id"] != POLICY_ID:
                policy_mismatch_ids.append(identity)
            expected_annotations = {
                "traffic_twin_policy_id": decision["policy_id"],
                "traffic_twin_included_in_general_road_graph": str(
                    membership
                ).lower(),
                "traffic_twin_is_area_feature": str(
                    bool(decision["is_area_feature"])
                ).lower(),
                "traffic_twin_effective_access_key": (
                    decision["effective_access_key"] or ""
                ),
                "traffic_twin_effective_access_value": (
                    decision["effective_access_value"] or ""
                ),
                "traffic_twin_effective_access_status": (
                    decision["effective_access_status"]
                ),
                "traffic_twin_routing_access_status": (
                    decision["routing_access_status"]
                ),
                "traffic_twin_routing_scope": decision["routing_scope"],
                "traffic_twin_vehicle_specific_access_json": json.dumps(
                    decision["vehicle_specific_access"],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                "traffic_twin_conditional_access_json": json.dumps(
                    decision["conditional_access"],
                    sort_keys=True,
                    separators=(",", ":"),
                ),
            }
            for attribute, expected in expected_annotations.items():
                if attribute not in data:
                    annotation_mismatch_ids.append(identity)
                    break
                actual = _decode_mapping(data[attribute])
                expected_value = _decode_mapping(expected)
                if actual != expected_value:
                    annotation_mismatch_ids.append(identity)
                    break

    if stored_policy_count < len(edges):
        add_issue(
            "access_policy",
            "WARNING",
            "policy_annotations_missing",
            "Some edges have no stored road-policy annotation; access was "
            "evaluated from available OSM tags without inferring permission.",
            [
                _edge_id(u, v, key)
                for u, v, key, data in edges
                if "traffic_twin_policy_id" not in data
            ],
        )
    if policy_mismatch_ids:
        add_issue(
            "access_policy",
            "ERROR",
            "policy_id_mismatch",
            "Stored policy identifiers differ from the configured policy.",
            policy_mismatch_ids,
        )
    if annotation_mismatch_ids:
        add_issue(
            "access_policy",
            "ERROR",
            "policy_annotation_mismatch",
            "Stored access-policy annotations differ from recomputed OSM tags.",
            annotation_mismatch_ids,
        )
    if any(
        effective_access_counts[key]
        for key in ("unspecified", "review", "conditional")
    ):
        add_issue(
            "access_policy",
            "WARNING",
            "unknown_or_ambiguous_access",
            "Unspecified, conditional, and review access states remain "
            "unknown or require review; they are not treated as permission.",
        )

    access_result = {
        "status": "PASS",
        "policy_id": POLICY_ID,
        "physical_graph_inclusion": {
            "input_edge_count": len(edges),
            "meaning": "Edges present in the supplied graph, independent of "
            "the separate tag-policy evaluation below.",
        },
        "derived_policy_membership_counts": dict(
            sorted(policy_membership_counts.items())
        ),
        "effective_access_status_counts": dict(
            sorted(effective_access_counts.items())
        ),
        "routing_access_status_counts": dict(
            sorted(routing_access_counts.items())
        ),
        "routing_scope_counts": dict(sorted(routing_scope_counts.items())),
        "routing_eligibility_triage_counts": dict(
            sorted(routing_triage_counts.items())
        ),
        "conditional_access_edge_count": conditional_edge_count,
        "stored_policy_annotation_edge_count": stored_policy_count,
        "stored_policy_annotation_mismatch_edge_count": len(
            annotation_mismatch_ids
        ),
        "access_is_final_routing_authorization": False,
    }

    if missing_geometry_ids:
        attribute_result["edge_count_with_geometry"] = (
            len(edges) - len(missing_geometry_ids)
        )
        attribute_result["geometry_used_for_spatial_analysis"] = (
            "Stored geometry, or an endpoint chord for missing geometry; "
            "the graph is not mutated."
        )

    section_statuses = {
        section: _status_for_issues(issues, section)
        for section in (
            "integrity",
            "spatial",
            "connectivity",
            "attributes",
            "access_policy",
        )
    }
    if study_area is None:
        section_statuses["spatial"] = "NOT_AVAILABLE"
    spatial_result["status"] = section_statuses["spatial"]
    connectivity["status"] = section_statuses["connectivity"]
    attribute_result["status"] = section_statuses["attributes"]
    access_result["status"] = section_statuses["access_policy"]

    errors = [item for item in issues if item["severity"] == "ERROR"]
    warnings = [item for item in issues if item["severity"] == "WARNING"]
    validation_status = (
        "FAIL" if errors else "WARNING" if warnings else "PASS"
    )
    return {
        "schema_version": 1,
        "graph": {
            "type": graph_type,
            "directed": graph.is_directed(),
            "multigraph": graph.is_multigraph(),
            "node_count": len(nodes),
            "edge_count": len(edges),
            "crs": graph_crs.to_string() if graph_crs else None,
        },
        "integrity": {
            "status": section_statuses["integrity"],
            "missing_edge_endpoint_count": len(missing_endpoint_ids),
            "self_loop_count": len(self_loop_ids),
            "parallel_endpoint_pair_count": parallel_pairs,
            "parallel_edge_excess_count": parallel_excess,
            "parallel_edges_are_errors": False,
            "invalid_node_identifier_count": len(invalid_node_ids),
            "missing_node_coordinate_count": len(
                missing_coordinate_node_ids
            ),
            "invalid_node_coordinate_count": len(
                invalid_coordinate_node_ids
            ),
            "missing_geometry_count": len(missing_geometry_ids),
            "empty_geometry_count": len(empty_geometry_ids),
            "invalid_geometry_count": len(invalid_geometry_ids),
            "unsupported_geometry_type_count": len(geometry_type_ids),
            "invalid_edge_coordinate_count": len(
                invalid_geometry_coordinate_ids
            ),
            "edge_endpoint_mismatch_count": len(endpoint_mismatch_ids),
            "missing_required_attribute_counts": {
                key: len(value)
                for key, value in sorted(missing_required.items())
            },
            "edge_length_issue_counts": {
                key: len(value) for key, value in sorted(bad_lengths.items())
            },
            "crs_status": (
                "NOT_AVAILABLE"
                if graph_crs is None
                else (
                    "FAIL"
                    if expected_crs_object is None
                    or not graph_crs.equals(
                        expected_crs_object,
                        ignore_axis_order=True,
                    )
                    else "PASS"
                )
            ),
        },
        "spatial": spatial_result,
        "connectivity": connectivity,
        "attributes": attribute_result,
        "access_policy": access_result,
        "warnings": warnings,
        "errors": errors,
        "validation_status": validation_status,
    }
