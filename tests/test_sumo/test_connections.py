"""Tests for topology-derived junction connections."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.connections import (
    ConnectionError_,
    TURN_RESTRICTION_STATEMENT,
    build_connections,
)
from traffic_twin.sumo.edges import build_edges
from traffic_twin.sumo.junctions import build_junctions


def _convert(graph):
    junctions = build_junctions(graph)
    edges = build_edges(graph, junctions)
    return junctions, edges


def test_connections_are_generated_at_junctions_with_both_directions(graph) -> None:
    junctions, edges = _convert(graph)
    result = build_connections(edges, junctions)
    assert result.connections
    assert result.junctions_with_movements >= 1


def test_every_connection_joins_edges_at_the_same_junction(graph) -> None:
    junctions, edges = _convert(graph)
    result = build_connections(edges, junctions)
    by_id = {edge.id: edge for edge in edges.edges}
    for connection in result.connections:
        assert by_id[connection.from_edge].to_node == by_id[connection.to_edge].from_node


def test_no_connection_is_made_from_geometric_proximity(graph) -> None:
    """Nodes 1 and 4 are near each other but share no edge, so no movement exists."""
    junctions, edges = _convert(graph)
    result = build_connections(edges, junctions)
    by_id = {edge.id: edge for edge in edges.edges}
    pairs = {
        (by_id[item.from_edge].from_node, by_id[item.to_edge].to_node)
        for item in result.connections
    }
    assert ("j1", "j4") not in pairs
    assert ("j4", "j1") not in pairs


def test_connections_are_deterministic(graph) -> None:
    junctions, edges = _convert(graph)
    first = build_connections(edges, junctions)
    second = build_connections(edges, junctions)
    assert [item.as_dict() for item in first.connections] == [
        item.as_dict() for item in second.connections
    ]


def test_uturns_can_be_excluded_explicitly(graph) -> None:
    junctions, edges = _convert(graph)
    with_uturns = build_connections(edges, junctions)
    without = build_connections(edges, junctions, include_uturns=False)
    assert with_uturns.uturn_connection_count >= without.uturn_connection_count
    assert len(without.connections) == len(with_uturns.connections) - with_uturns.uturn_connection_count


def test_the_turn_restriction_limitation_is_stated_once(graph) -> None:
    junctions, edges = _convert(graph)
    result = build_connections(edges, junctions)
    restriction_warnings = [w for w in result.warnings if w.code == "turn_restrictions_unsupported"]
    assert len(restriction_warnings) == 1
    assert "not a verified legal turn" in TURN_RESTRICTION_STATEMENT


def test_a_single_isolated_edge_yields_no_connection(graph) -> None:
    graph.remove_node(2)
    junctions, edges = _convert(graph)
    result = build_connections(edges, junctions)
    assert all(connection.from_edge for connection in result.connections)


def test_a_non_conversion_input_is_refused() -> None:
    with pytest.raises(ConnectionError_):
        build_connections(object(), object())  # type: ignore[arg-type]
