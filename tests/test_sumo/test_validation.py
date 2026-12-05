"""Tests for structural validation of generated network XML."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.edges import build_edges
from traffic_twin.sumo.junctions import build_junctions
from traffic_twin.sumo.network_schema import SumoConnection, SumoNetwork
from traffic_twin.sumo.validation import (
    INVALID,
    STATEMENTS,
    VALID,
    NetworkValidationError,
    validate_network_xml,
)
from traffic_twin.sumo.writer import write_network

GOOD = """<net version="1.20">
    <location netOffset="0,0" convBoundary="0,0,10,0" origBoundary="0,0,10,0" projParameter="!"/>
    <edge id="e1" from="j1" to="j2" priority="1" numLanes="1" speed="10" shape="0,0 10,0">
        <lane id="e1_0" index="0" speed="10" length="10"/>
    </edge>
    <junction id="j1" type="priority" x="0" y="0" incLanes="" intLanes=""/>
    <junction id="j2" type="priority" x="10" y="0" incLanes="e1_0" intLanes=""/>
</net>
"""


def _write(tmp_path, text, name="net.net.xml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def _converted(tmp_path, graph):
    junctions = build_junctions(graph)
    edges = build_edges(graph, junctions)
    network = SumoNetwork(nodes=junctions.nodes, edges=edges.edges)
    return write_network(network, tmp_path / "net.net.xml")


def test_a_well_formed_network_is_valid(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, GOOD))
    assert report.status == VALID
    assert report.is_valid
    assert "xml_parses" in report.checks_run


def test_every_report_states_that_sumo_did_not_validate_it(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, GOOD))
    assert report.statements == STATEMENTS
    assert any("No SUMO binary has parsed this file" in item for item in report.statements)


def test_a_missing_file_is_invalid(tmp_path) -> None:
    report = validate_network_xml(tmp_path / "absent.xml")
    assert report.status == INVALID
    assert report.errors[0].code == "file_missing"


def test_malformed_xml_is_invalid(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, "<net><edge></net>"))
    assert report.status == INVALID
    assert report.errors[0].code == "xml_parse_error"


def test_an_unknown_edge_endpoint_is_reported(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, GOOD.replace('to="j2"', 'to="j9"')))
    assert report.status == INVALID
    assert "unknown_junction_reference" in {issue.code for issue in report.errors}


def test_duplicate_junction_ids_are_reported(tmp_path) -> None:
    text = GOOD.replace('<junction id="j2"', '<junction id="j1"')
    report = validate_network_xml(_write(tmp_path, text))
    assert "duplicate_id" in {issue.code for issue in report.errors}


def test_a_lane_index_gap_is_reported(tmp_path) -> None:
    text = GOOD.replace(
        '<lane id="e1_0" index="0" speed="10" length="10"/>',
        '<lane id="e1_0" index="0" speed="10" length="10"/>'
        '<lane id="e1_2" index="2" speed="10" length="10"/>',
    )
    report = validate_network_xml(_write(tmp_path, text))
    assert "lane_index_sequence" in {issue.code for issue in report.errors}


def test_a_non_positive_lane_length_is_reported(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, GOOD.replace('length="10"', 'length="0"')))
    assert "invalid_lane_length" in {issue.code for issue in report.errors}


def test_a_connection_to_an_unknown_edge_is_reported(tmp_path) -> None:
    text = GOOD.replace(
        "</net>",
        '<connection from="e1" to="missing" fromLane="0" toLane="0"/></net>',
    )
    report = validate_network_xml(_write(tmp_path, text))
    assert "unknown_edge_reference" in {issue.code for issue in report.errors}


def test_a_connection_to_a_missing_lane_is_reported(tmp_path) -> None:
    text = GOOD.replace(
        "</net>",
        '<connection from="e1" to="e1" fromLane="0" toLane="5"/></net>',
    )
    report = validate_network_xml(_write(tmp_path, text))
    assert "missing_connection_lane" in {issue.code for issue in report.errors}


def test_a_signal_without_phases_is_a_warning_not_an_error(tmp_path) -> None:
    text = GOOD.replace(
        "</net>",
        '<tlLogic id="j1" type="static" programID="unavailable" offset="0"/></net>',
    )
    report = validate_network_xml(_write(tmp_path, text))
    assert "signal_without_phases" in {issue.code for issue in report.warnings}


def test_a_phase_state_of_the_wrong_length_is_reported(tmp_path) -> None:
    text = GOOD.replace(
        "</net>",
        '<connection from="e1" to="e1" fromLane="0" toLane="0"/>'
        '<tlLogic id="j2" type="static" programID="p" offset="0">'
        '<phase duration="30" state="GG"/></tlLogic></net>',
    )
    report = validate_network_xml(_write(tmp_path, text))
    assert "phase_state_length" in {issue.code for issue in report.errors}


def test_a_converted_network_validates(tmp_path, graph) -> None:
    report = validate_network_xml(_converted(tmp_path, graph))
    assert report.is_valid, [issue.as_dict() for issue in report.errors]


def test_assert_valid_raises_with_context(tmp_path) -> None:
    report = validate_network_xml(_write(tmp_path, GOOD.replace('from="j1"', 'from="j0"')))
    with pytest.raises(NetworkValidationError, match="invalid"):
        report.assert_valid()
