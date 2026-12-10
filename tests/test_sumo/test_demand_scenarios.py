"""Tests for M6 seeded demand scenarios + net policy audit. Real-binary test skips without SUMO."""

from pathlib import Path

import pytest

from traffic_twin.sumo.demand import write_routes
from traffic_twin.sumo.demand_scenarios import (
    DemandScenarioError,
    audit_converted_net,
    generate_scenario,
)
from traffic_twin.sumo.netconvert import find_netconvert, run_netconvert
from traffic_twin.sumo.runner import ingest_tripinfo
from traffic_twin.sumo.simulation_config import SimulationConfig
from traffic_twin.sumo.smoke import find_sumo_executable, passenger_adjacency, run_sumo_timed

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"

MINI_NET = """<?xml version="1.0" encoding="UTF-8"?>
<net version="1.20">
  <edge id="a" from="n1" to="n2" type="highway.residential"><lane id="a_0" index="0" speed="8.33" length="100"/></edge>
  <edge id="b" from="n2" to="n3" type="highway.residential"><lane id="b_0" index="0" speed="8.33" length="100"/><lane id="b_1" index="1" speed="8.33" length="100"/></edge>
  <edge id="c" from="n3" to="n4" type="highway.primary"><lane id="c_0" index="0" speed="13.89" length="100"/></edge>
  <edge id="d" from="n4" to="n5" type="highway.primary"><lane id="d_0" index="0" speed="13.89" length="100"/></edge>
  <edge id="ped" from="n5" to="n6" type="highway.service"><lane id="ped_0" index="0" allow="pedestrian bicycle" speed="5.0" length="50"/></edge>
  <connection from="a" to="b" fromLane="0" toLane="0"/>
  <connection from="b" to="c" fromLane="0" toLane="0"/>
  <connection from="c" to="d" fromLane="0" toLane="0"/>
  <connection from="d" to="ped" fromLane="0" toLane="0"/>
  <junction id="j1" type="priority" x="0" y="0"/>
  <tlLogic id="tl1" type="static" programID="0"/>
</net>
"""


def _write_mini(tmp_path) -> Path:
    net = tmp_path / "mini.net.xml"
    net.write_text(MINI_NET, encoding="utf-8")
    return net


def _sumo_or_none():
    try:
        return find_sumo_executable()
    except Exception:
        return None


SUMO = _sumo_or_none()
NETCONVERT = find_netconvert()


def test_generate_scenario_deterministic_and_connected(tmp_path):
    net = _write_mini(tmp_path)
    first = generate_scenario(net, n_vehicles=8, seed=42, end=1000.0,
                              min_path_edges=2, max_path_edges=4)
    second = generate_scenario(net, n_vehicles=8, seed=42, end=1000.0,
                               min_path_edges=2, max_path_edges=4)
    assert first.as_dict()["routes"] == second.as_dict()["routes"]
    assert first.labels["observed"] is False
    assert first.counts()["route_count"] == 8
    assert sum(first.counts()["vclass_counts"].values()) == 8

    adjacency = passenger_adjacency(net)
    allowed_ids = set(adjacency)
    for route in first.routes:
        assert len(route.edges) >= 2
        assert all(edge in allowed_ids for edge in route.edges)
        for prev, nxt in zip(route.edges, route.edges[1:]):
            assert nxt in adjacency[prev]
        assert 0.0 <= route.depart <= 700.0


def test_generate_scenario_seed_changes_output(tmp_path):
    net = _write_mini(tmp_path)
    a = generate_scenario(net, n_vehicles=8, seed=42, end=1000.0,
                          min_path_edges=2, max_path_edges=4)
    b = generate_scenario(net, n_vehicles=8, seed=7, end=1000.0,
                          min_path_edges=2, max_path_edges=4)
    assert a.as_dict()["routes"] != b.as_dict()["routes"]


def test_generate_scenario_rejects_bad_mix(tmp_path):
    net = _write_mini(tmp_path)
    with pytest.raises(DemandScenarioError):
        generate_scenario(net, n_vehicles=4, mix={"motorcycle": 0.5, "passenger_car": 0.5})
    with pytest.raises(DemandScenarioError):
        generate_scenario(net, n_vehicles=0)
    bad_sum = {"motorcycle": 0.4, "passenger_car": 0.2, "tempo": 0.1, "bus": 0.1, "truck": 0.1}
    with pytest.raises(DemandScenarioError):
        generate_scenario(net, n_vehicles=4, mix=bad_sum)


def test_audit_converted_net_counts(tmp_path):
    net = _write_mini(tmp_path)
    audit = audit_converted_net(net)
    assert audit["edges"] == 5
    assert audit["passenger_edges"] == 4  # ped-only edge excluded
    assert audit["junctions"] == 1
    assert audit["tl_logics"] == 1
    assert audit["connections"] == 4
    assert audit["lane_count_distribution"] == {"1": 4, "2": 1}
    assert audit["by_highway_type"]["highway.primary"]["edges"] == 2
    assert audit["by_highway_type"]["highway.service"]["passenger_edges"] == 0
    assert audit["by_highway_type"]["highway.residential"]["mean_lane_speed_mps"] == pytest.approx(8.33)


@pytest.mark.requires_sumo
@pytest.mark.skipif(SUMO is None, reason="sumo not found (install eclipse-sumo into .venv)")
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_demand_scenario_runs_on_converted_fixture(tmp_path):
    net_path = tmp_path / "mini.net.xml"
    run_netconvert(FIXTURE, net_path, lefthand=True)

    scenario = generate_scenario(
        net_path, n_vehicles=4, seed=42, begin=0.0, end=1200.0,
        scenario_id="m6_test_scenario",
        min_path_edges=2, max_path_edges=3,
    )
    routes_path = tmp_path / "demand.rou.xml"
    write_routes(scenario, routes_path, overwrite=True)

    config = SimulationConfig(
        network_path=str(net_path),
        routes_path=str(routes_path),
        begin=0.0,
        end=1200.0,
        step_length=1.0,
        seed=42,
        scenario_id="m6_test_scenario",
    )
    config_path = tmp_path / "demand.sumocfg"
    config.write_config(config_path, overwrite=True)

    timed = run_sumo_timed([str(SUMO), "-c", str(config_path)], cwd=tmp_path, timeout_s=180.0)
    assert timed["timed_out"] is False
    assert timed["returncode"] == 0, timed["stderr_tail"]
    metrics = ingest_tripinfo(tmp_path / "tripinfo.xml")
    assert metrics["vehicle_count"] == 4
