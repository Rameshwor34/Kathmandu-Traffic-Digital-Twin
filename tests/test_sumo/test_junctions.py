"""Tests for deterministic junction mapping."""

from __future__ import annotations

import math

import networkx as nx
import pytest

from traffic_twin.sumo.junctions import (
    DEFAULT_TARGET_CRS,
    JunctionMappingError,
    build_junctions,
    sumo_junction_id,
)


def test_every_graph_node_becomes_one_junction(graph) -> None:
    mapping = build_junctions(graph)
    assert len(mapping.nodes) == graph.number_of_nodes()
    assert mapping.junction_id(1) == sumo_junction_id(1)


def test_mapping_is_deterministic(graph) -> None:
    first = build_junctions(graph)
    second = build_junctions(graph)
    assert [node.as_dict() for node in first.nodes] == [node.as_dict() for node in second.nodes]


def test_each_junction_keeps_its_source_node(graph) -> None:
    mapping = build_junctions(graph)
    assert {node.source_osm_node for node in mapping.nodes} == {"1", "2", "3", "4"}


def test_signal_nodes_are_typed_as_traffic_lights(graph) -> None:
    mapping = build_junctions(graph)
    signals = [node for node in mapping.nodes if node.type == "traffic_light"]
    assert [node.source_osm_node for node in signals] == ["1"]


def test_coordinates_are_projected_to_metres(projected_graph) -> None:
    mapping = build_junctions(projected_graph, target_crs=DEFAULT_TARGET_CRS)
    node = mapping.by_graph_node["2"]
    assert math.isclose(node.x, 300200.0, abs_tol=1e-6)
    assert math.isclose(node.y, 3060000.0, abs_tol=1e-6)


def test_geographic_coordinates_are_not_written_as_degrees(graph) -> None:
    mapping = build_junctions(graph)
    node = mapping.by_graph_node["1"]
    assert node.x > 1000, "a projected x must not stay near 85 degrees"
    assert node.y > 1000


def test_a_node_without_coordinates_is_reported_and_excluded(graph) -> None:
    graph.add_node(99)
    mapping = build_junctions(graph)
    assert len(mapping.nodes) == 4
    assert mapping.junction_id(99) is None
    assert [warning.code for warning in mapping.warnings] == ["missing_coordinate"]


def test_a_non_finite_coordinate_is_reported_and_excluded(graph) -> None:
    graph.nodes[3]["x"] = float("inf")
    mapping = build_junctions(graph)
    assert mapping.junction_id(3) is None
    assert mapping.warnings[0].code == "missing_coordinate"


def test_an_empty_graph_cannot_be_converted() -> None:
    empty = nx.MultiDiGraph()
    empty.graph["crs"] = "epsg:4326"
    with pytest.raises(JunctionMappingError, match="non-empty"):
        build_junctions(empty)


def test_a_graph_without_any_usable_coordinate_cannot_be_converted() -> None:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1)
    with pytest.raises(JunctionMappingError, match="nothing could be converted"):
        build_junctions(graph)


def test_a_plain_graph_is_refused(graph) -> None:
    with pytest.raises(JunctionMappingError, match="directed multigraph"):
        build_junctions(nx.Graph())


def test_junction_ids_are_sumo_safe() -> None:
    assert sumo_junction_id("85.3/27") == "j85.3_27"
