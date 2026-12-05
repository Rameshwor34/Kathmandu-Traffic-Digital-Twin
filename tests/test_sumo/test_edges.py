"""Tests for road-edge conversion."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.sumo.edges import (
    PRIORITY_BY_CLASS,
    EdgeConversionError,
    build_edges,
    sumo_edge_id,
)
from traffic_twin.sumo.junctions import build_junctions


def _convert(graph, **kwargs):
    junctions = build_junctions(graph)
    return junctions, build_edges(graph, junctions, **kwargs)


def test_every_directed_edge_is_converted_once(graph) -> None:
    _, conversion = _convert(graph)
    assert len(conversion.edges) == graph.number_of_edges()


def test_parallel_edges_keep_distinct_ids(graph) -> None:
    _, conversion = _convert(graph)
    parallel = [edge for edge in conversion.edges if edge.from_node == "j2" and edge.to_node == "j3"]
    assert len(parallel) == 2
    assert len({edge.id for edge in parallel}) == 2


def test_direction_is_preserved(graph) -> None:
    _, conversion = _convert(graph)
    assert {(edge.from_node, edge.to_node) for edge in conversion.edges} >= {("j1", "j2"), ("j2", "j1")}


def test_source_osmid_and_class_are_kept(graph) -> None:
    _, conversion = _convert(graph)
    edge = conversion.by_graph_edge[("2", "3", "0")]
    assert edge.source_osmid == "102"
    assert edge.highway == "residential"
    assert edge.priority == PRIORITY_BY_CLASS["residential"]


def test_observed_lane_and_speed_tags_are_marked_observed(graph) -> None:
    _, conversion = _convert(graph)
    edge = conversion.by_graph_edge[("1", "2", "0")]
    assert len(edge.lanes) == 2
    assert edge.lanes_origin == "observed"
    assert edge.speed_origin == "observed"


def test_missing_tags_produce_defaults_with_a_warning(graph) -> None:
    _, conversion = _convert(graph)
    edge = conversion.by_graph_edge[("2", "3", "0")]
    assert edge.lanes_origin == "default"
    codes = [warning.code for warning in conversion.warnings]
    assert "lane_policy_default_applied" in codes


def test_geometry_is_measured_in_metres(graph) -> None:
    _, conversion = _convert(graph)
    edge = conversion.by_graph_edge[("1", "2", "0")]
    # ~99 m of longitude at this latitude; degrees would be ~0.001.
    assert 80.0 < edge.length < 130.0


def test_an_edge_without_geometry_uses_a_straight_shape(graph) -> None:
    _, conversion = _convert(graph)
    edge = conversion.by_graph_edge[("2", "3", "0")]
    assert len(edge.shape) == 2
    assert edge.length > 0


def test_an_edge_with_a_bad_endpoint_is_excluded(graph) -> None:
    graph.add_node(77)  # no coordinates
    graph.add_edge(2, 77, key=0, osmid=999, highway="service")
    _, conversion = _convert(graph)
    assert ("2", "77", "0") not in conversion.by_graph_edge
    assert "missing_node_reference" in {warning.code for warning in conversion.warnings}


def test_a_degenerate_geometry_is_excluded(graph) -> None:
    from shapely.geometry import LineString

    graph[3][4][0]["geometry"] = LineString([(85.302, 27.701), (85.302, 27.701)])
    _, conversion = _convert(graph)
    assert ("3", "4", "0") not in conversion.by_graph_edge
    assert "invalid_geometry" in {warning.code for warning in conversion.warnings}


def test_projected_input_is_not_reprojected(projected_graph) -> None:
    _, conversion = _convert(projected_graph)
    edge = conversion.by_graph_edge[("1", "2", "0")]
    assert edge.shape[0][0] > 1000


def test_an_empty_graph_is_refused() -> None:
    empty = nx.MultiDiGraph()
    empty.graph["crs"] = "epsg:4326"
    with pytest.raises(Exception):
        build_edges(empty, build_junctions(empty))


def test_edge_id_is_stable_and_informative() -> None:
    assert sumo_edge_id(1, 2, 0, 101) == "e101_1_2_0"
