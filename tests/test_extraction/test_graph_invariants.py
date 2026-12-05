"""Tests for extracted-graph structural invariants."""

from __future__ import annotations

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.extraction.graph import (
    GraphInvariantError,
    assert_graph_invariants,
    parallel_edge_pairs,
)


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.30, y=27.70)
    graph.add_node(2, x=85.31, y=27.71)
    graph.add_node(3, x=85.32, y=27.72)
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=100,
        length=120.0,
        geometry=LineString([(85.30, 27.70), (85.31, 27.71)]),
    )
    graph.add_edge(2, 3, key=0, osmid=101, length=90.0)
    return graph


def test_valid_graph_passes_and_reports_measured_shape() -> None:
    report = assert_graph_invariants(_graph())
    assert report.node_count == 3
    assert report.edge_count == 2
    assert report.edges_with_geometry == 1
    assert report.edges_without_geometry == 1
    assert report.crs == "epsg:4326"
    assert report.weak_component_count == 1
    assert report.largest_weak_component_nodes == 3


def test_report_dict_is_json_ready() -> None:
    payload = assert_graph_invariants(_graph()).as_dict()
    assert payload["directed_edge_count"] == 2
    assert payload["edges_with_geometry"] == 1
    assert isinstance(payload["warnings"], list)


def test_undirected_graph_is_rejected() -> None:
    graph = nx.MultiGraph()
    graph.add_edge(1, 2)
    with pytest.raises(GraphInvariantError, match="must be directed"):
        assert_graph_invariants(graph)


def test_simple_digraph_without_parallel_support_is_rejected() -> None:
    graph = nx.DiGraph()
    graph.add_edge(1, 2)
    with pytest.raises(GraphInvariantError, match="must preserve parallel edges"):
        assert_graph_invariants(graph)


def test_empty_graph_is_rejected() -> None:
    with pytest.raises(GraphInvariantError, match="is empty"):
        assert_graph_invariants(nx.MultiDiGraph())


def test_missing_coordinate_is_rejected() -> None:
    graph = _graph()
    del graph.nodes[2]["y"]
    with pytest.raises(GraphInvariantError, match="missing the y coordinate"):
        assert_graph_invariants(graph)


def test_non_numeric_coordinate_is_rejected() -> None:
    graph = _graph()
    graph.nodes[2]["x"] = "east"
    with pytest.raises(GraphInvariantError, match="non-numeric x coordinate"):
        assert_graph_invariants(graph)


def test_non_finite_coordinate_is_rejected() -> None:
    graph = _graph()
    graph.nodes[2]["x"] = float("inf")
    with pytest.raises(GraphInvariantError, match="non-finite x coordinate"):
        assert_graph_invariants(graph)


def test_geometry_that_does_not_join_its_nodes_is_rejected() -> None:
    graph = _graph()
    graph[1][2][0]["geometry"] = LineString([(0, 0), (85.31, 27.71)])
    with pytest.raises(GraphInvariantError, match="does not join its endpoint"):
        assert_graph_invariants(graph)


def test_geometry_may_be_supplied_as_wkt() -> None:
    graph = _graph()
    graph[1][2][0]["geometry"] = "LINESTRING (85.3 27.7, 85.31 27.71)"
    assert assert_graph_invariants(graph).edges_with_geometry == 1


def test_malformed_wkt_is_rejected() -> None:
    graph = _graph()
    graph[1][2][0]["geometry"] = "not a geometry"
    with pytest.raises(GraphInvariantError, match="not valid WKT"):
        assert_graph_invariants(graph)


def test_unsupported_geometry_type_is_rejected() -> None:
    graph = _graph()
    graph[1][2][0]["geometry"] = 42
    with pytest.raises(GraphInvariantError, match="shapely geometry or WKT"):
        assert_graph_invariants(graph)


def test_empty_geometry_is_rejected() -> None:
    graph = _graph()
    graph[1][2][0]["geometry"] = LineString()
    with pytest.raises(GraphInvariantError, match="empty geometry"):
        assert_graph_invariants(graph)


def test_missing_crs_is_rejected_when_one_is_expected() -> None:
    graph = _graph()
    del graph.graph["crs"]
    with pytest.raises(GraphInvariantError, match="missing a CRS"):
        assert_graph_invariants(graph, expected_crs=("epsg:4326",))


def test_unexpected_crs_is_rejected() -> None:
    graph = _graph()
    graph.graph["crs"] = "epsg:32645"
    with pytest.raises(GraphInvariantError, match="is not one of the expected"):
        assert_graph_invariants(graph, expected_crs=("epsg:4326",))


def test_matching_crs_is_accepted_case_insensitively() -> None:
    assert assert_graph_invariants(_graph(), expected_crs=("EPSG:4326",)).crs == "epsg:4326"


def test_self_loops_are_counted_and_warned_about() -> None:
    graph = _graph()
    graph.add_edge(2, 2, key=0, osmid=102, length=5.0)
    report = assert_graph_invariants(graph)
    assert report.self_loop_count == 1
    assert any("self-loop" in warning for warning in report.warnings)


def test_parallel_edges_are_counted_without_being_merged() -> None:
    graph = _graph()
    graph.add_edge(1, 2, key=1, osmid=103, length=140.0)
    assert parallel_edge_pairs(graph) == 1
    report = assert_graph_invariants(graph)
    assert report.edge_count == 3
    assert report.parallel_edge_pair_count == 1


def test_disconnected_components_are_reported_not_rejected() -> None:
    graph = _graph()
    graph.add_node(9, x=85.40, y=27.80)
    graph.add_node(10, x=85.41, y=27.81)
    graph.add_edge(9, 10, key=0, osmid=200, length=30.0)
    report = assert_graph_invariants(graph)
    assert report.weak_component_count == 2
    assert any("components" in warning for warning in report.warnings)


def test_report_rejects_inconsistent_edge_counts() -> None:
    from traffic_twin.extraction.graph import GraphInvariantReport

    with pytest.raises(GraphInvariantError, match="must sum to the edge count"):
        GraphInvariantReport(
            node_count=1,
            edge_count=2,
            self_loop_count=0,
            parallel_edge_pair_count=0,
            edges_with_geometry=1,
            edges_without_geometry=0,
            weak_component_count=1,
            largest_weak_component_nodes=1,
        )
