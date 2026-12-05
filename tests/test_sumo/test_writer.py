"""Tests for deterministic SUMO network serialization."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from traffic_twin.sumo.edges import build_edges
from traffic_twin.sumo.junctions import build_junctions
from traffic_twin.sumo.network_schema import (
    SumoConnection,
    SumoEdge,
    SumoLane,
    SumoNetwork,
    SumoNode,
    SumoTrafficLight,
)
from traffic_twin.sumo.writer import (
    SerializationError,
    atomic_write_text,
    render_network_xml,
    write_network,
)


def _network() -> SumoNetwork:
    nodes = (
        SumoNode(id="j1", x=300000.0, y=3060000.0, type="traffic_light"),
        SumoNode(id="j2", x=300100.0, y=3060000.0),
    )
    edges = (
        SumoEdge(
            id="e_a",
            from_node="j1",
            to_node="j2",
            lanes=(SumoLane(0, 13.888888, 100.0),),
            highway="primary",
            priority=11,
            shape=((300000.0, 3060000.0), (300100.0, 3060000.0)),
        ),
        SumoEdge(
            id="e_b",
            from_node="j2",
            to_node="j1",
            lanes=(SumoLane(0, 8.333333, 100.0),),
            shape=((300100.0, 3060000.0), (300000.0, 3060000.0)),
        ),
    )
    return SumoNetwork(
        nodes=nodes,
        edges=edges,
        connections=(SumoConnection(from_edge="e_a", to_edge="e_b"),),
        traffic_lights=(SumoTrafficLight(id="tl_j1", node_id="j1", phases=()),),
    )


def test_rendered_xml_parses_and_has_the_expected_elements() -> None:
    root = ET.fromstring(render_network_xml(_network()))
    assert root.tag == "net"
    assert root.find("location") is not None
    assert len(root.findall("edge")) == 2
    assert len(root.findall("junction")) == 2
    assert len(root.findall("connection")) == 1
    assert len(root.findall("tlLogic")) == 1


def test_edges_carry_lane_children_with_lengths() -> None:
    root = ET.fromstring(render_network_xml(_network()))
    edge = root.find("edge[@id='e_a']")
    lane = edge.find("lane")
    assert lane.get("index") == "0"
    assert float(lane.get("length")) == pytest.approx(100.0)
    assert float(lane.get("speed")) == pytest.approx(13.889, abs=1e-3)


def test_rendering_is_deterministic() -> None:
    assert render_network_xml(_network()) == render_network_xml(_network())


def test_output_is_sorted_by_id_not_insertion_order() -> None:
    network = _network()
    text = render_network_xml(network)
    assert text.index('id="e_a"') < text.index('id="e_b"')


def test_numeric_precision_is_fixed() -> None:
    text = render_network_xml(_network())
    assert "300000" in text
    assert "300000.000000" not in text


def test_write_creates_the_file(tmp_path) -> None:
    path = write_network(_network(), tmp_path / "net.net.xml")
    assert path.is_file()
    assert path.read_text(encoding="utf-8").startswith("<net")


def test_write_refuses_to_overwrite_without_permission(tmp_path) -> None:
    target = tmp_path / "net.net.xml"
    write_network(_network(), target)
    with pytest.raises(SerializationError, match="refusing to overwrite"):
        write_network(_network(), target)


def test_write_overwrites_when_asked(tmp_path) -> None:
    target = tmp_path / "net.net.xml"
    write_network(_network(), target)
    assert write_network(_network(), target, overwrite=True) == target


def test_write_leaves_no_temporary_files(tmp_path) -> None:
    write_network(_network(), tmp_path / "net.net.xml")
    assert [item.name for item in tmp_path.iterdir()] == ["net.net.xml"]


def test_a_missing_output_directory_is_refused(tmp_path) -> None:
    with pytest.raises(SerializationError, match="output directory"):
        write_network(_network(), tmp_path / "absent" / "net.net.xml")


def test_a_failed_publish_cleans_up_and_leaves_the_directory_intact(tmp_path) -> None:
    occupied = tmp_path / "value.txt"
    occupied.mkdir()
    atomic_write_text(tmp_path / "other.txt", "first\n")

    with pytest.raises(SerializationError, match="could not write"):
        atomic_write_text(occupied, "second\n", overwrite=True)

    assert occupied.is_dir()
    assert sorted(item.name for item in tmp_path.iterdir()) == ["other.txt", "value.txt"]


def test_a_converted_graph_round_trips_through_the_writer(graph) -> None:
    junctions = build_junctions(graph)
    edges = build_edges(graph, junctions)
    network = SumoNetwork(nodes=junctions.nodes, edges=edges.edges)
    root = ET.fromstring(render_network_xml(network))
    assert len(root.findall("edge")) == len(network.edges)
    assert {element.get("id") for element in root.findall("junction")} == {
        node.id for node in network.nodes
    }
