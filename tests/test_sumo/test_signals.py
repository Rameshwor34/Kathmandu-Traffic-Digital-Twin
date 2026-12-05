"""Tests for traffic-signal mapping."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.connections import build_connections
from traffic_twin.sumo.edges import build_edges
from traffic_twin.sumo.junctions import build_junctions
from traffic_twin.sumo.signals import (
    TIMING_STATEMENT,
    SignalMappingError,
    SignalProgram,
    build_traffic_lights,
    controlled_links_by_junction,
    signal_junctions,
)


def _convert(graph):
    junctions = build_junctions(graph)
    edges = build_edges(graph, junctions)
    connections = build_connections(edges, junctions)
    return junctions, edges, connections


def test_signal_nodes_are_discovered(graph) -> None:
    junctions, _, _ = _convert(graph)
    assert signal_junctions(junctions) == ("j1",)


def test_a_signal_without_a_program_carries_no_timings(graph) -> None:
    junctions, _, _ = _convert(graph)
    mapping = build_traffic_lights(junctions)
    light = mapping.traffic_lights[0]
    assert light.phases == ()
    assert light.synthetic is False
    assert light.program_id == "unavailable"


def test_missing_timings_are_reported_rather_than_invented(graph) -> None:
    junctions, _, _ = _convert(graph)
    mapping = build_traffic_lights(junctions)
    assert [warning.code for warning in mapping.warnings] == ["signal_program_unavailable"]
    assert "not its timings" in TIMING_STATEMENT


def test_a_supplied_program_is_labelled_synthetic(graph) -> None:
    junctions, edges, connections = _convert(graph)
    counts = controlled_links_by_junction(connections.connections, edges.edges)
    links = counts["j1"]
    program = SignalProgram(
        program_id="test_program",
        phases=({"duration": 30, "state": "G" * links}, {"duration": 3, "state": "y" * links}),
    )
    mapping = build_traffic_lights(
        junctions, program=program, connections_by_junction=counts
    )
    light = mapping.traffic_lights[0]
    assert light.synthetic is True
    assert light.program_id == "test_program"
    assert mapping.synthetic_program_count == 1
    assert "invented_signal_program" in {warning.code for warning in mapping.warnings}


def test_a_program_with_the_wrong_state_length_is_refused(graph) -> None:
    junctions, edges, connections = _convert(graph)
    counts = controlled_links_by_junction(connections.connections, edges.edges)
    links = counts["j1"]
    program = SignalProgram(
        program_id="bad",
        phases=({"duration": 30, "state": "G" * (links + 1)},),
    )
    with pytest.raises(SignalMappingError, match="does not match"):
        build_traffic_lights(junctions, program=program, connections_by_junction=counts)


def test_a_program_without_connection_counts_is_refused(graph) -> None:
    junctions, _, _ = _convert(graph)
    program = SignalProgram(program_id="p", phases=({"duration": 10, "state": "G"},))
    with pytest.raises(SignalMappingError, match="connections_by_junction"):
        build_traffic_lights(junctions, program=program)


def test_only_synthetic_programs_are_accepted() -> None:
    with pytest.raises(SignalMappingError, match="synthetic"):
        SignalProgram(program_id="p", phases=({"duration": 10, "state": "G"},), source="survey")


def test_a_program_needs_phases() -> None:
    with pytest.raises(SignalMappingError, match="at least one phase"):
        SignalProgram(program_id="p", phases=())


def test_phase_durations_must_be_positive() -> None:
    with pytest.raises(SignalMappingError, match="durations"):
        SignalProgram(program_id="p", phases=({"duration": 0, "state": "G"},))


def test_no_signal_nodes_yields_an_empty_mapping(graph) -> None:
    graph.nodes[1]["highway"] = None
    junctions = build_junctions(graph)
    mapping = build_traffic_lights(junctions)
    assert mapping.traffic_lights == ()
    assert mapping.warnings == ()
