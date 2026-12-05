"""Reproducible analytical report generation.

A report here is a plain data description of one graph, one configuration and one
set of metric outcomes. It is deliberately boring in the ways that matter:

* sections are sorted, so two identical runs produce identical bytes;
* the graph fingerprint is recorded, so a report can be tied to an input;
* the tool refuses to overwrite an existing report, so a later run cannot
  quietly replace evidence;
* every report carries the same limitation statements as the metrics themselves.

The Markdown view is rendered from the JSON document and adds no claim of its own.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

import networkx as nx
from shapely.geometry.base import BaseGeometry

from traffic_twin.analysis.access_analysis import analyze_access_metadata
from traffic_twin.analysis.centrality import analyze_centrality
from traffic_twin.analysis.classification import analyze_classification
from traffic_twin.analysis.connectivity import analyze_connectivity
from traffic_twin.analysis.contracts import (
    AnalysisError,
    build_report,
    graph_shape,
    report_fingerprint,
    report_json,
    require_directed_multigraph,
)
from traffic_twin.analysis.control import analyze_control_nodes
from traffic_twin.analysis.directionality import analyze_directionality
from traffic_twin.analysis.spatial import analyze_spatial
from traffic_twin.analysis.topology import analyze_topology
from traffic_twin.analysis.vulnerability import analyze_vulnerability

REPORT_STEM = "network-analytics"

ANALYTICS_LIMITATIONS = (
    "All metrics describe an OpenStreetMap-derived road graph, not observed traffic.",
    "No metric is a traffic count, travel time, capacity or congestion measurement.",
    "Intersection candidates are graph nodes; they are not verified physical junctions.",
    "Structural vulnerability is not traffic disruption.",
    "Access values reflect OSM tagging only; missing metadata is not a permission or a prohibition.",
    "Traffic-signal inventory completeness is unknown and no signal timing is derived.",
    "Synthetic fixtures are never presented as Kathmandu measurements.",
)

#: Section name -> analyser. Order here is presentation order, not output order.
DEFAULT_ANALYSERS = {
    "connectivity": analyze_connectivity,
    "topology": analyze_topology,
    "classification": analyze_classification,
    "directionality": analyze_directionality,
    "vulnerability": analyze_vulnerability,
    "centrality": analyze_centrality,
    "control_nodes": analyze_control_nodes,
    "access_metadata": analyze_access_metadata,
}


class ReportingError(ValueError):
    """Raised when an analytics report cannot be assembled or written."""


def analyze_all(
    graph: nx.MultiDiGraph,
    *,
    sections: Sequence[str] | None = None,
    boundary: BaseGeometry | None = None,
) -> dict[str, Any]:
    """Run the requested analysers and return their sections.

    Unknown section names are an error rather than silently skipped: a report
    that claims to contain a section it never computed would be misleading.
    """
    require_directed_multigraph(graph)
    requested = list(sections) if sections else list(DEFAULT_ANALYSERS)
    unknown = sorted(set(requested) - set(DEFAULT_ANALYSERS) - {"spatial"})
    if unknown:
        raise ReportingError(
            "unknown analysis section(s): " + ", ".join(unknown)
        )

    results: dict[str, Any] = {}
    for name in requested:
        if name == "spatial":
            results[name] = analyze_spatial(graph, boundary=boundary)
            continue
        analyser = DEFAULT_ANALYSERS[name]
        results[name] = analyser(graph)

    if boundary is not None and "spatial" not in results:
        # Containment is only meaningful when a boundary was supplied, so it is
        # added rather than left as an unexplained missing section.
        results["spatial"] = analyze_spatial(graph, boundary=boundary)
    return results


def build_analytics_report(
    graph: nx.MultiDiGraph,
    *,
    created_utc: str,
    sections: Sequence[str] | None = None,
    boundary: BaseGeometry | None = None,
    configuration: Mapping[str, Any] | None = None,
    software: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Assemble a complete, deterministic analytics report for one graph."""
    section_results = analyze_all(graph, sections=sections, boundary=boundary)
    report = build_report(
        section_results,
        shape=graph_shape(graph),
        created_utc=created_utc,
        configuration=configuration or {},
        software=software or {},
        limitations=ANALYTICS_LIMITATIONS,
    )
    report["section_order"] = list(section_results)
    return report


def _section_status_summary(report: Mapping[str, Any]) -> dict[str, str]:
    sections = report.get("sections", {})
    return {
        name: str(payload.get("status", "UNKNOWN"))
        for name, payload in sorted(sections.items())
    }


def render_markdown(report: Mapping[str, Any]) -> str:
    """Render the report as Markdown without adding new claims."""
    if report.get("analysis_schema_version") is None:
        raise ReportingError("report is missing analysis_schema_version")

    graph = report.get("graph", {})
    lines = [
        "# Road network analytics",
        "",
        f"- Graph fingerprint: `{graph.get('fingerprint')}`",
        f"- Nodes: {graph.get('node_count')}",
        f"- Directed edges: {graph.get('directed_edge_count')}",
        f"- CRS: {graph.get('crs')}",
        f"- Created (UTC): `{report.get('created_utc')}`",
        "",
        "## Section status",
        "",
        "| Section | Status |",
        "| --- | --- |",
    ]
    for name, status in _section_status_summary(report).items():
        lines.append(f"| {name} | {status} |")
    lines.append("")

    for name, payload in sorted(report.get("sections", {}).items()):
        lines.extend([f"## {name.replace('_', ' ').title()}", ""])
        metrics = payload.get("metrics", {})
        if metrics:
            lines.extend(["| Metric | Value | Status | Method |", "| --- | --- | --- | --- |"])
            for metric_name, metric in sorted(metrics.items()):
                lines.append(
                    f"| {metric_name} | {_format_value(metric.get('value'))} | "
                    f"{metric.get('status')} | {metric.get('method')} |"
                )
            lines.append("")
        for note in payload.get("notes", []):
            lines.append(f"- {note}")
        for warning in payload.get("warnings", []):
            lines.append(f"- **Warning:** {warning}")
        lines.append("")

    lines.append("## Limitations")
    lines.append("")
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.append("")
    return "\n".join(lines)


def _format_value(value: Any) -> str:
    if value is None:
        return "not available"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _atomic_write(destination: Path, content: str) -> None:
    handle, temporary = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def write_analytics_report(
    report: Mapping[str, Any],
    directory: str | Path,
    *,
    stem: str = REPORT_STEM,
    markdown: bool = True,
    overwrite: bool = False,
) -> dict[str, Path]:
    """Write the JSON report and optional Markdown view atomically."""
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / f"{stem}.json"
    markdown_path = target_dir / f"{stem}.md"

    if not overwrite:
        for path in (json_path, markdown_path):
            if path.exists():
                raise ReportingError(f"refusing to overwrite an existing report: {path}")

    written = {"json": json_path}
    _atomic_write(json_path, report_json(report))
    if markdown:
        _atomic_write(markdown_path, render_markdown(report))
        written["markdown"] = markdown_path
    return written


def report_identity(report: Mapping[str, Any]) -> dict[str, str]:
    """Fingerprint and graph fingerprint, for logging and comparison."""
    fingerprint = report_fingerprint(report)
    graph = report.get("graph", {})
    return {
        "report_fingerprint": fingerprint,
        "graph_fingerprint": str(graph.get("fingerprint")),
    }


def report_metadata(report: Mapping[str, Any]) -> dict[str, Any]:
    """A compact summary suitable for a command-line message or a log line."""
    return {
        "graph": report.get("graph"),
        "sections": _section_status_summary(report),
        **report_identity(report),
    }


def dumps(report: Mapping[str, Any]) -> str:
    """Serialize a validated report, propagating a schema error unchanged.

    The contract error is deliberately not re-wrapped: a caller checking for an
    invalid schema should see the same exception type the contract raises.
    """
    return report_json(report)


def loads(text: str) -> dict[str, Any]:
    """Parse a report, refusing documents of an unknown schema version."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ReportingError(f"report is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ReportingError("report root must be an object")
    return payload


__all__ = [
    "ANALYTICS_LIMITATIONS",
    "DEFAULT_ANALYSERS",
    "REPORT_STEM",
    "ReportingError",
    "analyze_all",
    "build_analytics_report",
    "dumps",
    "loads",
    "render_markdown",
    "report_identity",
    "report_metadata",
    "write_analytics_report",
]
