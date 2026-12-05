"""Tests for GraphML round-trip integrity validation."""

from __future__ import annotations

import copy

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.extraction.graphml import (
    GraphmlError,
    canonical_ids,
    edge_identities,
    normalized_value,
    validate_graphml_roundtrip,
)

POLICY_ID = "kathmandu_mixed_motor_vehicle_v1"
SETTINGS = {"preserve_access_tags": ["access", "motor_vehicle"]}


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=85.30, y=27.70, highway="traffic_signals", junction="yes")
    graph.add_node(2, x=85.31, y=27.71)
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=100,
        highway="primary",
        length=120.5,
        traffic_twin_policy_id=POLICY_ID,
        access="yes",
        geometry=LineString([(85.30, 27.70), (85.31, 27.71)]),
    )
    return graph


def _reloaded(graph: nx.MultiDiGraph) -> nx.MultiDiGraph:
    return copy.deepcopy(graph)


# -- normalization -----------------------------------------------------------


def test_normalized_value_treats_string_and_list_lists_alike() -> None:
    assert normalized_value([1, 2]) == normalized_value("[1, 2]")


def test_normalized_value_preserves_list_order() -> None:
    assert normalized_value([1, 2]) != normalized_value([2, 1])


def test_normalized_value_sorts_mapping_keys() -> None:
    assert normalized_value({"b": 1, "a": 2}) == normalized_value({"a": 2, "b": 1})


def test_normalized_value_keeps_plain_strings() -> None:
    assert normalized_value("residential") == "residential"


def test_canonical_ids_rejects_collisions() -> None:
    with pytest.raises(GraphmlError, match="colliding serialized node IDs"):
        canonical_ids([1, "1"], "node IDs")


def test_edge_identities_include_the_key() -> None:
    graph = _graph()
    graph.add_edge(1, 2, key=1, osmid=101, highway="primary", length=1.0,
                   traffic_twin_policy_id=POLICY_ID)
    assert edge_identities(graph) == {("1", "2", "0"), ("1", "2", "1")}


# -- round trip --------------------------------------------------------------


def test_unchanged_round_trip_passes() -> None:
    graph = _graph()
    validate_graphml_roundtrip(graph, _reloaded(graph), SETTINGS)


def test_changed_directedness_is_rejected() -> None:
    reloaded = nx.MultiDiGraph()
    reloaded.add_node(1, x=85.3, y=27.7)
    reloaded.graph["fake_undirected"] = True
    undirected = reloaded.to_undirected()
    with pytest.raises(GraphmlError, match="did not preserve directedness"):
        validate_graphml_roundtrip(_graph(), undirected, SETTINGS)


def test_changed_node_ids_are_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded = nx.relabel_nodes(reloaded, {2: "two"})
    with pytest.raises(GraphmlError, match="changed node IDs"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_changed_signal_nodes_are_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded.nodes[1]["highway"] = "crossing"
    with pytest.raises(GraphmlError, match="changed traffic-signal node IDs"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_changed_coordinate_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded.nodes[2]["x"] = 85.315
    with pytest.raises(GraphmlError, match="changed node 2 coordinate x"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_missing_length_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    del reloaded[1][2][0]["length"]
    with pytest.raises(GraphmlError, match="missing a valid length"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_changed_length_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded[1][2][0]["length"] = 120.6
    with pytest.raises(GraphmlError, match="changed edge .* length"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_missing_required_attribute_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    del reloaded[1][2][0]["traffic_twin_policy_id"]
    with pytest.raises(GraphmlError, match="missing required attribute"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_changed_access_tag_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded[1][2][0]["access"] = "no"
    with pytest.raises(GraphmlError, match="changed edge .* attribute access"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_removed_geometry_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    del reloaded[1][2][0]["geometry"]
    with pytest.raises(GraphmlError, match="removed edge .* geometry"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_changed_geometry_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded[1][2][0]["geometry"] = LineString([(85.30, 27.70), (85.32, 27.72)])
    with pytest.raises(GraphmlError, match="changed edge .* geometry"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_geometry_is_accepted_as_wkt_after_reload() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded[1][2][0]["geometry"] = "LINESTRING (85.3 27.7, 85.31 27.71)"
    validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_malformed_node_tag_change_is_rejected() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded.nodes[1]["junction"] = "roundabout"
    with pytest.raises(GraphmlError, match="changed node 1 tag junction"):
        validate_graphml_roundtrip(graph, reloaded, SETTINGS)


def test_node_tag_changes_are_ignored_when_not_requested() -> None:
    graph = _graph()
    reloaded = _reloaded(graph)
    reloaded.nodes[1]["junction"] = "roundabout"
    validate_graphml_roundtrip(graph, reloaded, SETTINGS, node_tags=())


def test_missing_access_tag_configuration_is_rejected() -> None:
    graph = _graph()
    with pytest.raises(GraphmlError, match="list of preserved access tags"):
        validate_graphml_roundtrip(graph, _reloaded(graph), {})
