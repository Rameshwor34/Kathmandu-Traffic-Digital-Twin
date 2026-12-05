"""Reusable road-network analytics.

Every module in this package is a pure function of the input graph: it returns
plain, JSON-serializable data and never mutates the graph. Metrics carry their
own status and method so an estimated or unavailable value cannot be mistaken for
an exact one.
"""

from traffic_twin.analysis.classification import (
    analyze_classification,
    edge_lengths_metres,
)
from traffic_twin.analysis.connectivity import analyze_connectivity, reachability_from
from traffic_twin.analysis.contracts import (
    ANALYSIS_SCHEMA_VERSION,
    AnalysisError,
    GraphShape,
    MetricResult,
    build_report,
    graph_fingerprint,
    graph_shape,
    report_json,
    require_crs,
    require_directed_multigraph,
    section,
    simple_undirected,
)
from traffic_twin.analysis.topology import analyze_topology

__all__ = [
    "ANALYSIS_SCHEMA_VERSION",
    "AnalysisError",
    "GraphShape",
    "MetricResult",
    "analyze_classification",
    "analyze_connectivity",
    "analyze_topology",
    "build_report",
    "edge_lengths_metres",
    "graph_fingerprint",
    "graph_shape",
    "reachability_from",
    "report_json",
    "require_crs",
    "require_directed_multigraph",
    "section",
    "simple_undirected",
]
