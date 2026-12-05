"""Road classification summaries with metric lengths.

Lengths are computed from **projected geometry**, never by summing degree-based
or degree-valued quantities. For each edge the module:

1. transforms the edge geometry (or the straight segment between its endpoint
   nodes) into the target projected CRS,
2. measures its planar length in metres.

If the source graph is already projected, no transform is applied. If the graph
has no CRS, the length analysis is reported as NOT_AVAILABLE rather than guessed.

Where an edge has no geometry, the straight line between its nodes is used and
that substitution is counted, because a curved road's chord is shorter than the
road.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any

import networkx as nx
from shapely.errors import GEOSException
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry
from shapely.wkt import loads as load_wkt

from traffic_twin.analysis.contracts import (
    METHOD_EXACT,
    METHOD_NOT_COMPUTED,
    STATUS_NOT_AVAILABLE,
    STATUS_OK,
    STATUS_WARNING,
    AnalysisError,
    MetricResult,
    require_crs,
    require_directed_multigraph,
    section,
)

TARGET_METRIC_CRS = "EPSG:32645"

MISSING_CLASS_LABEL = "missing_highway_tag"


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


def _straight_segment(graph: nx.MultiDiGraph, u: Any, v: Any) -> LineString | None:
    try:
        start = (float(graph.nodes[u]["x"]), float(graph.nodes[u]["y"]))
        end = (float(graph.nodes[v]["x"]), float(graph.nodes[v]["y"]))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(value) for value in (*start, *end)):
        return None
    return LineString([start, end])


def _transformer(source_crs: str, target_crs: str):
    try:
        from pyproj import CRS, Transformer
        from pyproj.exceptions import CRSError
    except ImportError as exc:  # pragma: no cover - pyproj is a hard dependency
        raise AnalysisError(f"pyproj is required for metric lengths: {exc}") from exc

    try:
        source = CRS.from_user_input(source_crs)
        target = CRS.from_user_input(target_crs)
    except (CRSError, TypeError, ValueError) as exc:
        raise AnalysisError(f"could not parse CRS values: {exc}") from exc

    if source == target or not source.is_geographic:
        return None
    return Transformer.from_crs(source, target, always_xy=True)


def edge_lengths_metres(
    graph: nx.MultiDiGraph,
    *,
    target_crs: str = TARGET_METRIC_CRS,
) -> tuple[dict[tuple[Any, Any, Any], float], dict[str, int]]:
    """Measure every edge in the projected CRS.

    Returns the per-edge lengths and counters describing how each length was
    obtained. Edges that cannot be measured are omitted rather than assigned a
    default, so the totals cannot silently absorb them.
    """
    require_directed_multigraph(graph)
    source_crs = require_crs(graph)
    transformer = _transformer(source_crs, target_crs)

    lengths: dict[tuple[Any, Any, Any], float] = {}
    counters = {"from_geometry": 0, "from_straight_segment": 0, "unmeasurable": 0}

    from shapely import transform as shapely_transform

    for u, v, key, data in graph.edges(keys=True, data=True):
        geometry = _as_geometry(data.get("geometry"))
        source = "from_geometry"
        if geometry is None:
            geometry = _straight_segment(graph, u, v)
            source = "from_straight_segment"
        if geometry is None or geometry.is_empty:
            counters["unmeasurable"] += 1
            continue

        projected = geometry
        if transformer is not None:
            try:
                projected = shapely_transform(
                    geometry, transformer.transform, interleaved=False
                )
            except (GEOSException, ValueError):
                counters["unmeasurable"] += 1
                continue

        length = float(projected.length)
        if not math.isfinite(length) or length <= 0:
            counters["unmeasurable"] += 1
            continue
        lengths[(u, v, key)] = length
        counters[source] += 1

    return lengths, counters


def analyze_classification(
    graph: nx.MultiDiGraph,
    *,
    target_crs: str = TARGET_METRIC_CRS,
) -> dict[str, Any]:
    """Summarise road classes by edge count and measured length."""
    require_directed_multigraph(graph)
    require_crs(graph)

    try:
        lengths, counters = edge_lengths_metres(graph, target_crs=target_crs)
    except AnalysisError as exc:
        return section(
            "classification",
            {
                "edge_length_km_total": MetricResult(
                    name="edge_length_km_total",
                    value=None,
                    status=STATUS_NOT_AVAILABLE,
                    method=METHOD_NOT_COMPUTED,
                    note=str(exc),
                )
            },
        )

    edge_counts: Counter[str] = Counter()
    length_by_class: defaultdict[str, float] = defaultdict(float)
    class_values: dict[str, Counter[str]] = defaultdict(Counter)

    for u, v, key, data in graph.edges(keys=True, data=True):
        highway = data.get("highway")
        label = str(highway) if highway not in (None, "") else MISSING_CLASS_LABEL
        edge_counts[label] += 1
        if (u, v, key) in lengths:
            length_by_class[label] += lengths[(u, v, key)]
        oneway = data.get("oneway")
        if oneway is not None:
            class_values[label][str(oneway)] += 1

    total_length = sum(lengths.values())
    measured_edges = len(lengths)
    total_edges = graph.number_of_edges()
    coverage = (measured_edges / total_edges) if total_edges else 0.0

    metrics: dict[str, MetricResult] = {
        "road_class_count": MetricResult(
            name="road_class_count",
            value=len({label for label in edge_counts if label != MISSING_CLASS_LABEL}),
            unit="classes",
        ),
        "edge_length_km_total": MetricResult(
            name="edge_length_km_total",
            value=total_length / 1000,
            unit="km",
            status=(
                STATUS_WARNING if measured_edges < total_edges else STATUS_OK
            ),
            method=METHOD_EXACT,
            note=(
                "sum of projected edge geometry lengths; each directed edge is "
                "measured separately, so a two-way road contributes twice"
            ),
            parameters={"target_crs": target_crs},
        ),
        "edges_with_measured_length": MetricResult(
            name="edges_with_measured_length",
            value=measured_edges,
            unit="edges",
        ),
        "edge_length_coverage_fraction": MetricResult(
            name="edge_length_coverage_fraction",
            value=coverage,
            unit="fraction of edges",
        ),
        "edges_missing_highway_class": MetricResult(
            name="edges_missing_highway_class",
            value=edge_counts.get(MISSING_CLASS_LABEL, 0),
            unit="edges",
        ),
        "edges_without_geometry": MetricResult(
            name="edges_without_geometry",
            value=counters["from_straight_segment"],
            unit="edges",
            note=(
                "length taken from the straight line between the endpoint nodes, "
                "which is a chord and therefore shorter than a curved road"
            ),
        ),
        "unmeasurable_edge_count": MetricResult(
            name="unmeasurable_edge_count",
            value=counters["unmeasurable"],
            unit="edges",
            status=STATUS_WARNING if counters["unmeasurable"] else STATUS_OK,
        ),
        "one_way_edge_count": MetricResult(
            name="one_way_edge_count",
            value=sum(
                1
                for _, _, _, data in graph.edges(keys=True, data=True)
                if str(data.get("oneway", "")).strip().lower() in {"yes", "true", "1", "-1"}
            ),
            unit="edges",
            note="edges whose source tags declare one-way operation",
        ),
    }

    payload = section(
        "classification",
        metrics,
        notes=[
            "Lengths are planar measurements in the projected CRS, not travel distances.",
            "A conventionally two-way road appears as two directed edges, so the total "
            "length double-counts it.",
        ],
        warnings=(
            ["some edges could not be measured and are excluded from the total"]
            if counters["unmeasurable"]
            else []
        ),
    )
    payload["edge_counts_by_class"] = dict(sorted(edge_counts.items()))
    payload["length_km_by_class"] = {
        label: round(value / 1000, 9) for label, value in sorted(length_by_class.items())
    }
    payload["oneway_values_by_class"] = {
        label: dict(sorted(values.items()))
        for label, values in sorted(class_values.items())
    }
    return payload


__all__ = [
    "MISSING_CLASS_LABEL",
    "TARGET_METRIC_CRS",
    "analyze_classification",
    "edge_lengths_metres",
]
