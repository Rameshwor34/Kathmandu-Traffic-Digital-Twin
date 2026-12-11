"""Tests for the live TraCI -> protocol source adapter (M9)."""

from pathlib import Path

import pytest

from traffic_twin.protocol.live_source import live_payloads
from traffic_twin.protocol.messages import net_coords_to_epsg32645
from traffic_twin.sumo.demand import write_routes
from traffic_twin.sumo.demand_scenarios import generate_scenario
from traffic_twin.sumo.netconvert import find_netconvert, parse_net_summary, run_netconvert
from traffic_twin.sumo.smoke import find_sumo_executable
from traffic_twin.sumo.traci_runner import traci_available

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


def _sumo_or_none():
    try:
        return find_sumo_executable()
    except Exception:
        return None


SUMO = _sumo_or_none()
NETCONVERT = find_netconvert()
TRACI = traci_available()


@pytest.mark.requires_sumo
@pytest.mark.skipif(SUMO is None, reason="sumo not found (install eclipse-sumo into .venv)")
@pytest.mark.skipif(not TRACI, reason="traci not importable (install eclipse-sumo into .venv)")
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_live_payloads_stream_from_traci(tmp_path):
    net_path = tmp_path / "mini.net.xml"
    run_netconvert(FIXTURE, net_path, lefthand=True)
    offset = parse_net_summary(net_path)["net_offset_xy"]
    assert offset is not None

    scenario = generate_scenario(
        net_path, n_vehicles=4, seed=42, begin=0.0, end=1200.0,
        scenario_id="m9_live_test",
        min_path_edges=2, max_path_edges=3,
    )
    routes_path = tmp_path / "demand.rou.xml"
    write_routes(scenario, routes_path, overwrite=True)

    stats: dict = {}
    payloads = list(live_payloads(
        sumo_executable=SUMO,
        network_path=net_path,
        routes_path=routes_path,
        net_offset_xy=offset,
        tripinfo_path=tmp_path / "live_tripinfo.xml",
        begin=0.0,
        end=1200.0,
        step_length=1.0,
        seed=42,
        frame_stride_steps=10,
        stats=stats,
    ))

    assert payloads, "live source produced no frames"
    assert all(p["type"] == "frame" for p in payloads)
    assert stats["arrived_count"] == 4
    assert stats["returncode"] == 0
    nonempty = [p for p in payloads if p["vehicles"]]
    assert nonempty, "no live frame ever contained a vehicle"
    first_vehicle = nonempty[0]["vehicles"][0]
    # Wire coordinates must be EPSG:32645 (offset-corrected), i.e. in the
    # Kathmandu UTM45 numeric range for this fixture, not raw net coords.
    easting, northing = net_coords_to_epsg32645(0.0, 0.0, offset)
    assert first_vehicle["easting_m"] == pytest.approx(easting, abs=2000.0)
    assert first_vehicle["northing_m"] == pytest.approx(northing, abs=2000.0)
    assert first_vehicle["type_id"] in {
        t.id for t in scenario.vehicle_types
    }
    times = [p["t_sim_s"] for p in payloads]
    assert times == sorted(times)
