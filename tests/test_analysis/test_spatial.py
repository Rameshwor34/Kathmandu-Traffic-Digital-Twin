"""Tests for spatial coverage and geometry analytics."""

from __future__ import annotations

import networkx as nx
import pytest
from shapely.geometry import LineString, Polygon

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.spatial import analyze_spatial


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700)
    graph.add_node(2, x=85.301, y=27.700)
    graph.add_node(3, x=85.310, y=27.710)
    graph.add_edge(
        1, 2, key=0, highway="primary",
        geometry=LineString([(85.300, 27.700), (85.301, 27.700)]),
    )
    graph.add_edge(2, 1, key=0, highway="primary")
    graph.add_edge(3, 3, key=0, highway="service")
    return graph


def test_geometry_fraction_counts_edges_with_a_geometry_attribute() -> None:
    metrics = analyze_spatial(_graph())["metrics"]
    assert metrics["geometry_edge_fraction"]["value"] == pytest.approx(1 / 3, abs=1e-9)
    assert "straight between their nodes" in metrics["geometry_edge_fraction"]["note"]


def test_extent_is_measured_in_the_projected_crs() -> None:
    payload = analyze_spatial(_graph())
    assert payload["metrics"]["spatial_extent_km_x"]["value"] > 0
    assert payload["projected_bounds_m"] is not None
    assert payload["metrics"]["spatial_extent_km_x"]["parameters"]["target_crs"] == "EPSG:32645"


def test_boundary_containment_is_unavailable_without_a_boundary() -> None:
    metric = analyze_spatial(_graph())["metrics"]["boundary_contained_node_fraction"]
    assert metric["status"] == "NOT_AVAILABLE"
    assert metric["value"] is None
    assert metric["method"] == "not_computed"


def test_boundary_containment_is_measured_when_supplied() -> None:
    boundary = Polygon(
        [(85.299, 27.699), (85.302, 27.699), (85.302, 27.701), (85.299, 27.701)]
    )
    metric = analyze_spatial(_graph(), boundary=boundary)["metrics"][
        "boundary_contained_node_fraction"
    ]
    assert metric["value"] == pytest.approx(2 / 3, abs=1e-9)


def test_missing_coordinate_makes_extent_unavailable() -> None:
    graph = _graph()
    for node in graph.nodes:
        graph.nodes[node].pop("x", None)
        graph.nodes[node].pop("y", None)
    payload = analyze_spatial(graph)
    assert payload["metrics"]["spatial_extent_km_x"]["status"] == "NOT_AVAILABLE"
    assert payload["projected_bounds_m"] is None


def test_length_concentration_is_a_fraction() -> None:
    payload = analyze_spatial(_graph())
    value = payload["metrics"]["length_concentration_top_decile"]["value"]
    assert 0.0 < value <= 1.0
    assert payload["metrics"]["length_concentration_top_decile"]["parameters"] == {
        "fraction_of_edges": 0.1
    }


def test_component_count_is_reported_separately_from_proximity() -> None:
    payload = analyze_spatial(_graph())
    # Nodes 1-2 form one component; node 3 has only a self-loop, so it is a second.
    assert payload["connected_component_count"] == 2
    assert any("proximity is not connectivity" in note for note in payload["notes"])


def test_missing_crs_is_refused() -> None:
    graph = _graph()
    del graph.graph["crs"]
    with pytest.raises(AnalysisError, match="has no CRS"):
        analyze_spatial(graph)


def test_non_multigraph_is_refused() -> None:
    with pytest.raises(AnalysisError, match="directed multigraph"):
        analyze_spatial(nx.Graph())
