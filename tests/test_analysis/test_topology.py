"""Tests for node topology and junction-candidate reporting."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.topology import (
    JUNCTION_CANDIDATE_MIN_NEIGHBOURS,
    analyze_topology,
)


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3, 4):
        graph.add_node(node, x=85.3, y=27.7)
    # 1 is a dead end, 2 has four distinct neighbours, 3 is a through node.
    graph.add_edge(1, 2, key=0, highway="primary")
    graph.add_edge(2, 1, key=0, highway="primary")
    graph.add_edge(2, 3, key=0, highway="primary")
    graph.add_edge(3, 2, key=0, highway="primary")
    graph.add_edge(2, 4, key=0, highway="residential")
    graph.add_edge(4, 2, key=0, highway="residential")
    return graph


def test_degree_metrics_reflect_the_input() -> None:
    metrics = analyze_topology(_graph())["metrics"]
    # Degrees are 2, 6, 2, 2 (in plus out), so the mean total degree is 3.0.
    assert metrics["node_count"]["value"] == 4
    assert metrics["max_in_degree"]["value"] == 3
    assert metrics["max_out_degree"]["value"] == 3
    assert metrics["mean_total_degree"]["value"] == 3.0


def test_junction_candidates_use_distinct_neighbours_not_raw_degree() -> None:
    payload = analyze_topology(_graph())
    # Node 2 has six directed edges but only three distinct neighbours.
    assert payload["metrics"]["junction_candidate_count"]["value"] == 1
    assert payload["junction_candidate_ids"] == ["2"]
    assert JUNCTION_CANDIDATE_MIN_NEIGHBOURS == 3


def test_junction_metric_carries_its_caveat() -> None:
    metric = analyze_topology(_graph())["metrics"]["junction_candidate_count"]
    assert metric["status"] == "WARNING"
    assert "not a verified physical intersection" in metric["note"]
    assert metric["parameters"]["min_distinct_neighbours"] == 3


def test_dead_ends_are_identified_with_a_boundary_caveat() -> None:
    payload = analyze_topology(_graph())
    # Only node 2 has more than one distinct neighbour; 1, 3 and 4 are dead ends.
    assert payload["metrics"]["dead_end_node_count"]["value"] == 3
    assert payload["dead_end_node_ids"] == ["1", "3", "4"]
    assert any("boundary artefacts" in warning for warning in payload["warnings"])


def test_degree_distribution_is_reported() -> None:
    distribution = analyze_topology(_graph())["degree_distribution"]
    assert distribution == {2: 3, 6: 1}


def test_self_loops_are_detected_but_not_fatal() -> None:
    graph = _graph()
    graph.add_edge(3, 3, key=0, highway="primary")
    payload = analyze_topology(graph)
    assert payload["metrics"]["self_loop_node_count"]["value"] == 1
    assert payload["self_loop_node_ids"] == ["3"]


def test_parallel_edge_pairs_are_counted() -> None:
    graph = _graph()
    graph.add_edge(1, 2, key=1, highway="primary")
    assert analyze_topology(graph)["metrics"]["parallel_edge_pair_count"]["value"] == 1


def test_single_approach_nodes_are_counted_separately() -> None:
    metrics = analyze_topology(_graph())["metrics"]
    # Node 4 has an in-edge and an out-edge, so it is not single-approach.
    assert metrics["single_approach_node_count"]["value"] == 0

    graph = _graph()
    graph.remove_edge(4, 2, key=0)
    graph.remove_edge(3, 2, key=0)
    assert analyze_topology(graph)["metrics"]["single_approach_node_count"]["value"] >= 1


def test_candidate_lists_are_bounded() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    # A ring where every node also connects to its next two neighbours, so all
    # 60 nodes have three distinct neighbours and are candidates.
    for index in range(60):
        graph.add_node(index, x=85.3, y=27.7)
    for index in range(60):
        for offset in (1, 2, 3):
            graph.add_edge(index, (index + offset) % 60, key=0, highway="primary")
    payload = analyze_topology(graph)
    assert payload["metrics"]["junction_candidate_count"]["value"] == 60
    assert payload["junction_candidate_ids_truncated"] is True
    assert len(payload["junction_candidate_ids"]) == 50


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_topology(nx.DiGraph())
