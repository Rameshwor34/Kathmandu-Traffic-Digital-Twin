"""Tests for synthetic demand scenarios."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from traffic_twin.sumo.demand import (
    SYNTHETIC,
    DemandError,
    DemandScenario,
    VehicleRoute,
    VehicleType,
    render_routes_xml,
    scenario_from_edge_sequence,
    write_routes,
)


def _types():
    return (VehicleType(id="car"), VehicleType(id="bike", vclass="motorcycle", length=2.0))


def _scenario(**overrides):
    values = dict(
        scenario_id="test_scenario",
        vehicle_types=_types(),
        routes=(
            VehicleRoute(id="veh_1", edges=("e1", "e2"), depart=0.0, vehicle_type="car"),
            VehicleRoute(id="veh_2", edges=("e1", "e3"), depart=60.0, vehicle_type="bike"),
        ),
    )
    values.update(overrides)
    return DemandScenario(**values)


def test_a_scenario_cannot_claim_to_be_observed() -> None:
    with pytest.raises(DemandError, match="no observed traffic demand"):
        _scenario(observed=True)


def test_a_scenario_labels_itself_synthetic() -> None:
    labels = _scenario().labels
    assert labels["source"] == SYNTHETIC
    assert labels["observed"] is False
    assert "not a measurement" in labels["note"].lower()


def test_a_route_needs_two_edges() -> None:
    with pytest.raises(DemandError, match="two edges"):
        VehicleRoute(id="v", edges=("e1",), depart=0.0)


def test_a_route_needs_a_non_negative_departure() -> None:
    with pytest.raises(DemandError, match="departure"):
        VehicleRoute(id="v", edges=("a", "b"), depart=-1.0)


def test_duplicate_route_ids_are_refused() -> None:
    route = VehicleRoute(id="v", edges=("a", "b"), depart=0.0)
    with pytest.raises(DemandError, match="duplicate route ids"):
        _scenario(vehicle_types=(VehicleType(id="car"),), routes=(route, route))


def test_an_undeclared_vehicle_type_is_refused() -> None:
    with pytest.raises(DemandError, match="undeclared vehicle type"):
        _scenario(
            vehicle_types=(VehicleType(id="car"),),
            routes=(VehicleRoute(id="v", edges=("a", "b"), depart=0.0, vehicle_type="truck"),),
        )


def test_a_departure_outside_the_window_is_refused() -> None:
    with pytest.raises(DemandError, match="outside the scenario window"):
        _scenario(
            begin=0.0,
            end=100.0,
            routes=(VehicleRoute(id="v", edges=("a", "b"), depart=500.0, vehicle_type="car"),),
        )


def test_an_empty_window_is_refused() -> None:
    with pytest.raises(DemandError, match="after begin"):
        _scenario(begin=100.0, end=100.0)


def test_an_unsupported_vclass_is_refused() -> None:
    with pytest.raises(DemandError, match="vclass"):
        VehicleType(id="x", vclass="hovercraft")


def test_routes_are_rendered_deterministically_in_departure_order() -> None:
    scenario = _scenario()
    first = render_routes_xml(scenario)
    assert first == render_routes_xml(scenario)
    root = ET.fromstring(first)
    departures = [float(vehicle.get("depart")) for vehicle in root.findall("vehicle")]
    assert departures == sorted(departures)
    assert len(root.findall("vType")) == 2


def test_rendered_routes_reference_the_declared_types() -> None:
    root = ET.fromstring(render_routes_xml(_scenario()))
    declared = {element.get("id") for element in root.findall("vType")}
    for vehicle in root.findall("vehicle"):
        assert vehicle.get("type") in declared


def test_write_creates_a_route_file(tmp_path) -> None:
    path = write_routes(_scenario(), tmp_path / "routes.rou.xml")
    assert path.is_file()
    assert ET.fromstring(path.read_text(encoding="utf-8")).tag == "routes"


def test_scenario_counts_report_vclass_mix() -> None:
    counts = _scenario().counts()
    assert counts["route_count"] == 2
    assert counts["vclass_counts"] == {"bike": 1, "car": 1}


def test_unknown_edges_are_detected_against_a_network() -> None:
    from traffic_twin.sumo.network_schema import SumoLane, SumoEdge, SumoNetwork, SumoNode

    network = SumoNetwork(
        nodes=(SumoNode(id="j1", x=0.0, y=0.0), SumoNode(id="j2", x=1.0, y=1.0)),
        edges=(SumoEdge(id="e1", from_node="j1", to_node="j2", lanes=(SumoLane(0, 10.0, 1.0),)),),
    )
    assert _scenario().unknown_edges(network) == ["e2", "e3"]


def test_helper_builds_one_vehicle_per_path() -> None:
    scenario = scenario_from_edge_sequence(
        scenario_id="from_paths", paths=(("e1", "e2"), ("e1", "e3"))
    )
    assert len(scenario.routes) == 2
    assert scenario.routes[0].id == "veh_0000"
    assert scenario.provenance["source"] == SYNTHETIC
