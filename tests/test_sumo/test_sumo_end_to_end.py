"""End-to-end validation of the OSM-graph to SUMO-network conversion pipeline.

The graph is synthetic and the runtime simulation is NOT_RUN: SUMO is not installed
here, so this test exercises conversion, serialization, structural validation,
synthetic demand, configuration and the runner's guard — never a simulated result.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from traffic_twin.sumo.compatibility import STATUS_NOT_AVAILABLE, SimulatorCompatibility
from traffic_twin.sumo.demand import VehicleRoute, VehicleType, DemandScenario, write_routes
from traffic_twin.sumo.pipeline import PIPELINE_STATEMENT, convert_graph
from traffic_twin.sumo.runner import STATUS_NOT_RUN, run_simulation
from traffic_twin.sumo.simulation_config import SimulationConfig
from traffic_twin.sumo.validation import validate_network_xml
from traffic_twin.sumo.writer import write_network


@pytest.fixture()
def conversion(projected_graph):
    return convert_graph(projected_graph)


def test_every_stage_produces_something(conversion) -> None:
    summary = conversion.summary()
    assert summary["junction_count"] == 4
    assert summary["edge_count"] == 5
    assert summary["connection_count"] > 0
    assert summary["traffic_light_count"] == 1


def test_conversion_is_deterministic(projected_graph) -> None:
    first = convert_graph(projected_graph).network.as_dict()
    second = convert_graph(projected_graph).network.as_dict()
    assert first == second


def test_warnings_are_collected_from_every_stage(conversion) -> None:
    codes = set(conversion.network.warning_codes())
    assert "turn_restrictions_unsupported" in codes
    assert "signal_program_unavailable" in codes
    assert "lane_policy_default_applied" in codes


def test_provenance_separates_source_facts_from_policy(conversion) -> None:
    provenance = conversion.network.provenance
    assert provenance["source_crs"] == "epsg:32645"
    assert provenance["target_crs"] == "EPSG:32645"
    assert provenance["lane_speed_policy"]["fallback_lanes"] == 1
    assert provenance["synthetic_signal_program"] is None
    assert "validated by SUMO" in PIPELINE_STATEMENT


def test_network_serializes_validates_and_reloads(conversion, tmp_path) -> None:
    path = write_network(conversion.network, tmp_path / "net.net.xml")
    report = validate_network_xml(path)
    assert report.is_valid, [issue.as_dict() for issue in report.errors]

    root = ET.parse(path).getroot()
    assert {element.get("id") for element in root.findall("junction")} == {
        node.id for node in conversion.network.nodes
    }
    assert len(root.findall("edge")) == len(conversion.network.edges)


def test_synthetic_demand_references_converted_edges(conversion, tmp_path) -> None:
    edges = [edge.id for edge in conversion.network.edges]
    scenario = DemandScenario(
        scenario_id="e2e",
        vehicle_types=(VehicleType(id="car"),),
        routes=(
            VehicleRoute(id="v0", edges=(edges[0], edges[1]), depart=0.0, vehicle_type="car"),
            VehicleRoute(id="v1", edges=(edges[2], edges[3]), depart=120.0, vehicle_type="car"),
        ),
    )
    assert scenario.unknown_edges(conversion.network) == []
    path = write_routes(scenario, tmp_path / "routes.rou.xml")
    root = ET.parse(path).getroot()
    assert len(root.findall("vehicle")) == 2


def test_a_scenario_using_unknown_edges_is_detectable(conversion) -> None:
    scenario = DemandScenario(
        scenario_id="bad",
        vehicle_types=(VehicleType(id="car"),),
        routes=(VehicleRoute(id="v0", edges=("nope_1", "nope_2"), depart=0.0, vehicle_type="car"),),
    )
    assert scenario.unknown_edges(conversion.network) == ["nope_1", "nope_2"]


def test_the_configuration_pins_the_artifacts(conversion, tmp_path) -> None:
    net = write_network(conversion.network, tmp_path / "net.net.xml")
    scenario = DemandScenario(
        scenario_id="e2e",
        vehicle_types=(VehicleType(id="car"),),
        routes=(
            VehicleRoute(
                id="v0",
                edges=tuple(edge.id for edge in conversion.network.edges[:2]),
                depart=0.0,
                vehicle_type="car",
            ),
        ),
    )
    routes = write_routes(scenario, tmp_path / "routes.rou.xml")
    config = SimulationConfig(network_path=net, routes_path=routes, scenario_id="e2e", seed=11)
    written = config.write_config(tmp_path / "run.sumocfg")
    assert written.is_file()
    assert len(config.fingerprint()) == 64


def test_runtime_simulation_is_not_run_and_says_so(conversion, tmp_path) -> None:
    net = write_network(conversion.network, tmp_path / "net.net.xml")
    scenario = DemandScenario(
        scenario_id="e2e",
        vehicle_types=(VehicleType(id="car"),),
        routes=(
            VehicleRoute(
                id="v0",
                edges=tuple(edge.id for edge in conversion.network.edges[:2]),
                depart=0.0,
                vehicle_type="car",
            ),
        ),
    )
    routes = write_routes(scenario, tmp_path / "routes.rou.xml")
    config = SimulationConfig(network_path=net, routes_path=routes, scenario_id="e2e")
    config_path = config.write_config(tmp_path / "run.sumocfg")

    absent = SimulatorCompatibility(
        status=STATUS_NOT_AVAILABLE,
        tools=(),
        sumo_home=None,
        python_version="3.12.10",
        platform="win32",
        simulation_available=False,
        notes=("missing required SUMO tool(s): sumo, netconvert",),
    )
    result = run_simulation(config, compatibility=absent, config_path=config_path)
    assert result.status == STATUS_NOT_RUN
    assert result.metrics is None
    assert "not available" in result.reason


def test_analytic_fingerprints_change_with_the_source_graph(projected_graph) -> None:
    before = convert_graph(projected_graph).network.counts()
    projected_graph.remove_edge(3, 4, key=0)
    after = convert_graph(projected_graph).network.counts()
    assert before["edge_count"] - 1 == after["edge_count"]
