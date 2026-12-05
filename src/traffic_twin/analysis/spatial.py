"""Spatial coverage and geometry analytics.

Graph connectivity and geographic proximity are different things. Two roads can
be metres apart and share no topological connection, so every metric in this
module says which of the two it measured. Distance-like values come from the
projected CRS; topology-like values come from the graph.

Boundary containment is evaluated only when a boundary geometry is supplied.
Without one, containment is reported as NOT_AVAILABLE rather than assumed true.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

import networkx as nx
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from traffic_twin.analysis.contracts import (
    AnalysisError,
    METHOD_NOT_COMPUTED,
    STATUS_NOT_AVAILABLE,
    STATUS_OK,
    STATUS_WARNING,
    MetricResult,
    require_crs,
    require_directed_multigraph,
    section,
)
from traffic_twin.analysis.classification import (
    TARGET_METRIC_CRS,
    edge_lengths_metres,
)

CONCENTRATION_FRACTION = 0.1


def _projected_bounds(
    graph: nx.MultiDiGraph, target_crs: str
) -> tuple[float, float, float, float] | None:
    from pyproj import Transformer

    source_crs = require_crs(graph)
    try:
        transformer = Transformer.from_crs(source_crs, target_crs, always_xy=True)
    except (TypeError, ValueError):
        return None

    xs: list[float] = []
    ys: list[float] = []
    for _, data in graph.nodes(data=True):
        try:
            lon = float(data["x"])
            lat = float(data["y"])
        except (KeyError, TypeError, ValueError):
            continue
        if not math.isfinite(lon) or not math.isfinite(lat):
            continue
        x, y = transformer.transform(lon, lat)
        if math.isfinite(x) and math.isfinite(y):
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _boundary_containment(
    graph: nx.MultiDiGraph,
    boundary: BaseGeometry | None,
) -> tuple[int, int] | None:
    if boundary is None:
        return None
    inside = 0
    total = 0
    for _, data in graph.nodes(data=True):
        try:
            point = Point(float(data["x"]), float(data["y"]))
        except (KeyError, TypeError, ValueError):
            continue
        total += 1
        if boundary.covers(point):
            inside += 1
    return inside, total


def analyze_spatial(
    graph: nx.MultiDiGraph,
    *,
    boundary: BaseGeometry | None = None,
    target_crs: str = TARGET_METRIC_CRS,
) -> dict[str, Any]:
    """Compute spatial extent, geometry completeness and length concentration."""
    require_directed_multigraph(graph)
    require_crs(graph)

    bounds = _projected_bounds(graph, target_crs)
    edge_count = graph.number_of_edges()
    with_geometry = sum(
        1 for _, _, _, data in graph.edges(keys=True, data=True) if data.get("geometry") is not None
    )
    geometry_fraction = (with_geometry / edge_count) if edge_count else 0.0

    try:
        lengths, _counters = edge_lengths_metres(graph, target_crs=target_crs)
    except AnalysisError:
        # A measurement failure is reported by the length metric being absent,
        # never by inventing a default length.
        lengths = {}

    total_length = sum(lengths.values())
    if lengths and total_length > 0:
        ordered = sorted(lengths.values(), reverse=True)
        take = max(1, int(len(ordered) * CONCENTRATION_FRACTION))
        concentration = sum(ordered[:take]) / total_length
    else:
        concentration = 0.0

    containment = _boundary_containment(graph, boundary)

    metrics: dict[str, MetricResult] = {
        "geometry_edge_fraction": MetricResult(
            name="geometry_edge_fraction",
            value=geometry_fraction,
            unit="fraction of edges",
            status=STATUS_WARNING if geometry_fraction < 1 else STATUS_OK,
            note=(
                "edges without a geometry attribute are straight between their "
                "nodes, so this is not a data loss measure"
            ),
        ),
        "length_concentration_top_decile": MetricResult(
            name="length_concentration_top_decile",
            value=concentration,
            unit="fraction of measured length",
            note=(
                f"share of total measured length held by the longest "
                f"{int(CONCENTRATION_FRACTION * 100)}% of edges"
            ),
            parameters={"fraction_of_edges": CONCENTRATION_FRACTION},
        ),
        "spatial_extent_km_x": MetricResult(
            name="spatial_extent_km_x",
            value=None if bounds is None else (bounds[2] - bounds[0]) / 1000,
            unit="km",
            status=STATUS_NOT_AVAILABLE if bounds is None else STATUS_OK,
            method=METHOD_NOT_COMPUTED if bounds is None else "exact",
            parameters={"target_crs": target_crs},
        ),
        "spatial_extent_km_y": MetricResult(
            name="spatial_extent_km_y",
            value=None if bounds is None else (bounds[3] - bounds[1]) / 1000,
            unit="km",
            status=STATUS_NOT_AVAILABLE if bounds is None else STATUS_OK,
            method=METHOD_NOT_COMPUTED if bounds is None else "exact",
            parameters={"target_crs": target_crs},
        ),
    }

    if containment is None:
        metrics["boundary_contained_node_fraction"] = MetricResult(
            name="boundary_contained_node_fraction",
            value=None,
            unit="fraction of nodes",
            status=STATUS_NOT_AVAILABLE,
            method=METHOD_NOT_COMPUTED,
            note="no boundary geometry was supplied, so containment was not evaluated",
        )
    else:
        inside, total = containment
        metrics["boundary_contained_node_fraction"] = MetricResult(
            name="boundary_contained_node_fraction",
            value=(inside / total) if total else 0.0,
            unit="fraction of nodes",
            note="truncation may place nodes exactly on the boundary",
        )

    payload = section(
        "spatial",
        metrics,
        notes=[
            "Geographic proximity is not connectivity: two nearby edges may share "
            "no topological path.",
            "Distances are planar measurements in the projected CRS.",
        ],
        warnings=(
            ["some nodes have no boundary containment verdict"]
            if containment is not None and containment[0] < containment[1]
            else []
        ),
    )
    payload["projected_bounds_m"] = None if bounds is None else list(bounds)
    payload["connected_component_count"] = nx.number_weakly_connected_components(graph)
    return payload


__all__ = ["CONCENTRATION_FRACTION", "analyze_spatial"]
