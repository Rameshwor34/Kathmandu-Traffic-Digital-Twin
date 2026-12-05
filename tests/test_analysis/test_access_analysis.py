"""Tests for motor-vehicle access metadata assessment."""

from __future__ import annotations

import json

import networkx as nx
import pytest

from traffic_twin.analysis.access_analysis import (
    ACCESS_STATUS_ATTRIBUTE,
    ROUTING_STATUS_ATTRIBUTE,
    UNCERTAINTY_STATEMENT,
    VEHICLE_JSON_ATTRIBUTE,
    analyze_access_metadata,
)
from traffic_twin.analysis.contracts import AnalysisError


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3):
        graph.add_node(node, x=85.3, y=27.7)

    graph.add_edge(
        1, 2, key=0, highway="primary",
        **{
            ACCESS_STATUS_ATTRIBUTE: "unspecified",
            ROUTING_STATUS_ATTRIBUTE: "default_rules_required",
            VEHICLE_JSON_ATTRIBUTE: "{}",
        },
    )
    graph.add_edge(
        2, 1, key=0, highway="primary",
        **{
            ACCESS_STATUS_ATTRIBUTE: "restricted",
            ROUTING_STATUS_ATTRIBUTE: "restricted_access",
            VEHICLE_JSON_ATTRIBUTE: json.dumps(
                {"motorcar": {"value": "no", "status": "restricted"}}
            ),
            "traffic_twin_conditional_access_json": json.dumps(
                {"motor_vehicle:conditional": "no @ (22:00-06:00)"}
            ),
        },
    )
    graph.add_edge(
        2, 3, key=0, highway="residential",
        **{
            ACCESS_STATUS_ATTRIBUTE: "allowed",
            ROUTING_STATUS_ATTRIBUTE: "explicitly_allowed",
            VEHICLE_JSON_ATTRIBUTE: json.dumps(
                {
                    "motorcar": {"value": "yes", "status": "allowed"},
                    "motorcycle": {"value": "yes", "status": "allowed"},
                }
            ),
        },
    )
    graph.add_edge(3, 2, key=0, highway="residential")
    return graph


def test_access_counts_are_separated_by_status() -> None:
    metrics = analyze_access_metadata(_graph())["metrics"]
    assert metrics["edges_explicitly_allowed"]["value"] == 1
    assert metrics["edges_explicitly_restricted"]["value"] == 1
    assert metrics["edges_with_unspecified_access"]["value"] == 2


def test_absence_of_a_tag_is_never_a_verdict() -> None:
    metric = analyze_access_metadata(_graph())["metrics"]["edges_with_unspecified_access"]
    assert metric["status"] == "WARNING"
    assert "neither permission nor prohibition" in UNCERTAINTY_STATEMENT
    assert metric["note"] == UNCERTAINTY_STATEMENT


def test_annotation_coverage_is_reported() -> None:
    metrics = analyze_access_metadata(_graph())["metrics"]
    assert metrics["edges_with_policy_annotation"]["value"] == 3
    assert metrics["access_coverage_fraction"]["value"] == 0.75


def test_conditional_access_is_counted_not_evaluated() -> None:
    metrics = analyze_access_metadata(_graph())["metrics"]
    assert metrics["edges_with_conditional_access"]["value"] == 1
    assert "not evaluated" in metrics["edges_with_conditional_access"]["note"]


def test_vehicle_specific_tags_are_reported_per_class() -> None:
    payload = analyze_access_metadata(_graph())
    assert payload["vehicle_specific_tag_edge_counts"] == {
        "motorcar": 2,
        "motorcycle": 1,
    }
    assert payload["metrics"]["vehicle_specific_tag_class_count"]["value"] == 2


def test_motorcar_and_motorcycle_differences_are_surfaced() -> None:
    payload = analyze_access_metadata(_graph())
    assert payload["motorcar_vs_motorcycle"] == {
        "motorcar_tagged_edges": 2,
        "motorcycle_tagged_edges": 1,
        "divergent": True,
    }


def test_status_distributions_are_recorded() -> None:
    payload = analyze_access_metadata(_graph())
    assert payload["effective_access_status_counts"] == {
        "allowed": 1,
        "missing": 1,
        "restricted": 1,
        "unspecified": 1,
    }
    assert payload["routing_access_status_counts"]["restricted_access"] == 1


def test_malformed_vehicle_json_does_not_invent_tags() -> None:
    graph = _graph()
    graph[1][2][0][VEHICLE_JSON_ATTRIBUTE] = "{not json"
    payload = analyze_access_metadata(graph)
    assert payload["vehicle_specific_tag_edge_counts"] == {
        "motorcar": 2,
        "motorcycle": 1,
    }


def test_no_binary_accessibility_label_is_produced() -> None:
    payload = analyze_access_metadata(_graph())
    assert "accessible" not in json.dumps(payload).lower()
    assert any("No binary real-world accessibility label" in note for note in payload["notes"])


def test_empty_annotation_set_is_handled() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_edge(1, 2, key=0, highway="primary")
    metrics = analyze_access_metadata(graph)["metrics"]
    assert metrics["edges_with_policy_annotation"]["value"] == 0
    assert metrics["access_coverage_fraction"]["value"] == 0.0


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_access_metadata(nx.Graph())
