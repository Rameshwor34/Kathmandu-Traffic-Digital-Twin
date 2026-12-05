"""Typed contracts for road-network analytics.

Every analytical number in this package is a :class:`MetricResult` carrying its
own status, method and parameters. That exists so a reader can tell the
difference between:

* a value computed exactly,
* a value produced by a documented approximation,
* a value that could not be computed at all.

The package is read-only with respect to the graph: every function takes a graph
and returns plain data. Nothing mutates the input, and the projection used by
algorithms that require a simple undirected graph is constructed separately and
reported, never silently substituted for the original.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import networkx as nx

ANALYSIS_SCHEMA_VERSION = 1

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_NOT_AVAILABLE = "NOT_AVAILABLE"
STATUSES = (STATUS_OK, STATUS_WARNING, STATUS_NOT_AVAILABLE)

METHOD_EXACT = "exact"
METHOD_ESTIMATED = "estimated"
METHOD_NOT_COMPUTED = "not_computed"

#: Attributes used for the graph fingerprint. They are the attributes the
#: analyses actually depend on, so a fingerprint change means a result change.
FINGERPRINT_NODE_ATTRIBUTES = ("x", "y", "highway")
FINGERPRINT_EDGE_ATTRIBUTES = ("osmid", "highway", "length", "oneway")


class AnalysisError(ValueError):
    """Raised when an analysis cannot be performed on the supplied graph."""


@dataclass(frozen=True)
class MetricResult:
    """One analytical value together with how it was obtained."""

    name: str
    value: Any
    unit: str | None = None
    status: str = STATUS_OK
    method: str = METHOD_EXACT
    note: str | None = None
    parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise AnalysisError("metric name must be a non-empty string")
        if self.status not in STATUSES:
            raise AnalysisError(f"metric status must be one of {', '.join(STATUSES)}")
        if self.method not in (METHOD_EXACT, METHOD_ESTIMATED, METHOD_NOT_COMPUTED):
            raise AnalysisError("metric method must be exact, estimated or not_computed")
        if self.status == STATUS_NOT_AVAILABLE:
            if self.value is not None:
                raise AnalysisError(
                    f"metric {self.name!r} is NOT_AVAILABLE but carries a value; "
                    "an unavailable measurement must not be reported as a number"
                )
            if self.method != METHOD_NOT_COMPUTED:
                raise AnalysisError(
                    f"metric {self.name!r} is NOT_AVAILABLE but claims to be computed"
                )
        elif self.value is None:
            raise AnalysisError(f"metric {self.name!r} is available but has no value")
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise AnalysisError(f"metric {self.name!r} must not be NaN or infinite")
        if self.method == METHOD_ESTIMATED and "approximation" not in {
            str(key) for key in self.parameters
        }:
            raise AnalysisError(
                f"metric {self.name!r} is estimated but does not record its "
                "approximation in parameters"
            )

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "value": _stable(self.value),
            "status": self.status,
            "method": self.method,
        }
        if self.unit is not None:
            payload["unit"] = self.unit
        if self.note is not None:
            payload["note"] = self.note
        if self.parameters:
            payload["parameters"] = _stable(dict(self.parameters))
        return payload


@dataclass(frozen=True)
class GraphShape:
    """Measured shape of the analysed graph, reported with every run."""

    node_count: int
    edge_count: int
    directed: bool
    multigraph: bool
    crs: str | None
    fingerprint: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "directed_edge_count": self.edge_count,
            "directed": self.directed,
            "multigraph": self.multigraph,
            "crs": self.crs,
            "fingerprint": self.fingerprint,
        }


def _stable(value: Any) -> Any:
    """Convert values into JSON-ready, deterministically ordered structures."""
    if isinstance(value, Mapping):
        return {str(key): _stable(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_stable(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise AnalysisError("non-finite float in analysis output")
        return round(value, 9)
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    return str(value)


def require_directed_multigraph(graph: nx.Graph) -> nx.MultiDiGraph:
    """Reject graphs whose semantics the analyses cannot describe.

    One-way behaviour, parallel edges and directional reachability are all
    meaningless in an undirected or simple graph, so rather than silently
    degrading the answer the analysis refuses.
    """
    if not isinstance(graph, nx.MultiDiGraph):
        raise AnalysisError(
            f"analytics requires a directed multigraph, got {type(graph).__name__}"
        )
    if not graph.is_directed():
        raise AnalysisError("analytics requires a directed graph")
    if not graph.is_multigraph():
        raise AnalysisError("analytics requires parallel-edge support")
    if graph.number_of_nodes() == 0:
        raise AnalysisError("analytics requires a non-empty graph")
    return graph


def require_crs(graph: nx.Graph) -> str:
    """Return the graph CRS, refusing to guess coordinates without one."""
    crs = graph.graph.get("crs") if hasattr(graph, "graph") else None
    if crs is None or not str(crs).strip():
        raise AnalysisError(
            "graph metadata has no CRS; metric distances would be meaningless"
        )
    return str(crs)


def simple_undirected(graph: nx.MultiDiGraph) -> nx.Graph:
    """Build the simple undirected projection required by some algorithms.

    The projection is explicit and lossy: direction and parallel edges are
    collapsed. Callers must report which metrics used it. The original graph is
    never modified.
    """
    projection = nx.Graph()
    projection.add_nodes_from(graph.nodes(data=True))
    for u, v in graph.edges():
        projection.add_edge(u, v)
    return projection


def graph_fingerprint(graph: nx.Graph) -> str:
    """Stable SHA-256 over the attributes the analyses depend on."""
    nodes = []
    for node_id, data in sorted(graph.nodes(data=True), key=lambda item: str(item[0])):
        nodes.append(
            [
                str(node_id),
                *[
                    _stable(data.get(attribute))
                    for attribute in FINGERPRINT_NODE_ATTRIBUTES
                ],
            ]
        )
    edges = []
    for u, v, key, data in sorted(
        graph.edges(keys=True, data=True),
        key=lambda item: (str(item[0]), str(item[1]), str(item[2])),
    ):
        edges.append(
            [
                str(u),
                str(v),
                str(key),
                *[
                    _stable(data.get(attribute))
                    for attribute in FINGERPRINT_EDGE_ATTRIBUTES
                ],
            ]
        )
    payload = json.dumps(
        {"nodes": nodes, "edges": edges}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def graph_shape(graph: nx.MultiDiGraph) -> GraphShape:
    return GraphShape(
        node_count=graph.number_of_nodes(),
        edge_count=graph.number_of_edges(),
        directed=graph.is_directed(),
        multigraph=graph.is_multigraph(),
        crs=None if not hasattr(graph, "graph") else graph.graph.get("crs"),
        fingerprint=graph_fingerprint(graph),
    )


def section(
    name: str,
    metrics: Mapping[str, MetricResult],
    *,
    notes: Sequence[str] = (),
    warnings: Sequence[str] = (),
    status: str | None = None,
) -> dict[str, Any]:
    """Assemble one report section with a derived status."""
    if not isinstance(name, str) or not name.strip():
        raise AnalysisError("section name must be a non-empty string")
    for key, metric in metrics.items():
        if not isinstance(metric, MetricResult):
            raise AnalysisError(f"section {name!r} metric {key!r} must be a MetricResult")
    resolved = status or _section_status(metrics)
    return {
        "status": resolved,
        "metrics": {key: metric.as_dict() for key, metric in sorted(metrics.items())},
        "notes": list(notes),
        "warnings": list(warnings),
    }


def _section_status(metrics: Mapping[str, MetricResult]) -> str:
    if any(metric.status == STATUS_NOT_AVAILABLE for metric in metrics.values()):
        return STATUS_NOT_AVAILABLE
    if any(metric.status == STATUS_WARNING or metric.method == METHOD_ESTIMATED for metric in metrics.values()):
        return STATUS_WARNING
    return STATUS_OK


def build_report(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    shape: GraphShape,
    created_utc: str,
    configuration: Mapping[str, Any] | None = None,
    software: Mapping[str, str] | None = None,
    limitations: Iterable[str] = (),
) -> dict[str, Any]:
    """Assemble the deterministic top-level analytics document."""
    if not shape.fingerprint:
        raise AnalysisError("report requires a graph fingerprint")
    return {
        "analysis_schema_version": ANALYSIS_SCHEMA_VERSION,
        "created_utc": created_utc,
        "graph": shape.as_dict(),
        "configuration": _stable(dict(configuration or {})),
        "software": _stable(dict(software or {})),
        "sections": {
            key: _stable(sections[key]) for key in sorted(sections)
        },
        "limitations": list(limitations),
    }


def report_json(report: Mapping[str, Any]) -> str:
    """Stable JSON text for an analytics report."""
    if report.get("analysis_schema_version") != ANALYSIS_SCHEMA_VERSION:
        raise AnalysisError(
            "analysis_schema_version must be "
            f"{ANALYSIS_SCHEMA_VERSION}, got {report.get('analysis_schema_version')!r}"
        )
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def report_fingerprint(report: Mapping[str, Any]) -> str:
    """Fingerprint of a report's content, excluding its timestamp."""
    payload = {key: value for key, value in report.items() if key != "created_utc"}
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


__all__ = [
    "ANALYSIS_SCHEMA_VERSION",
    "AnalysisError",
    "FINGERPRINT_EDGE_ATTRIBUTES",
    "FINGERPRINT_NODE_ATTRIBUTES",
    "GraphShape",
    "METHOD_ESTIMATED",
    "METHOD_EXACT",
    "METHOD_NOT_COMPUTED",
    "MetricResult",
    "STATUSES",
    "STATUS_NOT_AVAILABLE",
    "STATUS_OK",
    "STATUS_WARNING",
    "build_report",
    "graph_fingerprint",
    "graph_shape",
    "report_fingerprint",
    "report_json",
    "require_crs",
    "require_directed_multigraph",
    "section",
    "simple_undirected",
]
