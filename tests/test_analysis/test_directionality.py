"""Tests for directionality and potential-movement reporting."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.directionality import analyze_directionality


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3):
        graph.add_node(node, x=85.3, y=27.7)
    graph.add_edge(1, 2, key=0, highway="primary", oneway="yes")
    graph.add_edge(2, 1, key=0, highway="primary", oneway="yes")
    graph.add_edge(2, 3, key=0, highway="primary")
    return graph


def test_one_way_counts_come_from_source_tags() -> None:
    metrics = analyze_directionality(_graph())["metrics"]
    assert metrics["declared_one_way_edge_count"]["value"] == 2
    assert metrics["edges_without_oneway_tag"]["value"] == 1


def test_missing_tag_is_not_treated_as_two_way() -> None:
    metric = analyze_directionality(_graph())["metrics"]["edges_without_oneway_tag"]
    assert metric["status"] == "WARNING"
    assert "not evidence of two-way operation" in metric["note"]


def test_bidirectional_and_single_direction_pairs_are_separated() -> None:
    metrics = analyze_directionality(_graph())["metrics"]
    assert metrics["bidirectional_node_pair_count"]["value"] == 1
    assert metrics["single_direction_node_pair_count"]["value"] == 1


def test_potential_movements_are_labelled_as_not_legal_turns() -> None:
    metric = analyze_directionality(_graph())["metrics"]["potential_movement_count"]
    assert metric["status"] == "WARNING"
    assert "not legal turn permissions" in metric["note"]
    assert metric["parameters"]["definition"].startswith("sum over nodes")


def test_potential_movement_arithmetic() -> None:
    # Edges are 1->2, 2->1 and 2->3: node 1 has in 1 x out 1 = 1, node 2 has
    # in 1 x out 2 = 2, node 3 has in 1 x out 0 = 0, so the total is 3.
    assert analyze_directionality(_graph())["metrics"]["potential_movement_count"]["value"] == 3


def test_reverse_one_way_tag_is_counted_separately() -> None:
    graph = _graph()
    graph.add_edge(3, 1, key=0, highway="primary", oneway="-1")
    metrics = analyze_directionality(graph)["metrics"]
    assert metrics["declared_reverse_one_way_edge_count"]["value"] == 1


def test_oneway_value_counts_include_missing() -> None:
    payload = analyze_directionality(_graph())
    assert payload["oneway_value_counts"] == {"missing": 1, "yes": 2}


def test_missing_oneway_produces_a_warning() -> None:
    payload = analyze_directionality(_graph())
    assert any("no oneway tag" in warning for warning in payload["warnings"])


def test_two_way_graph_has_no_declared_one_way_edges() -> None:
    graph = _graph()
    for _, _, _, data in graph.edges(keys=True, data=True):
        data.pop("oneway", None)
    assert analyze_directionality(graph)["metrics"]["declared_one_way_edge_count"]["value"] == 0


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_directionality(nx.DiGraph())
