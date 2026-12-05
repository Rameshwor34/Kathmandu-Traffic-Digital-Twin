import networkx as nx
import pytest
from shapely.geometry import LineString, box

from traffic_twin.network.qa import analyze_road_graph
from traffic_twin.network.road_policy import POLICY_ID, evaluate_road_tags


def _policy_attributes(tags):
    decision = evaluate_road_tags(tags)
    return {
        "traffic_twin_policy_id": decision["policy_id"],
        "traffic_twin_included_in_general_road_graph": str(
            decision["included_in_general_road_graph"]
        ).lower(),
        "traffic_twin_is_area_feature": str(
            decision["is_area_feature"]
        ).lower(),
        "traffic_twin_effective_access_key": (
            decision["effective_access_key"] or ""
        ),
        "traffic_twin_effective_access_value": (
            decision["effective_access_value"] or ""
        ),
        "traffic_twin_effective_access_status": decision[
            "effective_access_status"
        ],
        "traffic_twin_routing_access_status": decision[
            "routing_access_status"
        ],
        "traffic_twin_routing_scope": decision["routing_scope"],
        "traffic_twin_vehicle_specific_access_json": (
            '{"motorcar":{"status":"restricted","value":"no"}}'
            if "motorcar" in tags
            else "{}"
        ),
        "traffic_twin_conditional_access_json": (
            '{"access:conditional":"no @ (Mo-Fr 08:00-17:00)"}'
            if "access:conditional" in tags
            else "{}"
        ),
    }


def _add_edge(graph, u, v, key=0, **tags):
    tags.setdefault("highway", "residential")
    tags.setdefault("motor_vehicle", "yes")
    graph.add_edge(
        u,
        v,
        key=key,
        osmid=100 + key if isinstance(key, int) else 100,
        length=100.0,
        geometry=LineString(
            [
                (graph.nodes[u]["x"], graph.nodes[u]["y"]),
                (graph.nodes[v]["x"], graph.nodes[v]["y"]),
            ]
        ),
        **tags,
        **_policy_attributes(tags),
    )


def _graph_with_nodes(coordinates):
    graph = nx.MultiDiGraph(crs="EPSG:4326", name="synthetic")
    for node, (x, y) in coordinates.items():
        graph.add_node(node, x=x, y=y, osmid=node)
    return graph


def test_boundary_crossing_edges_are_allowed_and_reported():
    graph = _graph_with_nodes(
        {1: (-0.5, 0.5), 2: (0.5, 0.5), 3: (0.8, 0.8)}
    )
    _add_edge(graph, 1, 2)
    _add_edge(graph, 2, 3, key=1)

    report = analyze_road_graph(
        graph,
        study_area=box(0, 0, 1, 1),
        study_area_crs="EPSG:4326",
        expected_crs="EPSG:4326",
        truncate_by_edge=True,
    )

    assert report["spatial"]["status"] == "PASS"
    assert report["spatial"]["boundary_crossing_edge_count"] == 1
    assert report["spatial"]["outside_area_node_count"] == 1
    assert report["spatial"]["expected_boundary_endpoint_node_count"] == 1
    assert report["spatial"]["unexpected_outside_node_ids"] == []
    assert report["validation_status"] == "WARNING"


def test_boundary_crossings_are_reviewed_when_truncation_is_disabled():
    graph = _graph_with_nodes({1: (-0.5, 0.5), 2: (0.5, 0.5)})
    _add_edge(graph, 1, 2)

    report = analyze_road_graph(
        graph,
        study_area=box(0, 0, 1, 1),
        truncate_by_edge=False,
    )

    assert report["spatial"]["boundary_crossing_edge_count"] == 1
    assert report["spatial"]["unexpected_outside_node_ids"] == ["int:1"]
    assert any(
        issue["code"] == "boundary_crossings_with_truncation_disabled"
        for issue in report["warnings"]
    )


def test_edges_entirely_outside_study_area_are_reported_not_deleted():
    graph = _graph_with_nodes(
        {
            1: (0.2, 0.2),
            2: (0.8, 0.8),
            3: (2.0, 2.0),
            4: (3.0, 3.0),
        }
    )
    _add_edge(graph, 1, 2)
    _add_edge(graph, 3, 4, key=1)

    report = analyze_road_graph(graph, study_area=box(0, 0, 1, 1))

    assert report["spatial"]["outside_area_edge_count"] == 1
    assert report["spatial"]["outside_area_node_count"] == 2
    assert report["validation_status"] == "WARNING"
    assert len(list(graph.edges(keys=True))) == 2


def test_projected_graph_coordinates_are_transformed_for_spatial_qa():
    from pyproj import Transformer

    transformer = Transformer.from_crs(
        "EPSG:4326", "EPSG:3857", always_xy=True
    )
    first = transformer.transform(85.3, 27.7)
    second = transformer.transform(85.31, 27.7)
    graph = nx.MultiDiGraph(crs="EPSG:3857")
    graph.add_node(1, x=first[0], y=first[1])
    graph.add_node(2, x=second[0], y=second[1])
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=1,
        highway="residential",
        motor_vehicle="yes",
        length=1000.0,
        geometry=LineString([first, second]),
        **_policy_attributes(
            {"highway": "residential", "motor_vehicle": "yes"}
        ),
    )

    report = analyze_road_graph(
        graph,
        study_area=box(85.29, 27.69, 85.32, 27.71),
        study_area_crs="EPSG:4326",
        expected_crs="EPSG:3857",
    )

    assert report["spatial"]["status"] == "PASS"
    assert report["spatial"]["outside_area_edge_count"] == 0
    assert report["integrity"]["crs_status"] == "PASS"


def test_parallel_directed_edges_are_metrics_not_integrity_failures():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    _add_edge(graph, 1, 2, key=1)

    report = analyze_road_graph(graph, study_area=box(0, 0, 1, 1))

    assert report["integrity"]["parallel_endpoint_pair_count"] == 1
    assert report["integrity"]["parallel_edge_excess_count"] == 1
    assert report["integrity"]["parallel_edges_are_errors"] is False
    assert report["integrity"]["status"] == "PASS"


def test_missing_geometry_uses_a_non_mutating_endpoint_chord():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=100,
        highway="residential",
        motor_vehicle="yes",
        length=100.0,
        **_policy_attributes(
            {"highway": "residential", "motor_vehicle": "yes"}
        ),
    )

    report = analyze_road_graph(graph, study_area=box(0, 0, 1, 1))

    assert report["integrity"]["missing_geometry_count"] == 1
    assert report["spatial"]["outside_area_edge_count"] == 0
    assert "geometry" not in graph[1][2][0]
    assert report["validation_status"] == "WARNING"


def test_invalid_coordinates_and_required_attributes_fail_with_feature_ids():
    graph = _graph_with_nodes(
        {1: (float("nan"), 0.2), 2: (0.8, 0.8)}
    )
    graph.add_edge(1, 2, key=0, highway="residential", length=float("inf"))

    report = analyze_road_graph(graph)

    assert report["integrity"]["status"] == "FAIL"
    assert report["attributes"]["status"] == "FAIL"
    assert report["integrity"]["invalid_node_coordinate_count"] == 1
    assert report["integrity"]["missing_required_attribute_counts"][
        "osmid"
    ] == 1
    assert report["integrity"]["edge_length_issue_counts"][
        "non_finite_or_invalid"
    ] == 1
    codes = {issue["code"] for issue in report["errors"]}
    assert "invalid_node_coordinates" in codes
    assert "missing_required_osmid" in codes
    assert "edge_length_non_finite_or_invalid" in codes
    assert any("int:1" in issue["feature_ids"][0] for issue in report["errors"])


def test_edge_coordinates_outside_geographic_range_fail_integrity():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    graph[1][2][0]["geometry"] = LineString(
        [(0.2, 0.2), (0.8, 95.0)]
    )

    report = analyze_road_graph(graph)

    assert report["integrity"]["invalid_edge_coordinate_count"] == 1
    assert any(
        issue["code"] == "non_finite_edge_coordinates"
        for issue in report["errors"]
    )


def test_missing_or_mismatched_policy_annotations_are_not_silently_passed():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    graph[1][2][0]["traffic_twin_policy_id"] = "stale-policy"

    report = analyze_road_graph(graph)

    assert report["access_policy"]["status"] == "FAIL"
    assert report["access_policy"]["policy_id"] == POLICY_ID
    assert any(issue["code"] == "policy_id_mismatch" for issue in report["errors"])


def test_conditional_and_vehicle_specific_access_are_counted_separately():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    tags = {
        "highway": "residential",
        "motor_vehicle": "yes",
        "motorcar": "no",
        "access:conditional": "no @ (Mo-Fr 08:00-17:00)",
    }
    _add_edge(graph, 1, 2, key=0, **tags)

    report = analyze_road_graph(graph)

    assert report["attributes"]["access_tag_presence_counts"]["motorcar"] == 1
    assert (
        report["attributes"]["access_tag_presence_counts"][
            "access:conditional"
        ]
        == 1
    )
    assert report["access_policy"]["conditional_access_edge_count"] == 1
    assert report["access_policy"]["effective_access_status_counts"] == {
        "allowed": 1
    }
    assert report["access_policy"]["routing_access_status_counts"] == {
        "conditional_review": 1
    }
    assert report["access_policy"]["access_is_final_routing_authorization"] is False


def test_connectivity_metrics_distinguish_weak_and_strong_components():
    graph = _graph_with_nodes(
        {
            1: (0.2, 0.2),
            2: (0.4, 0.4),
            3: (0.6, 0.6),
            4: (0.8, 0.8),
            5: (0.9, 0.9),
        }
    )
    _add_edge(graph, 1, 2, key=0)
    _add_edge(graph, 2, 3, key=1)
    _add_edge(graph, 4, 5, key=2)

    report = analyze_road_graph(graph)

    assert report["connectivity"]["weak_components"]["count"] == 2
    assert report["connectivity"]["strong_components"]["count"] == 5
    assert report["connectivity"]["directed_source_node_count"] == 2
    assert report["connectivity"]["directed_sink_node_count"] == 2
    assert any(
        issue["code"] == "multiple_weak_components"
        for issue in report["warnings"]
    )


def test_empty_graph_and_invalid_input_have_explicit_failure_status():
    empty_report = analyze_road_graph(nx.MultiDiGraph(crs="EPSG:4326"))
    invalid_report = analyze_road_graph(object())

    assert empty_report["validation_status"] == "FAIL"
    assert any(issue["code"] == "empty_graph" for issue in empty_report["errors"])
    assert invalid_report["validation_status"] == "FAIL"
    assert invalid_report["errors"][0]["code"] == "invalid_graph_type"


def test_invalid_expected_crs_cannot_have_a_pass_crs_status():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)

    report = analyze_road_graph(graph, expected_crs="not-a-real-crs")

    assert report["integrity"]["crs_status"] == "FAIL"
    assert report["integrity"]["status"] == "FAIL"
    assert any(issue["code"] == "invalid_expected_crs" for issue in report["errors"])


def test_missing_study_area_is_reported_as_unavailable_not_complete_qa():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)

    report = analyze_road_graph(graph)

    assert report["spatial"]["status"] == "NOT_AVAILABLE"
    assert report["validation_status"] == "WARNING"
    assert any(issue["code"] == "study_area_not_provided" for issue in report["warnings"])


@pytest.mark.parametrize("duplicate", [False, True])
def test_qa_is_deterministic_for_same_graph(duplicate):
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    if duplicate:
        _add_edge(graph, 1, 2, key=1)

    assert analyze_road_graph(graph) == analyze_road_graph(graph)


def test_isolated_nodes_are_counted_and_never_removed():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8), 3: (0.5, 0.5)})
    _add_edge(graph, 1, 2)

    report = analyze_road_graph(graph)

    assert report["connectivity"]["isolated_node_count"] == 1
    assert report["connectivity"]["isolated_node_ids"] == ["int:3"]
    assert "zero distinct neighbours" in report["connectivity"][
        "isolated_node_definition"
    ]
    assert len(graph.nodes) == 3
    assert report["validation_status"] == "WARNING"


def test_self_loops_are_reported_without_removal():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2)
    _add_edge(graph, 2, 2, key=1)

    report = analyze_road_graph(graph)

    assert report["integrity"]["self_loop_count"] == 1
    assert any(issue["code"] == "self_loops" for issue in report["warnings"])
    assert len(list(graph.edges(keys=True))) == 2


def test_nodes_without_coordinates_are_separate_from_invalid_ones():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    graph.add_node(3)
    graph.add_node(4, x=float("nan"), y=0.0)
    _add_edge(graph, 1, 2)

    report = analyze_road_graph(graph)

    assert report["integrity"]["missing_node_coordinate_count"] == 1
    assert report["integrity"]["invalid_node_coordinate_count"] == 1
    codes = {issue["code"] for issue in report["errors"]}
    assert {"missing_node_coordinates", "invalid_node_coordinates"} <= codes


def test_empty_and_non_line_geometries_fail_integrity():
    from shapely.geometry import Point

    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    _add_edge(graph, 2, 1, key=1)
    graph[1][2][0]["geometry"] = LineString()
    graph[2][1][1]["geometry"] = Point(0.5, 0.5)

    report = analyze_road_graph(graph)

    assert report["integrity"]["empty_geometry_count"] == 1
    assert report["integrity"]["unsupported_geometry_type_count"] == 1
    codes = {issue["code"] for issue in report["errors"]}
    assert {
        "empty_edge_geometries",
        "unsupported_edge_geometry_types",
    } <= codes


def test_zero_and_negative_edge_lengths_fail_attribute_qa():
    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    _add_edge(graph, 2, 1, key=1)
    graph[1][2][0]["length"] = 0.0
    graph[2][1][1]["length"] = -5.0

    report = analyze_road_graph(graph)

    assert report["integrity"]["edge_length_issue_counts"]["zero"] == 1
    assert report["integrity"]["edge_length_issue_counts"]["negative"] == 1
    assert report["attributes"]["status"] == "FAIL"


def test_undirected_graph_omits_directed_only_metrics():
    graph = nx.MultiGraph(crs="EPSG:4326")
    graph.add_node(1, x=0.2, y=0.2, osmid=1)
    graph.add_node(2, x=0.8, y=0.8, osmid=2)
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=100,
        highway="residential",
        motor_vehicle="yes",
        length=100.0,
        geometry=LineString([(0.2, 0.2), (0.8, 0.8)]),
        **_policy_attributes(
            {"highway": "residential", "motor_vehicle": "yes"}
        ),
    )

    report = analyze_road_graph(graph, study_area=box(0, 0, 1, 1))

    assert report["graph"]["directed"] is False
    assert report["connectivity"]["strong_components"] is None
    assert report["connectivity"]["reciprocal_directed_edge_fraction"] is None
    assert report["connectivity"]["weak_components"]["count"] == 1
    assert report["spatial"]["status"] == "PASS"


def test_qa_never_mutates_the_supplied_graph():
    import copy

    graph = _graph_with_nodes({1: (0.2, 0.2), 2: (0.8, 0.8)})
    _add_edge(graph, 1, 2, key=0)
    before = copy.deepcopy(graph)

    analyze_road_graph(graph, study_area=box(0, 0, 1, 1))

    assert set(graph.nodes) == set(before.nodes)
    assert list(graph.edges(keys=True)) == list(before.edges(keys=True))
    for u, v, key in graph.edges(keys=True):
        assert graph[u][v][key] == before[u][v][key]


def test_reports_ignore_edge_insertion_order():
    def build(reverse):
        graph = _graph_with_nodes(
            {1: (0.2, 0.2), 2: (0.5, 0.5), 3: (0.8, 0.8)}
        )
        triples = [(1, 2, 0), (2, 3, 1)]
        for u, v, key in reversed(triples) if reverse else triples:
            graph.add_edge(
                u,
                v,
                key=key,
                osmid=100 + key,
                highway="residential",
                motor_vehicle="yes",
                length=100.0,
                geometry=LineString(
                    [
                        (graph.nodes[u]["x"], graph.nodes[u]["y"]),
                        (graph.nodes[v]["x"], graph.nodes[v]["y"]),
                    ]
                ),
                **_policy_attributes(
                    {"highway": "residential", "motor_vehicle": "yes"}
                ),
            )
        return graph

    forward = analyze_road_graph(build(False), study_area=box(0, 0, 1, 1))
    backward = analyze_road_graph(build(True), study_area=box(0, 0, 1, 1))

    assert forward == backward
