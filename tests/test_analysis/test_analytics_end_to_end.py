"""End-to-end analytics validation over a serialized synthetic graph.

The graph is written to GraphML and read back before analysis, so the tests
exercise the same path a real run would take: a reloaded artifact, not an
in-memory object built by the analysis code.
"""

from __future__ import annotations

import json

import networkx as nx
import osmnx as ox
import pytest
from shapely.geometry import LineString, Polygon

from traffic_twin.analysis.reporting import (
    ANALYTICS_LIMITATIONS,
    build_analytics_report,
    dumps,
    render_markdown,
    report_identity,
    write_analytics_report,
)

FIXED_TIME = "2026-12-05T00:00:00.000000Z"


def _synthetic_graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700, highway="traffic_signals")
    graph.add_node(2, x=85.301, y=27.700)
    graph.add_node(3, x=85.302, y=27.700)
    graph.add_node(4, x=85.303, y=27.700)

    graph.add_edge(
        1, 2, key=0, osmid=10, highway="primary", length=99.0, oneway=True,
        **{
            "geometry": LineString([(85.300, 27.700), (85.301, 27.700)]),
            "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
            "traffic_twin_effective_access_status": "unspecified",
            "traffic_twin_routing_access_status": "default_rules_required",
            "traffic_twin_vehicle_specific_access_json": "{}",
            "traffic_twin_conditional_access_json": "{}",
        },
    )
    graph.add_edge(
        2, 1, key=0, osmid=10, highway="primary", length=99.0, oneway=False,
        **{
            "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
            "traffic_twin_effective_access_status": "unspecified",
            "traffic_twin_routing_access_status": "default_rules_required",
            "traffic_twin_vehicle_specific_access_json": "{}",
            "traffic_twin_conditional_access_json": "{}",
        },
    )
    graph.add_edge(
        2, 3, key=0, osmid=11, highway="residential", length=99.0,
        **{
            "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
            "traffic_twin_effective_access_status": "restricted",
            "traffic_twin_routing_access_status": "restricted_access",
            "traffic_twin_vehicle_specific_access_json": json.dumps(
                {"motorcar": {"value": "no", "status": "restricted"}}
            ),
            "traffic_twin_conditional_access_json": "{}",
        },
    )
    graph.add_edge(
        3, 4, key=0, osmid=12, highway="service", length=99.0,
        **{
            "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
            "traffic_twin_effective_access_status": "allowed",
            "traffic_twin_routing_access_status": "explicitly_allowed",
            "traffic_twin_vehicle_specific_access_json": "{}",
            "traffic_twin_conditional_access_json": "{}",
        },
    )
    return graph


@pytest.fixture()
def reloaded(tmp_path):
    path = tmp_path / "graph.graphml"
    ox.save_graphml(_synthetic_graph(), filepath=path)
    return ox.load_graphml(path)


def test_all_sections_run_on_a_reloaded_graph(reloaded) -> None:
    report = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    expected = {
        "connectivity", "topology", "classification", "directionality",
        "vulnerability", "centrality", "control_nodes", "access_metadata",
    }
    assert expected <= set(report["sections"])
    for name in expected:
        assert report["sections"][name]["status"] in {
            "OK", "WARNING", "NOT_AVAILABLE"
        }


def test_connectivity_distinguishes_weak_and_strong(reloaded) -> None:
    report = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    metrics = report["sections"]["connectivity"]["metrics"]
    assert metrics["weak_component_count"]["value"] == 1
    assert metrics["strong_component_count"]["value"] > 1


def test_control_inventory_survives_the_reload(reloaded) -> None:
    report = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    metrics = report["sections"]["control_nodes"]["metrics"]
    assert metrics["traffic_signal_node_count"]["value"] == 1
    assert report["sections"]["control_nodes"]["completeness"] == "unknown"


def test_access_analytics_reports_unspecified_rather_than_allowing(reloaded) -> None:
    report = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    metrics = report["sections"]["access_metadata"]["metrics"]
    assert metrics["edges_explicitly_restricted"]["value"] == 1
    # Edges 1->2 and 2->1 are unspecified; 2->3 is restricted and 3->4 allowed.
    assert metrics["edges_with_unspecified_access"]["value"] == 2


def test_report_is_byte_identical_for_repeated_runs(reloaded) -> None:
    first = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    second = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    assert dumps(first) == dumps(second)
    assert report_identity(first) == report_identity(second)


def test_report_fingerprint_changes_when_the_graph_changes(tmp_path) -> None:
    graph = _synthetic_graph()
    first = build_analytics_report(graph, created_utc=FIXED_TIME)

    graph[2][3][0]["highway"] = "tertiary"
    second = build_analytics_report(graph, created_utc=FIXED_TIME)
    assert report_identity(first)["graph_fingerprint"] != report_identity(second)[
        "graph_fingerprint"
    ]


def test_boundary_containment_appears_only_when_a_boundary_is_supplied(reloaded) -> None:
    without = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    assert "spatial" not in without["sections"]

    boundary = Polygon(
        [(85.299, 27.699), (85.302, 27.699), (85.302, 27.701), (85.299, 27.701)]
    )
    with_boundary = build_analytics_report(
        reloaded, created_utc=FIXED_TIME, boundary=boundary
    )
    metric = with_boundary["sections"]["spatial"]["metrics"][
        "boundary_contained_node_fraction"
    ]
    assert metric["value"] == pytest.approx(0.75)


def test_written_reports_are_reproducible_on_disk(reloaded, tmp_path) -> None:
    report = build_analytics_report(reloaded, created_utc=FIXED_TIME)
    first = write_analytics_report(report, tmp_path / "a")
    second = write_analytics_report(report, tmp_path / "b")
    assert first["json"].read_bytes() == second["json"].read_bytes()
    assert first["markdown"].read_bytes() == second["markdown"].read_bytes()


def test_markdown_view_states_every_limitation(reloaded) -> None:
    markdown = render_markdown(build_analytics_report(reloaded, created_utc=FIXED_TIME))
    for limitation in ANALYTICS_LIMITATIONS:
        assert limitation in markdown


def test_analysis_does_not_mutate_the_reloaded_graph(reloaded) -> None:
    before_nodes = sorted(reloaded.nodes)
    before_edges = sorted((str(u), str(v), str(k)) for u, v, k in reloaded.edges(keys=True))
    build_analytics_report(reloaded, created_utc=FIXED_TIME)
    assert sorted(reloaded.nodes) == before_nodes
    assert sorted((str(u), str(v), str(k)) for u, v, k in reloaded.edges(keys=True)) == before_edges


def test_metrics_never_claim_to_measure_traffic(reloaded) -> None:
    payload = dumps(build_analytics_report(reloaded, created_utc=FIXED_TIME)).lower()
    for forbidden in ("vehicles per hour", "congestion level", "observed travel time"):
        assert forbidden not in payload
