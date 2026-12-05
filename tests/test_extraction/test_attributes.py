"""Tests for road and traffic-control attribute preservation checks."""

from __future__ import annotations

import math

import networkx as nx
import pytest

from traffic_twin.extraction.attributes import (
    POLICY_NODE_TAGS,
    REQUIRED_EDGE_ATTRIBUTES,
    AttributeError_,
    assert_required_attributes,
    attribute_coverage,
    crossing_node_ids,
    junction_node_ids,
    node_tag_coverage,
    numeric_attribute_is_finite,
    preserved_attribute_names,
    signal_node_ids,
    traffic_control_summary,
)


def _edge_data(**overrides) -> dict:
    data = {
        "osmid": 100,
        "highway": "primary",
        "length": 125.5,
        "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
    }
    data.update(overrides)
    return data


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=85.30, y=27.70, highway="traffic_signals", junction="yes")
    graph.add_node(2, x=85.31, y=27.71, highway="crossing", crossing="marked")
    graph.add_node(3, x=85.32, y=27.72)
    graph.add_edge(1, 2, key=0, **_edge_data(maxspeed="40", lanes="2"))
    graph.add_edge(2, 3, key=0, **_edge_data(osmid=101, highway="residential"))
    return graph


# -- traffic-control inventory ----------------------------------------------


def test_signal_nodes_are_found_and_sorted() -> None:
    graph = nx.MultiDiGraph()
    graph.add_node("b", highway="traffic_signals")
    graph.add_node("a", highway="traffic_signals")
    graph.add_node("c", highway="crossing")
    assert signal_node_ids(graph) == ["a", "b"]


def test_junction_and_crossing_nodes_are_counted_separately() -> None:
    graph = _graph()
    assert junction_node_ids(graph) == ["1"]
    assert crossing_node_ids(graph) == ["2"]


def test_absent_traffic_control_tags_yield_empty_inventories() -> None:
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=0, y=0)
    assert signal_node_ids(graph) == []
    assert junction_node_ids(graph) == []


def test_traffic_control_summary_does_not_claim_completeness() -> None:
    summary = traffic_control_summary(_graph())
    assert summary["traffic_signal_node_count"] == 1
    assert summary["completeness"] == "unknown"
    assert "does not establish" in summary["completeness_note"]


# -- required attributes -----------------------------------------------------


def test_required_attributes_present_passes() -> None:
    assert_required_attributes(_graph())


def test_missing_required_attribute_is_named() -> None:
    graph = _graph()
    del graph[2][3][0]["length"]
    with pytest.raises(AttributeError_, match="length"):
        assert_required_attributes(graph)


def test_graph_without_edges_cannot_be_verified() -> None:
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=0, y=0)
    with pytest.raises(AttributeError_, match="graph has no edges"):
        assert_required_attributes(graph)


def test_required_attribute_list_includes_policy_provenance() -> None:
    assert "traffic_twin_policy_id" in REQUIRED_EDGE_ATTRIBUTES
    assert "osmid" in REQUIRED_EDGE_ATTRIBUTES


# -- coverage ----------------------------------------------------------------


def test_attribute_coverage_counts_edges_and_totals() -> None:
    coverage = attribute_coverage(_graph())
    assert coverage["directed_edge_count"] == 2
    assert coverage["edges_with_maxspeed"] == 1
    assert coverage["edges_with_lanes"] == 1
    assert coverage["edges_with_osmid"] == 2
    assert coverage["edges_with_geometry"] == 0


def test_attribute_coverage_reports_traffic_control_counts() -> None:
    coverage = attribute_coverage(_graph())
    assert coverage["traffic_signal_node_count"] == 1
    assert coverage["junction_node_count"] == 1
    assert coverage["crossing_node_count"] == 1


def test_node_tag_coverage_counts_each_preserved_tag() -> None:
    coverage = node_tag_coverage(_graph())
    assert coverage["node_count"] == 3
    assert coverage["nodes_with_highway"] == 2
    assert coverage["nodes_with_junction"] == 1
    assert coverage["nodes_with_crossing"] == 1
    assert coverage["nodes_with_traffic_signals"] == 0


def test_preserved_attribute_names_lists_what_exists() -> None:
    names = preserved_attribute_names(_graph())
    assert "junction" in names["node_attributes"]
    assert "crossing" in names["node_attributes"]
    assert "maxspeed" in names["edge_attributes"]
    assert names["node_attributes"] == sorted(names["node_attributes"])
    assert names["edge_attributes"] == sorted(names["edge_attributes"])


def test_policy_node_tags_cover_traffic_control_semantics() -> None:
    for tag in ("highway", "junction", "traffic_signals", "crossing"):
        assert tag in POLICY_NODE_TAGS


# -- numeric stability -------------------------------------------------------


def test_finite_lengths_produce_no_offenders() -> None:
    assert numeric_attribute_is_finite(_graph(), "length") == []


def test_non_finite_length_is_reported_with_its_identity() -> None:
    graph = _graph()
    graph[1][2][0]["length"] = float("inf")
    assert numeric_attribute_is_finite(graph, "length") == ["1->2#0"]


def test_nan_length_is_reported() -> None:
    graph = _graph()
    graph[1][2][0]["length"] = float("nan")
    offenders = numeric_attribute_is_finite(graph, "length")
    assert offenders == ["1->2#0"]
    assert math.isnan(graph[1][2][0]["length"])


def test_non_numeric_length_is_reported() -> None:
    graph = _graph()
    graph[1][2][0]["length"] = "unknown"
    assert numeric_attribute_is_finite(graph, "length") == ["1->2#0"]


def test_absent_attribute_is_not_an_offender() -> None:
    graph = _graph()
    graph[1][2][0].pop("length")
    assert numeric_attribute_is_finite(graph, "length") == []
