"""End-to-end synthetic extraction pipeline.

This test exercises the real code path from a synthetic OSM XML document through
policy filtering, graph construction, GraphML serialization and reload, invariant
checking, and diagnostics reporting.

The input is synthetic and labelled as such: it is a tiny hand-written street
network, not Kathmandu data. The real 415 MB PBF is deliberately never a test
dependency.
"""

from __future__ import annotations

import copy
import json
import xml.etree.ElementTree as ET

import osmnx as ox
import pytest

import scripts.extract_osm_pilot as pilot
from traffic_twin.config import PROJECT_ROOT, load_config
from traffic_twin.extraction.attributes import attribute_coverage
from traffic_twin.extraction.graph import assert_graph_invariants
from traffic_twin.extraction.report import (
    build_extraction_report,
    render_markdown,
    to_json,
    write_report,
)

# A synthetic six-node street network around the Kathmandu municipal centroid.
# Two drivable ways are joined through a signalised node; one footway and one
# building footprint must be excluded by the policy.
SYNTHETIC_OSM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6" generator="synthetic-test-fixture">
  <node id="1" lat="27.7000" lon="85.3000"/>
  <node id="2" lat="27.7010" lon="85.3010">
    <tag k="highway" v="traffic_signals"/>
  </node>
  <node id="3" lat="27.7020" lon="85.3020"/>
  <node id="4" lat="27.7030" lon="85.3030"/>
  <node id="5" lat="27.7005" lon="85.3005"/>
  <node id="6" lat="27.7015" lon="85.3015"/>
  <way id="10">
    <nd ref="1"/>
    <nd ref="2"/>
    <nd ref="3"/>
    <tag k="highway" v="primary"/>
    <tag k="name" v="Synthetic Avenue"/>
    <tag k="lanes" v="2"/>
    <tag k="maxspeed" v="40"/>
    <tag k="oneway" v="yes"/>
  </way>
  <way id="11">
    <nd ref="3"/>
    <nd ref="4"/>
    <tag k="highway" v="residential"/>
    <tag k="motor_vehicle" v="no"/>
  </way>
  <way id="12">
    <nd ref="1"/>
    <nd ref="5"/>
    <tag k="highway" v="footway"/>
  </way>
  <way id="13">
    <nd ref="6"/>
    <nd ref="6"/>
    <tag k="highway" v="primary"/>
    <tag k="area" v="yes"/>
  </way>
</osm>
"""


@pytest.fixture()
def network_settings() -> dict:
    config = load_config(PROJECT_ROOT / "configs" / "network" / "network.yaml")
    return copy.deepcopy(config["osm_extraction"])


@pytest.fixture()
def source_xml(tmp_path):
    path = tmp_path / "synthetic.osm.xml"
    path.write_text(SYNTHETIC_OSM_XML, encoding="utf-8")
    return path


def _run_pipeline(source_xml, tmp_path, network_settings):
    """Run source -> policy XML -> graph -> GraphML -> reload for one fixture."""
    policy_xml = tmp_path / "synthetic.policy.osm.xml"
    counts = pilot._build_policy_filtered_xml(source_xml, policy_xml)
    assert policy_xml.is_file()

    graph = pilot._load_policy_graph(policy_xml, network_settings)
    graph_path = tmp_path / "drive.graphml"
    ox.save_graphml(graph, filepath=graph_path)
    reloaded = ox.load_graphml(graph_path)
    pilot._validate_graphml_roundtrip(graph, reloaded, network_settings)
    return counts, graph, reloaded, graph_path


def test_policy_filtering_keeps_drivable_ways_and_drops_the_rest(
    source_xml, tmp_path, network_settings
) -> None:
    counts, _, reloaded, _ = _run_pipeline(source_xml, tmp_path, network_settings)

    assert counts["source_way_count"] == 4
    assert counts["included_way_count"] == 2
    assert counts["excluded_way_count"] == 2
    assert counts["exclusion_reason_counts"] == {
        "area_feature_not_road_edge": 1,
        "non_motor_highway_class": 1,
    }
    assert counts["retained_traffic_signal_node_count"] == 1

    osmids = {
        value
        for _, _, _, data in reloaded.edges(keys=True, data=True)
        for value in ([data["osmid"]] if isinstance(data["osmid"], int) else data["osmid"])
    }
    assert set(osmids) == {10, 11}
    assert 12 not in osmids
    assert 13 not in osmids


def test_restricted_road_stays_in_the_graph_with_its_restriction(
    source_xml, tmp_path, network_settings
) -> None:
    _, _, reloaded, _ = _run_pipeline(source_xml, tmp_path, network_settings)
    statuses = {
        str(data.get("traffic_twin_routing_access_status"))
        for _, _, _, data in reloaded.edges(keys=True, data=True)
    }
    assert "restricted_access" in statuses


def test_graph_survives_serialization_and_meets_invariants(
    source_xml, tmp_path, network_settings
) -> None:
    _, graph, reloaded, _ = _run_pipeline(source_xml, tmp_path, network_settings)

    assert reloaded.number_of_nodes() == graph.number_of_nodes()
    assert reloaded.number_of_edges() == graph.number_of_edges()
    assert pilot._graph_summary(reloaded)["traffic_signal_node_count"] == 1

    report = assert_graph_invariants(reloaded)
    assert report.node_count == 4
    # OSMnx omits the `geometry` attribute when an edge is straight between its
    # endpoint nodes, so the two counts must still account for every edge.
    assert report.edges_with_geometry + report.edges_without_geometry == report.edge_count
    assert report.edges_without_geometry == 4


def test_preserved_attributes_reach_the_reloaded_graph(
    source_xml, tmp_path, network_settings
) -> None:
    _, _, reloaded, _ = _run_pipeline(source_xml, tmp_path, network_settings)
    coverage = attribute_coverage(reloaded)
    assert coverage["edges_with_traffic_twin_policy_id"] == coverage["directed_edge_count"]
    assert coverage["edges_with_maxspeed"] >= 1
    assert coverage["traffic_signal_node_count"] == 1


def test_diagnostics_report_describes_the_run_deterministically(
    source_xml, tmp_path, network_settings
) -> None:
    counts, _, reloaded, graph_path = _run_pipeline(source_xml, tmp_path, network_settings)
    invariants = assert_graph_invariants(reloaded)

    def build() -> dict:
        return build_extraction_report(
            run_id="synthetic01",
            created_utc="2026-12-05T00:00:00.000000Z",
            scope="Synthetic fixture (not Kathmandu data)",
            sources={
                "pbf": {"file": "synthetic.osm.xml", "checksum_status": "verified"},
                "boundary": {"file": "synthetic.geojson", "sha256": "0" * 64},
            },
            boundary={"area_km2_epsg32645": 1.1},
            configuration={"policy_id": counts["policy_id"]},
            parameters={"max_extraction_seconds": 900},
            geometry={"incomplete_way_count": 0},
            policy={k: v for k, v in counts.items() if k != "policy_id"},
            graph={
                **invariants.as_dict(),
                "attribute_coverage": attribute_coverage(reloaded),
            },
            artifacts={"graphml_sha256": "1" * 64},
            publication={"status": "staged"},
        )

    first, second = build(), build()
    assert to_json(first) == to_json(second)

    json_path, markdown_path = write_report(first, tmp_path / "reports")
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["run"]["scope_is_full_valley"] is False
    assert payload["policy"]["included_way_count"] == 2
    assert payload["limitations"]
    assert "not a traffic simulation" in markdown_path.read_text(encoding="utf-8")
    assert graph_path.is_file()


def test_report_refuses_to_overwrite_a_previous_run(
    source_xml, tmp_path, network_settings
) -> None:
    invariants = assert_graph_invariants(
        _run_pipeline(source_xml, tmp_path, network_settings)[2]
    )
    report = build_extraction_report(
        run_id="synthetic01",
        created_utc="2026-12-05T00:00:00.000000Z",
        scope="Synthetic fixture",
        sources={"pbf": {"file": "x"}, "boundary": {"file": "y"}},
        boundary={},
        configuration={},
        parameters={},
        geometry={},
        policy={},
        graph=invariants.as_dict(),
    )
    write_report(report, tmp_path / "reports")
    with pytest.raises(Exception, match="refusing to overwrite"):
        write_report(report, tmp_path / "reports")


def test_markdown_view_states_the_limitations() -> None:
    report = build_extraction_report(
        run_id="synthetic02",
        created_utc="2026-12-05T00:00:00.000000Z",
        scope="Synthetic fixture",
        sources={},
        boundary={},
        configuration={},
        parameters={},
        geometry={},
        policy={},
        graph=None,
    )
    markdown = render_markdown(report)
    assert "## Limitations" in markdown
    assert "synthetic" in markdown.lower()


def test_synthetic_fixture_policy_annotations_use_the_project_policy(
    source_xml, tmp_path, network_settings
) -> None:
    counts, _, reloaded, _ = _run_pipeline(source_xml, tmp_path, network_settings)
    assert counts["policy_id"] == "kathmandu_mixed_motor_vehicle_v1"
    identifiers = {
        str(data.get("traffic_twin_policy_id"))
        for _, _, _, data in reloaded.edges(keys=True, data=True)
    }
    assert identifiers == {"kathmandu_mixed_motor_vehicle_v1"}


def test_filtered_xml_root_is_a_valid_osm_document(
    source_xml, tmp_path, network_settings
) -> None:
    policy_xml = tmp_path / "synthetic.policy.osm.xml"
    pilot._build_policy_filtered_xml(source_xml, policy_xml)
    root = ET.parse(policy_xml).getroot()
    assert root.tag == "osm"
    assert len(root.findall("node")) == 4
    assert len(root.findall("way")) == 2
