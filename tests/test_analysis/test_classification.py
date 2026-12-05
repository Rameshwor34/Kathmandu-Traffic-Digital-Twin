"""Tests for road classification summaries and metric length measurement."""

from __future__ import annotations

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.analysis.classification import (
    MISSING_CLASS_LABEL,
    analyze_classification,
    edge_lengths_metres,
)
from traffic_twin.analysis.contracts import AnalysisError


def _graph(geometry: bool = True) -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700)
    graph.add_node(2, x=85.301, y=27.700)
    graph.add_node(3, x=85.302, y=27.700)
    data = {"geometry": LineString([(85.300, 27.700), (85.301, 27.700)])} if geometry else {}
    graph.add_edge(1, 2, key=0, osmid=10, highway="primary", length=99.0, oneway="yes", **data)
    graph.add_edge(2, 1, key=0, osmid=10, highway="primary", length=99.0, **data)
    graph.add_edge(2, 3, key=0, osmid=11, highway="residential", length=99.0)
    return graph


def test_lengths_are_measured_from_projected_geometry() -> None:
    lengths, counters = edge_lengths_metres(_graph())
    assert counters["from_geometry"] == 2
    assert counters["from_straight_segment"] == 1
    # 0.001° of longitude at this latitude is roughly 99 m.
    assert all(80 < value < 120 for value in lengths.values())


def test_lengths_do_not_use_the_source_length_attribute() -> None:
    graph = _graph()
    for _, _, _, data in graph.edges(keys=True, data=True):
        data["length"] = 5000.0
    lengths, _ = edge_lengths_metres(graph)
    assert max(lengths.values()) < 200


def test_classification_counts_edges_and_lengths_per_class() -> None:
    payload = analyze_classification(_graph())
    assert payload["edge_counts_by_class"] == {"primary": 2, "residential": 1}
    assert payload["metrics"]["road_class_count"]["value"] == 2
    total_km = payload["metrics"]["edge_length_km_total"]["value"]
    assert 0.2 < total_km < 0.5
    assert set(payload["length_km_by_class"]) == {"primary", "residential"}


def test_total_length_note_explains_double_counting() -> None:
    metric = analyze_classification(_graph())["metrics"]["edge_length_km_total"]
    assert "contributes twice" in metric["note"]
    assert metric["parameters"]["target_crs"] == "EPSG:32645"


def test_missing_highway_class_is_reported_not_dropped() -> None:
    graph = _graph()
    graph.add_edge(3, 1, key=0, osmid=12, length=1.0)
    payload = analyze_classification(graph)
    assert payload["edge_counts_by_class"][MISSING_CLASS_LABEL] == 1
    assert payload["metrics"]["edges_missing_highway_class"]["value"] == 1


def test_edges_without_geometry_are_counted_as_chords() -> None:
    payload = analyze_classification(_graph(geometry=False))
    assert payload["metrics"]["edges_without_geometry"]["value"] == 3
    assert "shorter than a curved road" in payload["metrics"]["edges_without_geometry"]["note"]


def test_coverage_is_reported_as_a_fraction() -> None:
    metrics = analyze_classification(_graph())["metrics"]
    assert metrics["edges_with_measured_length"]["value"] == 3
    assert metrics["edge_length_coverage_fraction"]["value"] == 1.0


def test_one_way_edges_are_counted_from_source_tags() -> None:
    metrics = analyze_classification(_graph())["metrics"]
    assert metrics["one_way_edge_count"]["value"] == 1


def test_oneway_values_are_preserved_per_class() -> None:
    payload = analyze_classification(_graph())
    assert payload["oneway_values_by_class"]["primary"] == {"yes": 1}


def test_missing_crs_makes_lengths_unavailable() -> None:
    graph = _graph()
    del graph.graph["crs"]
    with pytest.raises(AnalysisError, match="has no CRS"):
        analyze_classification(graph)


def test_unmeasurable_geometry_is_excluded_not_defaulted() -> None:
    graph = _graph()
    del graph.nodes[3]["x"]
    payload = analyze_classification(graph)
    assert payload["metrics"]["unmeasurable_edge_count"]["value"] == 1
    assert payload["metrics"]["edges_with_measured_length"]["value"] == 2
    assert any("could not be measured" in warning for warning in payload["warnings"])


def test_simple_graph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_classification(nx.DiGraph())
