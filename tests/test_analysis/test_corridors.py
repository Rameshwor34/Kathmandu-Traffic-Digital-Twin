"""Tests for L2 corridor candidate selection (synthetic graphs only)."""

import networkx as nx

from traffic_twin.analysis.corridors import select_corridor_candidates


def _graph() -> nx.MultiDiGraph:
    # Two triangles joined by a single bridge edge 2-3 (highest betweenness).
    graph = nx.MultiDiGraph()
    for u, v in [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3), (2, 3)]:
        graph.add_edge(u, v, length=100.0)
        graph.add_edge(v, u, length=100.0)
    return graph


def test_bridge_edge_ranks_first():
    result = select_corridor_candidates(_graph(), seed=42, top_edges=4, min_component_edges=2)
    assert result["method"]["estimated"] is False  # tiny graph: exact
    top = result["top_edges"][0]
    assert {top["u"], top["v"]} == {"2", "3"}


def test_candidates_group_connected_top_edges():
    result = select_corridor_candidates(_graph(), seed=42, top_edges=6, min_component_edges=3)
    assert result["corridors"], "expected at least one corridor candidate"
    first = result["corridors"][0]
    assert first["corridor_id"] == "L2-C001"
    assert first["edge_count"] >= 3
    assert first["total_length_m"] > 0
    assert first["directed_edge_count"] >= first["edge_count"]


def test_min_component_edges_filters_singletons():
    result = select_corridor_candidates(_graph(), seed=42, top_edges=2, min_component_edges=5)
    assert result["corridors"] == []


def test_deterministic_repeated_calls():
    graph = _graph()
    first = select_corridor_candidates(graph, seed=7, top_edges=6)
    second = select_corridor_candidates(graph, seed=7, top_edges=6)
    assert first == second
