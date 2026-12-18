"""Tests for the SUMO network audit (S5). The hand-written net is synthetic."""

from __future__ import annotations

import networkx as nx
import pytest

from traffic_twin.sumo.net_audit import (
    NetAuditError,
    attribute_origin_report,
    audit_network,
    connectivity_report,
    junction_report,
    largest_scc,
    parse_sumo_net,
    permission_allows,
    read_osm_tags,
    signal_report,
    usable_edge_graph,
)

# A - B - C is two-way; B is a signal with a one-way exit to D (a trap);
# the B-E service road admits no passenger cars.
NET = """<net lefthand="true">
  <location netOffset="-100.00,-200.00"/>
  <type id="highway.primary" speed="27.78"/>
  <type id="highway.service" speed="5.56" allow="pedestrian delivery bicycle"/>
  <edge id=":B_0" function="internal"><lane id=":B_0_0" speed="5" length="3"/></edge>
  <edge id=":B_1" function="internal">
    <lane id=":B_1_0" speed="5" length="3" allow="pedestrian"/></edge>
  <edge id="1#0" from="A" to="B" type="highway.primary">
    <lane id="1#0_0" speed="27.78" length="100"/><lane id="1#0_1" speed="27.78" length="100"/></edge>
  <edge id="-1#0" from="B" to="A" type="highway.primary"><lane id="-1#0_0" speed="27.78" length="100"/></edge>
  <edge id="1#1" from="B" to="C" type="highway.primary"><lane id="1#1_0" speed="27.78" length="200"/></edge>
  <edge id="-1#1" from="C" to="B" type="highway.primary"><lane id="-1#1_0" speed="27.78" length="200"/></edge>
  <edge id="2" from="B" to="D" type="highway.primary"><lane id="2_0" speed="8.33" length="50"/></edge>
  <edge id="3" from="B" to="E" type="highway.service">
    <lane id="3_0" speed="5.56" length="50" allow="pedestrian delivery bicycle"/></edge>
  <tlLogic id="B" type="static" programID="0" offset="0">
    <phase duration="42" state="GGGG"/><phase duration="3" state="yyyy"/></tlLogic>
  <junction id="A" type="priority" x="0" y="0"/>
  <junction id="B" type="traffic_light" x="100" y="0"/>
  <junction id="C" type="priority" x="300" y="0"/>
  <junction id="D" type="dead_end" x="100" y="50"/>
  <junction id="E" type="priority" x="100" y="-50"/>
  <junction id=":B_0_0" type="internal" x="100" y="0"/>
  <connection from="1#0" to="1#1" fromLane="0" toLane="0" via=":B_0_0" tl="B" linkIndex="0" dir="s"/>
  <connection from="1#0" to="2" fromLane="1" toLane="0" tl="B" linkIndex="1" dir="l"/>
  <connection from="1#0" to="3" fromLane="0" toLane="0" tl="B" linkIndex="2" dir="r"/>
  <connection from="-1#1" to="-1#0" fromLane="0" toLane="0" tl="B" linkIndex="3" dir="s"/>
  <connection from="-1#0" to="1#0" fromLane="0" toLane="0" dir="t"/>
  <connection from="1#1" to="-1#1" fromLane="0" toLane="0" dir="t"/>
  <connection from=":B_0" to="1#1" fromLane="0" toLane="0" dir="s"/>
</net>
"""

OSM = """<osm version="0.6">
  <node id="B" lat="27.7" lon="85.3"><tag k="highway" v="traffic_signals"/></node>
  <node id="Z" lat="27.8" lon="85.4"><tag k="highway" v="traffic_signals"/></node>
  <node id="A" lat="27.7" lon="85.2"/>
  <way id="1"><nd ref="A"/><tag k="highway" v="primary"/><tag k="name" v="Test Road"/></way>
  <way id="2"><nd ref="B"/><tag k="highway" v="primary"/><tag k="maxspeed" v="30"/></way>
  <way id="3"><nd ref="B"/><tag k="highway" v="service"/><tag k="lanes" v="1"/></way>
  <relation id="9"><tag k="type" v="restriction"/></relation>
</osm>
"""


@pytest.fixture()
def net(tmp_path):
    path = tmp_path / "t.net.xml"
    path.write_text(NET, encoding="utf-8")
    return parse_sumo_net(path)


@pytest.fixture()
def osm(tmp_path):
    path = tmp_path / "t.osm.xml"
    path.write_text(OSM, encoding="utf-8")
    return read_osm_tags(path)


@pytest.mark.parametrize(
    ("allow", "disallow", "expected"),
    [
        (None, None, True),
        ("", "", True),
        ("bus taxi", None, False),
        ("bus passenger", None, True),
        ("all", None, True),
        (None, "tram rail", True),
        (None, "tram passenger", False),
        (None, "all", False),
        ("pedestrian", "tram", False),
    ],
)
def test_permission_rule(allow, disallow, expected):
    assert permission_allows(allow, disallow, "passenger") is expected


def test_internal_elements_are_counted_separately(net):
    report = junction_report(net)
    assert (report["edges_total"], report["edges_internal"], report["edges_real"]) == (8, 2, 6)
    assert (report["junctions_total"], report["junctions_real"]) == (6, 5)
    assert report["connections_between_real_edges"] == 6
    assert report["connections_internal"] == 1
    assert report["cul_de_sac_junctions"] == 4
    assert report["real_edge_length_km"] == pytest.approx(0.7)
    assert net.lefthand is True and net.net_offset == (-100.0, -200.0)


def test_connectivity_excludes_forbidden_roads_and_finds_the_trap(net):
    report = connectivity_report(net, "passenger")
    assert report["usable_edges"] == 5  # the service road is excluded
    assert report["largest_scc"]["edges"] == 4
    assert report["edges_without_successor"] == 1  # edge 2 ends at D
    assert report["reachable_from_largest_scc"]["edges"] == 5
    assert report["can_reach_largest_scc"]["edges"] == 4
    assert report["disconnected_from_largest_scc"]["edges"] == 0
    assert report["edges_with_turnaround_only"] == 2
    assert report["largest_scc"]["share_of_usable_length"] == pytest.approx(600 / 650, abs=1e-6)


def test_the_via_lane_permission_blocks_a_connection(tmp_path):
    path = tmp_path / "via.net.xml"
    path.write_text(NET.replace('via=":B_0_0"', 'via=":B_1_0"'), encoding="utf-8")
    graph = usable_edge_graph(parse_sumo_net(path), "passenger")
    assert not graph.has_edge("1#0", "1#1")
    assert graph.has_edge("1#0", "2")


def test_a_connection_to_a_missing_lane_is_an_error(tmp_path):
    path = tmp_path / "bad.net.xml"
    path.write_text(NET.replace('to="2" fromLane="1"', 'to="2" fromLane="7"'), encoding="utf-8")
    with pytest.raises(NetAuditError, match="missing lane"):
        usable_edge_graph(parse_sumo_net(path), "passenger")


def test_largest_scc_tie_is_deterministic():
    graph = nx.DiGraph([("c", "d"), ("d", "c"), ("a", "b"), ("b", "a")])
    assert largest_scc(graph) == {"a", "b"}


def test_signals_are_matched_and_described(net, osm):
    report = signal_report(net, osm)
    assert report["matched_by_id"] == 1
    assert report["osm_signals_without_tl"] == ["Z"]
    row = report["signals"][0]
    assert row["legs"] == 3 and row["is_intersection"] is True  # E is not a car leg
    assert row["approach_edges"] == 2
    assert row["controlled_links"] == 4
    assert row["placeholder_cycle_s"] == 45.0
    assert row["approach_names"] == ["Test Road"]


def test_attribute_origin_splits_tags_from_defaults(net, osm):
    report = attribute_origin_report(net, osm)
    assert report["edges_with_osm_maxspeed"] == 1
    assert report["edges_with_osm_lanes"] == 1
    assert report["share_of_length_with_osm_maxspeed"] == pytest.approx(50 / 700, abs=1e-6)
    primary = report["by_type"]["highway.primary"]
    assert primary["typemap_default_kmh"] == 100.0 and primary["dominant_speed_kmh"] == 100.0


def test_full_report_counts_turn_restrictions(net, osm):
    report = audit_network(net, osm, vclasses=("passenger", "pedestrian"))
    assert report["turn_restrictions"]["osm_restriction_relations"] == 1
    assert report["connectivity"]["pedestrian"]["usable_edges"] == 6


def test_wrong_files_are_refused(tmp_path):
    path = tmp_path / "x.xml"
    path.write_text("<other/>", encoding="utf-8")
    with pytest.raises(NetAuditError, match="not a SUMO network"):
        parse_sumo_net(path)
    with pytest.raises(NetAuditError, match="not an OSM XML"):
        read_osm_tags(path)
    path.write_text("<net/>", encoding="utf-8")
    with pytest.raises(NetAuditError, match="no normal edges"):
        parse_sumo_net(path)
