"""Tests for converted-network data contracts."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.network_schema import (
    ConversionWarning,
    SchemaError,
    SumoConnection,
    SumoEdge,
    SumoLane,
    SumoNetwork,
    SumoNode,
    SumoTrafficLight,
    sanitize_id,
)


def _lane(index=0, speed=13.89, length=100.0):
    return SumoLane(index=index, speed=speed, length=length)


def _edge(edge_id="e1", from_node="j1", to_node="j2", **overrides):
    values = dict(
        id=edge_id,
        from_node=from_node,
        to_node=to_node,
        lanes=(_lane(),),
    )
    values.update(overrides)
    return SumoEdge(**values)


def test_node_rejects_a_non_finite_coordinate() -> None:
    with pytest.raises(SchemaError, match="finite"):
        SumoNode(id="j1", x=float("nan"), y=0.0)


def test_node_rejects_an_unknown_type() -> None:
    with pytest.raises(SchemaError, match="node type"):
        SumoNode(id="j1", x=0.0, y=0.0, type="roundabout")


def test_lane_rejects_a_zero_length() -> None:
    with pytest.raises(SchemaError, match="length"):
        SumoLane(index=0, speed=10.0, length=0.0)


def test_lane_rejects_a_zero_speed() -> None:
    with pytest.raises(SchemaError, match="speed"):
        SumoLane(index=0, speed=0.0, length=10.0)


def test_edge_requires_lanes() -> None:
    with pytest.raises(SchemaError, match="at least one lane"):
        SumoEdge(id="e1", from_node="j1", to_node="j2", lanes=())


def test_edge_lane_indices_must_be_contiguous() -> None:
    with pytest.raises(SchemaError, match="0..n-1"):
        _edge(lanes=(_lane(index=1),))


def test_edge_rejects_an_unrecorded_provenance() -> None:
    with pytest.raises(SchemaError, match="lanes_origin"):
        _edge(lanes_origin="guessed")


def test_connection_rejects_negative_lanes() -> None:
    with pytest.raises(SchemaError, match="must not be negative"):
        SumoConnection(from_edge="a", to_edge="b", from_lane=-1)


def test_traffic_light_refuses_timings_that_are_not_synthetic() -> None:
    with pytest.raises(SchemaError, match="synthetic"):
        SumoTrafficLight(
            id="tl_1",
            node_id="j1",
            phases=({"duration": 30, "state": "GG"},),
            synthetic=False,
        )


def test_traffic_light_without_phases_is_allowed() -> None:
    light = SumoTrafficLight(id="tl_1", node_id="j1", phases=(), synthetic=False)
    assert light.phases == ()


def test_warning_codes_are_closed() -> None:
    with pytest.raises(SchemaError, match="unknown warning code"):
        ConversionWarning(code="something_new", message="x")


def test_warning_requires_a_message() -> None:
    with pytest.raises(SchemaError, match="non-empty"):
        ConversionWarning(code="missing_coordinate", message="  ")


def test_network_rejects_a_duplicate_junction() -> None:
    with pytest.raises(SchemaError, match="duplicate junction"):
        SumoNetwork(
            nodes=(SumoNode(id="j1", x=0.0, y=0.0), SumoNode(id="j1", x=1.0, y=1.0)),
            edges=(_edge(),),
        )


def test_network_rejects_a_dangling_edge_endpoint() -> None:
    with pytest.raises(SchemaError, match="unknown junction"):
        SumoNetwork(
            nodes=(SumoNode(id="j1", x=0.0, y=0.0),),
            edges=(_edge(from_node="j1", to_node="j9"),),
        )


def test_network_rejects_a_connection_to_an_unknown_edge() -> None:
    with pytest.raises(SchemaError, match="unknown to-edge"):
        SumoNetwork(
            nodes=(SumoNode(id="j1", x=0.0, y=0.0), SumoNode(id="j2", x=1.0, y=1.0)),
            edges=(_edge(),),
            connections=(SumoConnection(from_edge="e1", to_edge="nope"),),
        )


def test_network_counts_lanes_and_warnings() -> None:
    network = SumoNetwork(
        nodes=(SumoNode(id="j1", x=0.0, y=0.0), SumoNode(id="j2", x=1.0, y=1.0)),
        edges=(_edge(lanes=(_lane(0), _lane(1))),),
        warnings=(ConversionWarning(code="missing_coordinate", message="dropped"),),
    )
    assert network.counts()["lane_count"] == 2
    assert network.warning_codes() == ["missing_coordinate"]
    assert network.as_dict()["counts"]["edge_count"] == 1


def test_sanitize_replaces_unsafe_characters() -> None:
    assert sanitize_id("85.3 27/7") == "85.3_27_7"
    assert sanitize_id(101) == "101"


def test_sanitize_rejects_an_empty_identifier() -> None:
    with pytest.raises(SchemaError, match="empty"):
        sanitize_id("")
