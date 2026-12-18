"""Tests for the routable-trip smoke run (S5). All demand is synthetic."""

from __future__ import annotations

from pathlib import Path

import pytest

from traffic_twin.sumo.net_audit import Edge, Junction, SumoNet, parse_sumo_net
from traffic_twin.sumo.net_smoke import (
    NetSmokeError,
    generate_trips,
    parse_statistics,
    render_trips_xml,
    run_smoke,
    teleport_locations,
)
from traffic_twin.sumo.netconvert import find_netconvert, run_netconvert

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"
CLASSES = ("passenger", "motorcycle", "bus", "truck")
CORE = {name: ["a", "b", "c"] for name in CLASSES}


def test_trips_are_reproducible_sorted_and_never_degenerate():
    first = generate_trips(CORE, n_trips=200, seed=7, depart_window_s=100)
    assert first == generate_trips(CORE, n_trips=200, seed=7, depart_window_s=100)
    assert first != generate_trips(CORE, n_trips=200, seed=8, depart_window_s=100)
    assert [t.depart for t in first] == sorted(t.depart for t in first)
    assert all(t.from_edge != t.to_edge for t in first)
    assert all(0 <= t.depart <= 100 for t in first)


def test_trips_stay_inside_the_component_of_their_own_class():
    core = {**CORE, "bus": ["x", "y"]}
    trips = generate_trips(core, n_trips=300, seed=1, depart_window_s=100)
    buses = [t for t in trips if t.vehicle_type == "bus"]
    assert buses and all({t.from_edge, t.to_edge} == {"x", "y"} for t in buses)
    assert all(t.from_edge in "abc" for t in trips if t.vehicle_type != "bus")


def test_a_class_without_a_component_is_refused():
    with pytest.raises(NetSmokeError, match="bus"):
        generate_trips({**CORE, "bus": []}, n_trips=1, seed=1, depart_window_s=10)


def test_trip_file_is_labelled_synthetic():
    trips = generate_trips(CORE, n_trips=3, seed=1, depart_window_s=10)
    text = render_trips_xml(trips)
    assert "SYNTHETIC" in text and text.count("<trip ") == 3


def test_statistics_parsing(tmp_path):
    path = tmp_path / "s.xml"
    path.write_text(
        '<statistics><vehicles loaded="10" inserted="9" running="2" waiting="1"/>'
        '<teleports total="3" jam="1" yield="2" wrongLane="0"/>'
        '<safety collisions="0" emergencyStops="0"/></statistics>',
        encoding="utf-8",
    )
    stats = parse_statistics(path)
    assert stats["vehicles"]["finished"] == 7
    assert stats["teleports"]["total"] == 3
    path.write_text("<statistics/>", encoding="utf-8")
    with pytest.raises(NetSmokeError, match="vehicles"):
        parse_statistics(path)


def test_teleports_are_located_at_junctions_and_signals(tmp_path):
    net = SumoNet(
        junctions={
            "S_1": Junction("S_1", "traffic_light", 0.0, 0.0),
            "P": Junction("P", "priority", 30.0, 40.0),
            "Q": Junction("Q", "priority", 900.0, 0.0),
        },
        edges={
            "-12#3": Edge("-12#3", "Q", "P", "t", ()),
            "7": Edge("7", "P", "Q", "t", ()),
        },
    )
    log = tmp_path / "err.log"
    line = "Warning: Teleporting vehicle 'v'; waited too long (yield), lane='{}', time=1.00.\n"
    log.write_text(
        "".join(line.format(x) for x in (":S_1_2_0", ":S_1_11_1", "-12#3_0", "7_0", "gone_0"))
        + "Warning: Vehicle 'v' ends teleporting on edge '7', time=1.00.\n",
        encoding="utf-8",
    )
    report = teleport_locations(log, net)
    assert (report["located"], report["unlocated"], report["near_a_signal"]) == (4, 1, 3)
    assert report["top_junctions"][0]["junction"] == "S_1"
    assert report["top_junctions"][0]["teleports"] == 2
    by_id = {row["junction"]: row for row in report["top_junctions"]}
    assert by_id["P"]["distance_to_signal_m"] == 50.0


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
def test_real_sumo_run_on_the_fixture_net(tmp_path):
    net_path = tmp_path / "mini.net.xml"
    run_netconvert(FIXTURE, net_path)
    net = parse_sumo_net(net_path)
    report = run_smoke(net_path, net, tmp_path / "run", n_trips=10, depart_window_s=60, end_s=900)
    assert report["status"] == "COMPLETED", report
    assert report["vehicles"]["inserted"] == 10
    assert report["vehicles"]["finished"] == 10
