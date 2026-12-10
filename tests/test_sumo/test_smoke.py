"""Tests for M5 SUMO smoke helpers. Real-binary test skips without SUMO."""

from pathlib import Path

import pytest

from traffic_twin.sumo.netconvert import find_netconvert, run_netconvert
from traffic_twin.sumo.runner import ingest_tripinfo
from traffic_twin.sumo.simulation_config import SimulationConfig
from traffic_twin.sumo.smoke import (
    SmokeError,
    build_routes_xml,
    find_edge_path,
    find_sumo_executable,
    run_sumo_timed,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"

MINI_NET = """<?xml version="1.0" encoding="UTF-8"?>
<net version="1.20">
  <edge id="a" from="n1" to="n2"><lane id="a_0" index="0" speed="10" length="100"/></edge>
  <edge id="b" from="n2" to="n3"><lane id="b_0" index="0" speed="10" length="100"/></edge>
  <edge id="c" from="n3" to="n4"><lane id="c_0" index="0" speed="10" length="100"/></edge>
  <edge id="d" from="n4" to="n5"><lane id="d_0" index="0" speed="10" length="100"/></edge>
  <connection from="a" to="b" fromLane="0" toLane="0"/>
  <connection from="b" to="c" fromLane="0" toLane="0"/>
  <connection from="c" to="d" fromLane="0" toLane="0"/>
</net>
"""


def _sumo_or_none() -> Path | None:
    try:
        return find_sumo_executable()
    except SmokeError:
        return None


SUMO = _sumo_or_none()
NETCONVERT = find_netconvert()


def test_find_edge_path_deterministic(tmp_path):
    net = tmp_path / "mini.net.xml"
    net.write_text(MINI_NET, encoding="utf-8")
    assert find_edge_path(net, path_length=3) == ["a", "b", "c"]
    assert find_edge_path(net, path_length=4) == ["a", "b", "c", "d"]


def test_find_edge_path_missing_raises(tmp_path):
    net = tmp_path / "mini.net.xml"
    net.write_text(MINI_NET, encoding="utf-8")
    with pytest.raises(SmokeError):
        find_edge_path(net, path_length=5)


def test_find_edge_path_skips_non_passenger_edges(tmp_path):
    net_text = MINI_NET.replace(
        '<edge id="a" from="n1" to="n2"><lane id="a_0" index="0" speed="10" length="100"/></edge>',
        '<edge id="a" from="n1" to="n2"><lane id="a_0" index="0" allow="pedestrian bicycle" speed="10" length="100"/></edge>',
    )
    net = tmp_path / "mini.net.xml"
    net.write_text(net_text, encoding="utf-8")
    assert find_edge_path(net, path_length=3) == ["b", "c", "d"]


def test_build_routes_xml_vehicles():
    xml = build_routes_xml(["a", "b", "c"], n_vehicles=2, depart_interval_s=3.0)
    assert xml.count("<vehicle") == 2
    assert 'edges="a b c"' in xml
    assert 'depart="0"' in xml and 'depart="3"' in xml
    with pytest.raises(SmokeError):
        build_routes_xml(["a"], n_vehicles=0)


@pytest.mark.requires_sumo
@pytest.mark.skipif(SUMO is None, reason="sumo not found (install eclipse-sumo into .venv)")
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_smoke_run_fixture_netconvert(tmp_path):
    net_path = tmp_path / "mini.net.xml"
    run_netconvert(FIXTURE, net_path, lefthand=True)

    edge_path = find_edge_path(net_path, path_length=3)
    assert len(edge_path) == 3

    routes_path = tmp_path / "smoke.rou.xml"
    routes_path.write_text(build_routes_xml(edge_path, n_vehicles=2), encoding="utf-8")
    config = SimulationConfig(
        network_path=str(net_path),
        routes_path=str(routes_path),
        begin=0.0,
        end=600.0,
        step_length=1.0,
        seed=42,
        scenario_id="m5_test_smoke",
    )
    config_path = tmp_path / "smoke.sumocfg"
    config.write_config(config_path, overwrite=True)

    timed = run_sumo_timed([str(SUMO), "-c", str(config_path)], cwd=tmp_path, timeout_s=120.0)
    assert timed["timed_out"] is False
    assert timed["returncode"] == 0, timed["stderr_tail"]
    assert timed["wall_seconds"] > 0
    # Peak working set is measured on Windows (psapi); elsewhere it stays None.
    import os

    if os.name == "nt":
        assert timed["peak_working_set_bytes"] and timed["peak_working_set_bytes"] > 0

    metrics = ingest_tripinfo(tmp_path / "tripinfo.xml")
    assert metrics["vehicle_count"] == 2
