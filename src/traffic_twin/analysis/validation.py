"""M3 road-network validation report over an extracted L1 graph.

Composes the existing analyses (``network.qa.analyze_road_graph``,
``analysis.connectivity``, ``analysis.directionality``, the M2-U3 junction
inventory) and adds M3-specific consistency checks: length sanity,
self-loops, parallel edges, one-way-tag vs reverse-edge consistency, and
lanes/maxspeed coverage by highway class. Every check gets a verdict
(pass/warn/fail) against documented thresholds below; the overall verdict
is the worst check verdict. The report describes OSM mapping/graph
structure only - it is NOT a traffic measurement or a SUMO-readiness claim.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from typing import Any, Mapping, Sequence

import networkx as nx

from traffic_twin.analysis.connectivity import analyze_connectivity
from traffic_twin.analysis.directionality import analyze_directionality
from traffic_twin.analysis.junctions import inventory_junctions
from traffic_twin.extraction.graph import parallel_edge_pairs
from traffic_twin.network.qa import analyze_road_graph

# Documented verdict thresholds (fractions are dimensionless, in [0, 1]).
WARN_LARGEST_COMPONENT_FRACTION = 0.99
FAIL_LARGEST_COMPONENT_FRACTION = 0.90
WARN_DEAD_END_FRACTION = 0.40
WARN_LANES_COVERAGE = 0.10
WARN_MAXSPEED_COVERAGE = 0.05
WARN_ONEWAY_INCONSISTENT_FRACTION = 0.01
FAIL_ZERO_LENGTH_FRACTION = 0.001

_ONEWAY_YES = {"yes", "true", "1"}


def _verdict_rank(verdict: str) -> int:
    return {"pass": 0, "warn": 1, "fail": 2}[verdict]


def _worst(verdicts: Sequence[str]) -> str:
    return max(verdicts, key=_verdict_rank) if verdicts else "pass"


def _length_m(data: Mapping[str, Any]) -> float | None:
    try:
        value = float(data.get("length"))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _summarize_qa(qa_payload: Mapping[str, Any]) -> dict[str, Any]:
    """Cap QA payload: issue counts by severity/code plus bounded examples.

    ``network.qa.analyze_road_graph`` returns separate ``errors`` and
    ``warnings`` lists (not a single ``issues`` list); both are summarised.
    """
    issues = [
        issue
        for issue in (*(qa_payload.get("errors") or []), *(qa_payload.get("warnings") or []),
                      *(qa_payload.get("issues") or []))
        if isinstance(issue, Mapping)
    ]
    by_severity: Counter[str] = Counter()
    by_code: Counter[str] = Counter()
    examples: dict[str, list[Any]] = defaultdict(list)
    for issue in issues:
        if not isinstance(issue, Mapping):
            continue
        severity = str(issue.get("severity", "?"))
        code = str(issue.get("code", "?"))
        by_severity[severity] += 1
        by_code[code] += 1
        if len(examples[code]) < 5:
            examples[code].extend((issue.get("feature_ids") or [])[:5])
    return {
        "schema_version": qa_payload.get("schema_version"),
        "validation_status": qa_payload.get("validation_status"),
        "by_severity": dict(sorted(by_severity.items())),
        "by_code": dict(sorted(by_code.items())),
        "error_count": by_severity.get("ERROR", 0),
        "warning_count": by_severity.get("WARNING", 0),
        "example_feature_ids": {code: ids[:5] for code, ids in sorted(examples.items())},
    }


def build_validation_report(
    graph: nx.MultiDiGraph,
    *,
    study_area: Any = None,
    study_area_crs: str = "EPSG:4326",
) -> dict[str, Any]:
    """Build the full M3 validation report dict for one directed multigraph."""
    checks: dict[str, dict[str, Any]] = {}

    qa = analyze_road_graph(
        graph, study_area=study_area, study_area_crs=study_area_crs, truncate_by_edge=True
    )
    qa_summary = _summarize_qa(qa if isinstance(qa, Mapping) else {})
    checks["qa_integrity"] = {
        "verdict": "fail" if qa_summary["error_count"] > 0 else "pass",
        "detail": f"ERROR issues={qa_summary['error_count']} WARNING issues={qa_summary['warning_count']}",
        "summary": qa_summary,
    }

    connectivity = analyze_connectivity(graph)
    junctions = inventory_junctions(graph)
    node_count = graph.number_of_nodes()
    largest_fraction = 0.0
    # Connectivity payload is a section dict; derive fractions from the graph
    # directly so verdicts do not depend on payload key layout.
    weak_sizes = [len(c) for c in nx.weakly_connected_components(graph)] if node_count else []
    if weak_sizes and node_count:
        largest_fraction = max(weak_sizes) / node_count
    dead_end_fraction = (junctions["counts"]["dead_end"] / node_count) if node_count else 0.0
    if largest_fraction < FAIL_LARGEST_COMPONENT_FRACTION:
        comp_verdict = "fail"
    elif largest_fraction < WARN_LARGEST_COMPONENT_FRACTION:
        comp_verdict = "warn"
    else:
        comp_verdict = "pass"
    checks["connectivity"] = {
        "verdict": comp_verdict,
        "detail": (
            f"largest weak component fraction={largest_fraction:.4f} "
            f"components={len(weak_sizes)} dead_end_fraction={dead_end_fraction:.4f}"
        ),
        "metrics": {"largest_weak_fraction": round(largest_fraction, 6),
                    "weak_component_count": len(weak_sizes),
                    "dead_end_fraction": round(dead_end_fraction, 6)},
        "section": connectivity,
    }
    checks["dead_ends"] = {
        "verdict": "warn" if dead_end_fraction > WARN_DEAD_END_FRACTION else "pass",
        "detail": f"dead_end nodes={junctions['counts']['dead_end']} of {node_count}",
        "counts": junctions["counts"],
        "signal_node_ids": junctions["signal_node_ids"],
    }

    directionality = analyze_directionality(graph)
    checks["directionality"] = {
        "verdict": "pass",
        "detail": "see embedded directionality section (descriptive; no threshold)",
        "section": directionality,
    }

    # Length sanity + self-loops + geometry presence.
    total_edges = graph.number_of_edges()
    missing_length = zero_length = self_loops = with_geometry = 0
    oneway_edges = oneway_with_reverse = 0
    for u, v, data in graph.edges(data=True):
        length = _length_m(data)
        if length is None:
            missing_length += 1
        elif length <= 0:
            zero_length += 1
        if u == v:
            self_loops += 1
        if data.get("geometry") is not None:
            with_geometry += 1
        if str(data.get("oneway", "")).strip().lower() in _ONEWAY_YES:
            oneway_edges += 1
            if graph.has_edge(v, u):
                oneway_with_reverse += 1
    zero_fraction = (zero_length / total_edges) if total_edges else 0.0
    checks["length_sanity"] = {
        "verdict": "fail" if zero_fraction > FAIL_ZERO_LENGTH_FRACTION else (
            "warn" if (zero_length or missing_length) else "pass"),
        "detail": (
            f"missing_length={missing_length} zero_or_negative={zero_length} "
            f"self_loops={self_loops} with_geometry={with_geometry}/{total_edges}"
        ),
        "metrics": {
            "total_edges": total_edges,
            "missing_length": missing_length,
            "zero_or_negative_length": zero_length,
            "self_loops": self_loops,
            "parallel_edge_pairs": parallel_edge_pairs(graph),
            "with_geometry": with_geometry,
        },
    }
    oneway_fraction = (oneway_with_reverse / oneway_edges) if oneway_edges else 0.0
    checks["oneway_consistency"] = {
        "verdict": "warn" if oneway_fraction > WARN_ONEWAY_INCONSISTENT_FRACTION else "pass",
        "detail": (
            f"oneway=yes edges={oneway_edges} with reverse directed edge present="
            f"{oneway_with_reverse} ({oneway_fraction:.4f}); reverse presence can also "
            "arise from parallel two-way ways sharing endpoints - review, do not auto-fix"
        ),
        "metrics": {"oneway_edges": oneway_edges,
                    "oneway_with_reverse": oneway_with_reverse,
                    "inconsistent_fraction": round(oneway_fraction, 6)},
    }

    # Attribute coverage by highway class.
    by_class: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "lanes": 0, "maxspeed": 0})
    for _u, _v, data in graph.edges(data=True):
        highway = data.get("highway")
        classes = highway if isinstance(highway, (list, tuple)) else [highway]
        for cls in classes:
            row = by_class[str(cls or "(missing)")]
            row["total"] += 1
            if data.get("lanes") is not None:
                row["lanes"] += 1
            if data.get("maxspeed") is not None:
                row["maxspeed"] += 1
    coverage_by_class = {
        cls: {
            **row,
            "lanes_fraction": round(row["lanes"] / row["total"], 6) if row["total"] else 0.0,
            "maxspeed_fraction": round(row["maxspeed"] / row["total"], 6) if row["total"] else 0.0,
        }
        for cls, row in sorted(by_class.items())
    }
    lanes_total = sum(r["lanes"] for r in by_class.values())
    maxspeed_total = sum(r["maxspeed"] for r in by_class.values())
    # Multi-class edges counted once per class above; headline fractions use
    # directed-edge totals for comparability with the M2-U2 audit.
    lanes_fraction = (lanes_total / total_edges) if total_edges else 0.0
    maxspeed_fraction = (maxspeed_total / total_edges) if total_edges else 0.0
    checks["attribute_coverage"] = {
        "verdict": "warn" if (lanes_fraction < WARN_LANES_COVERAGE or maxspeed_fraction < WARN_MAXSPEED_COVERAGE) else "pass",
        "detail": (
            f"lanes present fraction={lanes_fraction:.4f} (warn below {WARN_LANES_COVERAGE}); "
            f"maxspeed present fraction={maxspeed_fraction:.4f} (warn below {WARN_MAXSPEED_COVERAGE}); "
            "missing tags are documented gaps, never imputed here"
        ),
        "metrics": {"lanes_fraction": round(lanes_fraction, 6),
                    "maxspeed_fraction": round(maxspeed_fraction, 6)},
        "by_highway_class": coverage_by_class,
    }

    signal_counts = junctions["counts"]
    checks["signals"] = {
        "verdict": "warn" if signal_counts["signal_missing_signals_key"] or signal_counts["signal_low_degree"] else "pass",
        "detail": (
            f"signal nodes={signal_counts['signal']} "
            f"missing_signals_key={signal_counts['signal_missing_signals_key']} "
            f"low_degree={signal_counts['signal_low_degree']} (phases unknown; flagged, not invented)"
        ),
        "counts": signal_counts,
    }

    overall = _worst([c["verdict"] for c in checks.values()])
    return {
        "schema_version": 1,
        "overall_verdict": overall,
        "graph": {
            "node_count": node_count,
            "directed_edge_count": total_edges,
            "type": type(graph).__name__,
        },
        "thresholds": {
            "warn_largest_component_fraction": WARN_LARGEST_COMPONENT_FRACTION,
            "fail_largest_component_fraction": FAIL_LARGEST_COMPONENT_FRACTION,
            "warn_dead_end_fraction": WARN_DEAD_END_FRACTION,
            "warn_lanes_coverage": WARN_LANES_COVERAGE,
            "warn_maxspeed_coverage": WARN_MAXSPEED_COVERAGE,
            "warn_oneway_inconsistent_fraction": WARN_ONEWAY_INCONSISTENT_FRACTION,
            "fail_zero_length_fraction": FAIL_ZERO_LENGTH_FRACTION,
        },
        "checks": checks,
        "interpretation": (
            "Validation describes this extracted graph only (OSM mapping coverage, "
            "topology, tag consistency). It is not a traffic measurement, not field "
            "verification, and not a SUMO-readiness claim."
        ),
    }


def render_validation_markdown(report: Mapping[str, Any]) -> str:
    """Render the validation report as a compact Markdown document."""
    graph = report.get("graph") or {}
    lines = [
        "# M3 road-network validation report",
        "",
        f"- Overall verdict: **{report.get('overall_verdict')}**",
        f"- Graph: {graph.get('node_count')} nodes, {graph.get('directed_edge_count')} directed edges",
        "",
        "| Check | Verdict | Detail |",
        "|---|---|---|",
    ]
    for name, check in (report.get("checks") or {}).items():
        detail = str(check.get("detail", "")).replace("|", "\\|")
        lines.append(f"| {name} | {check.get('verdict')} | {detail} |")
    lines.append("")
    lines.append(f"_{report.get('interpretation', '')}_")
    return "\n".join(lines) + "\n"


__all__ = ["build_validation_report", "render_validation_markdown"]
