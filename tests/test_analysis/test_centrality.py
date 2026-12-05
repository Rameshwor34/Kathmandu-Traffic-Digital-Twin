"""Tests for centrality metrics and approximate/exact labelling."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.analysis.centrality import EXACT_BETWEENNESS_LIMIT, analyze_centrality
from traffic_twin.analysis.contracts import METHOD_ESTIMATED, METHOD_EXACT, AnalysisError


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3):
        graph.add_node(node, x=85.3, y=27.7)
    graph.add_edge(1, 2, key=0, highway="primary")
    graph.add_edge(2, 1, key=0, highway="primary")
    graph.add_edge(2, 3, key=0, highway="primary")
    graph.add_edge(3, 2, key=0, highway="primary")
    return graph


def test_small_graphs_are_computed_exactly() -> None:
    payload = analyze_centrality(_graph())
    assert payload["metrics"]["betweenness_computed_exactly"]["value"] is True
    assert payload["metrics"]["max_betweenness_centrality"]["method"] == METHOD_EXACT
    assert payload["sampling"] == {
        "exact": True,
        "sample_size": None,
        "seed": None,
        "exact_limit": EXACT_BETWEENNESS_LIMIT,
    }


def test_middle_node_has_the_highest_betweenness() -> None:
    payload = analyze_centrality(_graph())
    assert payload["top_betweenness_centrality"][0]["node_id"] == "2"


def test_degree_centrality_is_always_exact() -> None:
    metrics = analyze_centrality(_graph())["metrics"]
    assert metrics["degree_centrality_is_exact"]["value"] is True
    assert metrics["max_degree_centrality"]["method"] == METHOD_EXACT


def test_large_graphs_are_estimated_and_say_so() -> None:
    payload = analyze_centrality(_graph(), exact_betweenness_limit=1)
    metric = payload["metrics"]["max_betweenness_centrality"]
    assert metric["method"] == METHOD_ESTIMATED
    assert metric["status"] == "WARNING"
    assert metric["parameters"]["approximation"].startswith("k=")
    assert payload["sampling"]["exact"] is False
    assert payload["sampling"]["seed"] is not None
    assert any("estimated from a sample" in warning for warning in payload["warnings"])


def test_estimation_is_reproducible_with_the_same_seed() -> None:
    first = analyze_centrality(_graph(), exact_betweenness_limit=1, seed=7)
    second = analyze_centrality(_graph(), exact_betweenness_limit=1, seed=7)
    assert first["metrics"] == second["metrics"]
    assert first["top_betweenness_centrality"] == second["top_betweenness_centrality"]


def test_pagerank_uses_directed_edges() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.3, y=27.7)
    graph.add_node(2, x=85.3, y=27.7)
    graph.add_edge(1, 2, key=0)
    payload = analyze_centrality(graph)
    assert payload["top_pagerank"][0]["node_id"] == "2"
    assert payload["metrics"]["max_pagerank"]["parameters"]["alpha"] == 0.85


def test_top_lists_are_bounded_and_sorted() -> None:
    payload = analyze_centrality(_graph(), top_k=2)
    assert len(payload["top_degree_centrality"]) == 2
    scores = [entry["score"] for entry in payload["top_pagerank"]]
    assert scores == sorted(scores, reverse=True)


def test_invalid_parameters_are_rejected() -> None:
    with pytest.raises(AnalysisError, match="sample_size must be positive"):
        analyze_centrality(_graph(), sample_size=0)
    with pytest.raises(AnalysisError, match="top_k must be positive"):
        analyze_centrality(_graph(), top_k=0)
    with pytest.raises(AnalysisError, match="exact_betweenness_limit"):
        analyze_centrality(_graph(), exact_betweenness_limit=-1)


def test_graph_is_not_mutated() -> None:
    graph = _graph()
    before = sorted((u, v, k) for u, v, k in graph.edges(keys=True))
    analyze_centrality(graph)
    assert sorted((u, v, k) for u, v, k in graph.edges(keys=True)) == before


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_centrality(nx.DiGraph())
