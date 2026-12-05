"""Tests for directed connectivity metrics."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.analysis.connectivity import analyze_connectivity, reachability_from
from traffic_twin.analysis.contracts import AnalysisError


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3, 4, 5):
        graph.add_node(node, x=85.3 + node / 1000, y=27.7 + node / 1000)
    graph.add_edge(1, 2, key=0, osmid=10, highway="primary", length=1.0)
    graph.add_edge(2, 1, key=0, osmid=10, highway="primary", length=1.0)
    graph.add_edge(2, 3, key=0, osmid=11, highway="residential", length=1.0)
    graph.add_edge(3, 4, key=0, osmid=12, highway="service", length=1.0)
    return graph


def test_weak_and_strong_connectivity_are_not_conflated() -> None:
    payload = analyze_connectivity(_graph())
    metrics = payload["metrics"]

    # 1<->2 mutually reachable, 3 and 4 are one-way-only tails, 5 is isolated.
    assert metrics["weak_component_count"]["value"] == 2
    assert metrics["strong_component_count"]["value"] == 4
    assert metrics["largest_weak_component_nodes"]["value"] == 4
    assert metrics["largest_strong_component_nodes"]["value"] == 2


def test_connectivity_flags_carry_explicit_meanings() -> None:
    metrics = analyze_connectivity(_graph())["metrics"]
    assert metrics["is_weakly_connected"]["value"] is False
    assert metrics["is_strongly_connected"]["value"] is False


def test_isolated_nodes_are_reported_by_identity() -> None:
    payload = analyze_connectivity(_graph())
    assert payload["metrics"]["isolated_node_count"]["value"] == 1
    assert payload["isolated_node_ids"] == ["5"]


def test_fractions_are_marked_as_incomplete_measures() -> None:
    metrics = analyze_connectivity(_graph())["metrics"]
    assert metrics["largest_weak_component_fraction"]["status"] == "WARNING"
    assert metrics["largest_weak_component_fraction"]["value"] == 0.8


def test_component_size_distributions_are_recorded() -> None:
    payload = analyze_connectivity(_graph())
    assert payload["weak_component_size_distribution"] == {1: 1, 4: 1}
    assert payload["strong_component_size_distribution"] == {1: 3, 2: 1}


def test_warnings_explain_disconnection() -> None:
    payload = analyze_connectivity(_graph())
    warnings = " ".join(payload["warnings"])
    assert "no incident edge" in warnings
    assert "not weakly connected" in warnings


def test_strongly_connected_graph_reports_single_components() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_edge(1, 2, key=0)
    graph.add_edge(2, 1, key=0)
    metrics = analyze_connectivity(graph)["metrics"]
    assert metrics["weak_component_count"]["value"] == 1
    assert metrics["strong_component_count"]["value"] == 1
    assert metrics["is_strongly_connected"]["value"] is True


def test_parallel_edges_do_not_change_component_counts() -> None:
    graph = _graph()
    graph.add_edge(1, 2, key=1, osmid=99, highway="primary", length=1.0)
    metrics = analyze_connectivity(graph)["metrics"]
    assert metrics["weak_component_count"]["value"] == 2
    assert metrics["strong_component_count"]["value"] == 4


def test_non_multigraph_input_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_connectivity(nx.DiGraph())


# -- reachability ------------------------------------------------------------


def test_reachability_follows_direction_only() -> None:
    payload = reachability_from(_graph(), 1)
    assert payload["reachable_node_count"] == 3
    assert payload["reachable_node_ids"] == ["2", "3", "4"]


def test_reachability_from_a_tail_node_is_empty() -> None:
    payload = reachability_from(_graph(), 4)
    assert payload["reachable_node_count"] == 0
    assert payload["status"] == "OK"


def test_reachability_of_a_missing_node_is_not_available_not_empty() -> None:
    payload = reachability_from(_graph(), 99)
    assert payload["status"] == "NOT_AVAILABLE"
    metric = payload["metrics"]["reachable_node_count"]
    assert metric["value"] is None
    assert metric["method"] == "not_computed"


def test_reachability_preview_is_bounded() -> None:
    payload = reachability_from(_graph(), 1, limit=2)
    assert payload["reachable_node_ids"] == ["2", "3"]
    assert payload["reachable_node_ids_truncated"] is True
