"""Reusable road-network analytics.

Every module in this package is a pure function of the input graph: it returns
plain, JSON-serializable data and never mutates the graph. Metrics carry their
own status and method so an estimated or unavailable value cannot be mistaken for
an exact one.
"""

from traffic_twin.analysis.access_analysis import analyze_access_metadata
from traffic_twin.analysis.centrality import analyze_centrality, pagerank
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
from traffic_twin.analysis.control import analyze_control_nodes
from traffic_twin.analysis.directionality import analyze_directionality
from traffic_twin.analysis.reporting import (
    ANALYTICS_LIMITATIONS,
    ReportingError,
    analyze_all,
    build_analytics_report,
    render_markdown,
    write_analytics_report,
)
from traffic_twin.analysis.spatial import analyze_spatial
from traffic_twin.analysis.topology import analyze_topology
from traffic_twin.analysis.vulnerability import analyze_vulnerability

__all__ = [
    "ANALYSIS_SCHEMA_VERSION",
    "ANALYTICS_LIMITATIONS",
    "AnalysisError",
    "GraphShape",
    "MetricResult",
    "ReportingError",
    "analyze_access_metadata",
    "analyze_all",
    "analyze_centrality",
    "analyze_classification",
    "analyze_connectivity",
    "analyze_control_nodes",
    "analyze_directionality",
    "analyze_spatial",
    "analyze_topology",
    "analyze_vulnerability",
    "build_analytics_report",
    "build_report",
    "edge_lengths_metres",
    "graph_fingerprint",
    "graph_shape",
    "pagerank",
    "reachability_from",
    "render_markdown",
    "report_json",
    "require_crs",
    "require_directed_multigraph",
    "section",
    "simple_undirected",
    "write_analytics_report",
]
