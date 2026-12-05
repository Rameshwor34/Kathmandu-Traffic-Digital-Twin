"""Tests for the traffic-control inventory."""

from __future__ import annotations

import copy

import networkx as nx
import pytest

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.control import analyze_control_nodes


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700, highway="traffic_signals",
                   **{"traffic_signals:direction": "forward"})
    graph.add_node(2, x=85.301, y=27.701, highway="traffic_signals")
    graph.add_node(3, x=85.302, y=27.702, highway="crossing", crossing="marked")
    graph.add_node(4, x=85.303, y=27.703)
    graph.add_edge(1, 2, key=0, highway="primary")
    graph.add_edge(2, 1, key=0, highway="primary")
    graph.add_edge(2, 4, key=0, highway="residential")
    return graph


def test_signal_nodes_are_inventoried() -> None:
    payload = analyze_control_nodes(_graph())
    assert payload["metrics"]["traffic_signal_node_count"]["value"] == 2
    assert payload["traffic_signal_node_ids"] == ["1", "2"]


def test_crossings_are_not_counted_as_signals() -> None:
    payload = analyze_control_nodes(_graph())
    assert "3" not in payload["traffic_signal_node_ids"]


def test_completeness_is_stated_as_unknown() -> None:
    payload = analyze_control_nodes(_graph())
    metric = payload["metrics"]["traffic_signal_node_count"]
    assert payload["completeness"] == "unknown"
    assert "not evidence that every physical signal" in metric["note"]
    assert metric["status"] == "WARNING"


def test_signal_programs_are_not_invented() -> None:
    metric = analyze_control_nodes(_graph())["metrics"]["signal_program_available"]
    assert metric["status"] == "NOT_AVAILABLE"
    assert metric["method"] == "not_computed"
    assert metric["value"] is None
    assert "never inferred" in metric["note"]


def test_connected_edge_count_uses_both_directions() -> None:
    metrics = analyze_control_nodes(_graph())["metrics"]
    # Node 1: in 1 + out 1, node 2: in 1 + out 2.
    assert metrics["signal_connected_edge_count"]["value"] == 5


def test_missing_parameter_tags_are_counted() -> None:
    metrics = analyze_control_nodes(_graph())["metrics"]
    assert metrics["signals_without_parameter_tags"]["value"] == 1


def test_parameter_tag_counts_are_recorded() -> None:
    payload = analyze_control_nodes(_graph())
    assert payload["signal_parameter_tag_counts"] == {"traffic_signals:direction": 1}


def test_spatial_bounds_cover_the_signal_nodes() -> None:
    payload = analyze_control_nodes(_graph())
    assert payload["signal_spatial_bounds"] == [85.300, 27.700, 85.301, 27.701]


def test_reload_retention_is_checked_when_a_reloaded_graph_is_supplied() -> None:
    graph = _graph()
    reloaded = copy.deepcopy(graph)
    assert (
        analyze_control_nodes(graph, reloaded=reloaded)["metrics"][
            "signals_retained_after_reload"
        ]["value"]
        == 2
    )


def test_lost_signal_after_reload_is_a_warning() -> None:
    graph = _graph()
    reloaded = copy.deepcopy(graph)
    reloaded.nodes[2]["highway"] = "crossing"
    metric = analyze_control_nodes(graph, reloaded=reloaded)["metrics"][
        "signals_retained_after_reload"
    ]
    assert metric["value"] == 1
    assert metric["status"] == "WARNING"


def test_graph_without_signals_says_so() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_edge(1, 2, key=0, highway="primary")
    payload = analyze_control_nodes(graph)
    assert payload["metrics"]["traffic_signal_node_count"]["value"] == 0
    assert any("no traffic-signal nodes" in warning for warning in payload["warnings"])


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_control_nodes(nx.DiGraph())
