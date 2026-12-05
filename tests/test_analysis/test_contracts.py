"""Tests for analytics contracts: metric status, determinism and read-only use."""

from __future__ import annotations

import json

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.analysis.contracts import (
    ANALYSIS_SCHEMA_VERSION,
    METHOD_ESTIMATED,
    METHOD_EXACT,
    METHOD_NOT_COMPUTED,
    STATUS_NOT_AVAILABLE,
    STATUS_OK,
    STATUS_WARNING,
    AnalysisError,
    MetricResult,
    build_report,
    graph_fingerprint,
    graph_shape,
    report_fingerprint,
    report_json,
    require_crs,
    require_directed_multigraph,
    section,
    simple_undirected,
)


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700, highway="traffic_signals")
    graph.add_node(2, x=85.301, y=27.701)
    graph.add_node(3, x=85.302, y=27.702)
    graph.add_edge(
        1, 2, key=0, osmid=10, highway="primary", length=140.0, oneway=True,
        geometry=LineString([(85.300, 27.700), (85.301, 27.701)]),
    )
    graph.add_edge(2, 1, key=0, osmid=10, highway="primary", length=140.0, oneway=False)
    graph.add_edge(2, 3, key=0, osmid=11, highway="residential", length=150.0)
    return graph


# -- metric results ----------------------------------------------------------


def test_available_metric_serializes_value_and_method() -> None:
    payload = MetricResult(name="count", value=3, unit="nodes").as_dict()
    assert payload == {"value": 3, "status": STATUS_OK, "method": METHOD_EXACT, "unit": "nodes"}


def test_unavailable_metric_cannot_carry_a_value() -> None:
    with pytest.raises(AnalysisError, match="must not be reported as a number"):
        MetricResult(
            name="speed",
            value=40,
            status=STATUS_NOT_AVAILABLE,
            method=METHOD_NOT_COMPUTED,
        )


def test_unavailable_metric_must_not_claim_it_was_computed() -> None:
    with pytest.raises(AnalysisError, match="claims to be computed"):
        MetricResult(
            name="speed", value=None, status=STATUS_NOT_AVAILABLE, method=METHOD_EXACT
        )


def test_available_metric_requires_a_value() -> None:
    with pytest.raises(AnalysisError, match="has no value"):
        MetricResult(name="speed", value=None)


def test_estimated_metric_must_declare_its_approximation() -> None:
    with pytest.raises(AnalysisError, match="does not record its approximation"):
        MetricResult(name="betweenness", value=1.0, method=METHOD_ESTIMATED)

    declared = MetricResult(
        name="betweenness",
        value=1.0,
        method=METHOD_ESTIMATED,
        parameters={"approximation": "k=64 sampled sources"},
    )
    assert declared.as_dict()["parameters"]["approximation"].startswith("k=64")


def test_non_finite_metric_is_rejected() -> None:
    with pytest.raises(AnalysisError, match="NaN or infinite"):
        MetricResult(name="ratio", value=float("inf"))


def test_unknown_status_and_method_are_rejected() -> None:
    with pytest.raises(AnalysisError, match="status must be one of"):
        MetricResult(name="x", value=1, status="MAYBE")
    with pytest.raises(AnalysisError, match="method must be"):
        MetricResult(name="x", value=1, method="guess")


def test_metric_name_is_required() -> None:
    with pytest.raises(AnalysisError, match="name must be a non-empty string"):
        MetricResult(name=" ", value=1)


# -- sections ----------------------------------------------------------------


def test_section_status_escalates_from_ok() -> None:
    ok = section("s", {"a": MetricResult(name="a", value=1)})
    assert ok["status"] == STATUS_OK

    warned = section("s", {"a": MetricResult(name="a", value=1, status=STATUS_WARNING)})
    assert warned["status"] == STATUS_WARNING

    estimated = section(
        "s",
        {
            "a": MetricResult(
                name="a", value=1, method=METHOD_ESTIMATED,
                parameters={"approximation": "sampled"},
            )
        },
    )
    assert estimated["status"] == STATUS_WARNING

    missing = section(
        "s",
        {
            "a": MetricResult(
                name="a", value=None, status=STATUS_NOT_AVAILABLE,
                method=METHOD_NOT_COMPUTED,
            )
        },
    )
    assert missing["status"] == STATUS_NOT_AVAILABLE


def test_section_keys_are_sorted_for_determinism() -> None:
    payload = section(
        "s",
        {"z": MetricResult(name="z", value=1), "a": MetricResult(name="a", value=2)},
    )
    assert list(payload["metrics"]) == ["a", "z"]


def test_section_rejects_non_metric_values() -> None:
    with pytest.raises(AnalysisError, match="must be a MetricResult"):
        section("s", {"a": 1})  # type: ignore[dict-item]


# -- graph requirements ------------------------------------------------------


def test_undirected_or_simple_graphs_are_rejected() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        require_directed_multigraph(nx.Graph())
    with pytest.raises(AnalysisError, match="directed multigraph"):
        require_directed_multigraph(nx.DiGraph())


def test_empty_graph_is_rejected() -> None:
    with pytest.raises(AnalysisError, match="non-empty graph"):
        require_directed_multigraph(nx.MultiDiGraph())


def test_missing_crs_is_an_error_not_a_guess() -> None:
    graph = nx.MultiDiGraph()
    with pytest.raises(AnalysisError, match="has no CRS"):
        require_crs(graph)


def test_projection_preserves_nodes_and_does_not_mutate() -> None:
    graph = _graph()
    before = (graph.number_of_nodes(), graph.number_of_edges(), sorted(graph.nodes))
    projection = simple_undirected(graph)

    assert projection.number_of_nodes() == 3
    assert projection.number_of_edges() == 2
    assert not projection.is_directed()
    assert (graph.number_of_nodes(), graph.number_of_edges(), sorted(graph.nodes)) == before


# -- fingerprints ------------------------------------------------------------


def test_fingerprint_is_stable_and_content_sensitive() -> None:
    graph = _graph()
    first = graph_fingerprint(graph)
    assert first == graph_fingerprint(graph)
    assert len(first) == 64

    graph[2][3][0]["length"] = 999.0
    assert graph_fingerprint(graph) != first


def test_fingerprint_ignores_irrelevant_attributes() -> None:
    graph = _graph()
    first = graph_fingerprint(graph)
    graph.nodes[2]["unrelated_note"] = "not part of the fingerprint"
    assert graph_fingerprint(graph) == first


def test_graph_shape_reports_measured_structure() -> None:
    shape = graph_shape(_graph())
    assert shape.node_count == 3
    assert shape.edge_count == 3
    assert shape.directed is True
    assert shape.multigraph is True
    assert shape.crs == "epsg:4326"
    assert shape.as_dict()["fingerprint"] == shape.fingerprint


# -- report ------------------------------------------------------------------


def _report() -> dict:
    return build_report(
        {"connectivity": section("connectivity", {"a": MetricResult(name="a", value=1)})},
        shape=graph_shape(_graph()),
        created_utc="2026-12-05T00:00:00.000000Z",
        configuration={"target_crs": "EPSG:32645"},
        software={"networkx": "3.7"},
        limitations=["Synthetic fixture only."],
    )


def test_report_records_schema_and_versioned_sections() -> None:
    report = _report()
    assert report["analysis_schema_version"] == ANALYSIS_SCHEMA_VERSION
    assert "connectivity" in report["sections"]
    assert report["limitations"] == ["Synthetic fixture only."]


def test_report_json_is_deterministic() -> None:
    assert report_json(_report()) == report_json(_report())
    assert json.loads(report_json(_report()))["graph"]["node_count"] == 3


def test_report_fingerprint_ignores_the_timestamp() -> None:
    first = _report()
    second = dict(first, created_utc="2027-01-01T00:00:00.000000Z")
    assert report_fingerprint(first) == report_fingerprint(second)


def test_report_json_rejects_an_unknown_schema_version() -> None:
    report = _report()
    report["analysis_schema_version"] = 99
    with pytest.raises(AnalysisError, match="analysis_schema_version must be 1"):
        report_json(report)
