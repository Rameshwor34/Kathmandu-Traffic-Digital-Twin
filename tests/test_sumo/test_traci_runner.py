"""Tests for M7 TraCI stepped runner. Real-binary test skips without SUMO/TraCI."""

import json
from pathlib import Path

import pytest

from traffic_twin.sumo.demand import write_routes
from traffic_twin.sumo.demand_scenarios import generate_scenario
from traffic_twin.sumo.netconvert import find_netconvert, run_netconvert
from traffic_twin.sumo.runner import ingest_tripinfo
from traffic_twin.sumo.simulation_config import SimulationConfig
from traffic_twin.sumo.smoke import find_sumo_executable, run_sumo_timed
from traffic_twin.sumo.traci_runner import (
    build_frame,
    run_traci_scenario,
    traci_available,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


def _sumo_or_none():
    try:
        return find_sumo_executable()
    except Exception:
        return None


SUMO = _sumo_or_none()
NETCONVERT = find_netconvert()
TRACI = traci_available()


def test_build_frame_sorted_and_labelled():
    frame = build_frame(12.5, [
        {"id": "veh_0001", "type": "bus", "edge": "b", "lane": 0, "x": 1.0, "y": 2.0,
         "speed": 3.0, "angle": 90.0},
        {"id": "veh_0000", "type": "motorcycle", "edge": "a", "lane": 0, "x": 4.0, "y": 5.0,
         "speed": 6.0, "angle": 0.0},
    ])
    assert frame["protocol"] == "traffic-twin-frame"
    assert frame["version"] == 0
    assert frame["t"] == 12.5
    assert [v["id"] for v in frame["vehicles"]] == ["veh_0000", "veh_0001"]


def test_traci_available_fixture_env():
    # In this repo the venv carries eclipse-sumo; if it does not, the
    # requires_sumo tests below skip instead of failing.
    assert TRACI is True or SUMO is None


@pytest.mark.requires_sumo
@pytest.mark.skipif(SUMO is None, reason="sumo not found (install eclipse-sumo into .venv)")
@pytest.mark.skipif(not TRACI, reason="traci not importable (install eclipse-sumo into .venv)")
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_traci_run_matches_batch_on_fixture(tmp_path):
    net_path = tmp_path / "mini.net.xml"
    run_netconvert(FIXTURE, net_path, lefthand=True)

    scenario = generate_scenario(
        net_path, n_vehicles=4, seed=42, begin=0.0, end=1200.0,
        scenario_id="m7_test_scenario",
        min_path_edges=2, max_path_edges=3,
    )
    routes_path = tmp_path / "demand.rou.xml"
    write_routes(scenario, routes_path, overwrite=True)

    # Batch reference run (written .sumocfg).
    config = SimulationConfig(
        network_path=str(net_path),
        routes_path=str(routes_path),
        begin=0.0,
        end=1200.0,
        step_length=1.0,
        seed=42,
        scenario_id="m7_test_scenario",
    )
    config_path = tmp_path / "batch.sumocfg"
    config.write_config(config_path, overwrite=True)
    timed = run_sumo_timed([str(SUMO), "-c", str(config_path)], cwd=tmp_path, timeout_s=180.0)
    assert timed["returncode"] == 0, timed["stderr_tail"]
    batch_metrics = ingest_tripinfo(tmp_path / "tripinfo.xml")

    # TraCI stepped run on the identical routes/config values.
    result = run_traci_scenario(
        sumo_executable=SUMO,
        network_path=net_path,
        routes_path=routes_path,
        frames_path=tmp_path / "frames.jsonl",
        tripinfo_path=tmp_path / "traci_tripinfo.xml",
        begin=0.0,
        end=1200.0,
        step_length=1.0,
        seed=42,
        frame_stride_steps=10,
    )
    assert result["returncode"] == 0
    assert result["frames_written"] > 0
    assert result["arrived_count"] == 4

    lines = Path(result["frames_path"]).read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == result["frames_written"]
    frames = [json.loads(line) for line in lines]
    assert frames[0]["protocol"] == "traffic-twin-frame"
    assert all("vehicles" in frame for frame in frames)
    assert any(frame["vehicles"] for frame in frames)
    sample_vehicle = next(v for f in frames for v in f["vehicles"])
    assert set(sample_vehicle) == {"id", "type", "edge", "lane", "x", "y", "speed", "angle"}

    traci_metrics = ingest_tripinfo(tmp_path / "traci_tripinfo.xml")
    assert traci_metrics["vehicle_count"] == batch_metrics["vehicle_count"] == 4
    assert traci_metrics["mean_travel_time"] == pytest.approx(
        batch_metrics["mean_travel_time"], abs=0.001
    )
