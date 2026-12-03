import json
import xml.etree.ElementTree as ET

import pytest

from scripts.extract_osm_pilot import (
    PilotExtractionError,
    _build_policy_filtered_xml,
)


def _write_synthetic_osm(path):
    root = ET.Element("osm", version="0.6", generator="policy-test")

    coordinates = {
        1: (85.3000, 27.7000),
        2: (85.3010, 27.7000),
        3: (85.3020, 27.7000),
        4: (85.3030, 27.7000),
        5: (85.3040, 27.7000),
        6: (85.3050, 27.7000),
        7: (85.3060, 27.7000),
        8: (85.3070, 27.7000),
    }

    for node_id, (lon, lat) in coordinates.items():
        node = ET.SubElement(
            root,
            "node",
            id=str(node_id),
            lat=str(lat),
            lon=str(lon),
            version="1",
        )

        if node_id in {2, 5}:
            ET.SubElement(
                node,
                "tag",
                k="highway",
                v="traffic_signals",
            )

    def add_way(way_id, refs, tags):
        way = ET.SubElement(
            root,
            "way",
            id=str(way_id),
            version="1",
        )

        for ref in refs:
            ET.SubElement(way, "nd", ref=str(ref))

        for key, value in tags.items():
            ET.SubElement(way, "tag", k=key, v=value)

    # Explicitly allowed physical road.
    add_way(
        101,
        [1, 2],
        {
            "highway": "residential",
            "access": "yes",
            "motor_vehicle": "yes",
            "name": "Synthetic Allowed Road",
        },
    )

    # Restricted physical road must remain in the physical graph.
    add_way(
        102,
        [2, 3],
        {
            "highway": "residential",
            "access": "private",
            "motor_vehicle": "private",
            "motorcar": "no",
            "name": "Synthetic Restricted Road",
        },
    )

    # Non-motor highway class must be excluded.
    add_way(
        103,
        [3, 4],
        {
            "highway": "footway",
            "access": "yes",
            "name": "Synthetic Footway",
        },
    )

    # Conditional road remains a physical candidate and requires review.
    add_way(
        104,
        [4, 5],
        {
            "highway": "residential",
            "motor_vehicle:conditional": "no @ (2025-03-01 -)",
            "name": "Synthetic Conditional Road",
        },
    )

    # Area feature must be excluded from road centerlines.
    add_way(
        105,
        [6, 7, 8, 6],
        {
            "highway": "service",
            "area": "yes",
            "name": "Synthetic Service Area",
        },
    )

    ET.ElementTree(root).write(
        path,
        encoding="utf-8",
        xml_declaration=True,
    )


def _way_tags(way):
    return {
        tag.attrib["k"]: tag.attrib.get("v", "")
        for tag in way.findall("tag")
    }


def test_policy_xml_filters_membership_and_preserves_original_tags(tmp_path):
    source = tmp_path / "source.osm.xml"
    output = tmp_path / "filtered.osm.xml"

    _write_synthetic_osm(source)

    counts = _build_policy_filtered_xml(source, output)

    root = ET.parse(output).getroot()
    ways = root.findall("way")

    assert counts["source_way_count"] == 5
    assert counts["included_way_count"] == 3
    assert counts["excluded_way_count"] == 2

    assert counts["policy_id"] == "kathmandu_mixed_motor_vehicle_v1"

    assert {way.attrib["id"] for way in ways} == {
        "101",
        "102",
        "104",
    }

    by_id = {
        way.attrib["id"]: _way_tags(way)
        for way in ways
    }

    # Original source tags remain unchanged.
    assert by_id["101"]["highway"] == "residential"
    assert by_id["101"]["access"] == "yes"
    assert by_id["101"]["name"] == "Synthetic Allowed Road"

    assert by_id["102"]["access"] == "private"
    assert by_id["102"]["motor_vehicle"] == "private"
    assert by_id["102"]["motorcar"] == "no"

    # Restricted roads remain physical graph candidates.
    assert (
        by_id["102"]["traffic_twin_included_in_general_road_graph"]
        == "true"
    )
    assert (
        by_id["102"]["traffic_twin_effective_access_status"]
        == "restricted"
    )
    assert (
        by_id["102"]["traffic_twin_routing_access_status"]
        == "restricted_access"
    )

    # Conditional access is preserved verbatim.
    conditional = json.loads(
        by_id["104"]["traffic_twin_conditional_access_json"]
    )

    assert conditional == {
        "motor_vehicle:conditional": "no @ (2025-03-01 -)"
    }

    assert (
        by_id["104"]["traffic_twin_routing_access_status"]
        == "conditional_review"
    )

    assert (
        by_id["104"]["traffic_twin_policy_id"]
        == "kathmandu_mixed_motor_vehicle_v1"
    )

    # Status counts cover every source way, including excluded ways.
    # The conditional road and area feature have unspecified static access.
    # The explicitly allowed road and excluded footway have allowed access.
    assert counts["effective_access_status_counts"]["unspecified"] == 2
    assert counts["effective_access_status_counts"]["allowed"] == 2
    assert counts["effective_access_status_counts"]["restricted"] == 1

    assert (
        counts["routing_access_status_counts"]["conditional_review"]
        == 1
    )

    assert (
        counts["exclusion_reason_counts"]["non_motor_highway_class"]
        == 1
    )
    assert (
        counts["exclusion_reason_counts"]["area_feature_not_road_edge"]
        == 1
    )


def test_policy_xml_keeps_only_nodes_referenced_by_included_ways(tmp_path):
    source = tmp_path / "source.osm.xml"
    output = tmp_path / "filtered.osm.xml"

    _write_synthetic_osm(source)

    counts = _build_policy_filtered_xml(source, output)

    root = ET.parse(output).getroot()

    node_ids = {
        node.attrib["id"]
        for node in root.findall("node")
    }

    # Included ways reference nodes 1, 2, 3, 4, 5.
    # Excluded area nodes 6, 7, 8 are not retained.
    assert node_ids == {"1", "2", "3", "4", "5"}

    assert counts["retained_node_count"] == 5

    signal_nodes = [
        node
        for node in root.findall("node")
        if any(
            tag.attrib.get("k") == "highway"
            and tag.attrib.get("v") == "traffic_signals"
            for tag in node.findall("tag")
        )
    ]

    assert {node.attrib["id"] for node in signal_nodes} == {"2", "5"}
    assert counts["retained_traffic_signal_node_count"] == 2


def test_policy_xml_rejects_missing_referenced_nodes(tmp_path):
    source = tmp_path / "broken.osm.xml"
    output = tmp_path / "filtered.osm.xml"

    root = ET.Element("osm", version="0.6")

    way = ET.SubElement(root, "way", id="999", version="1")
    ET.SubElement(way, "nd", ref="12345")
    ET.SubElement(way, "nd", ref="12346")
    ET.SubElement(way, "tag", k="highway", v="residential")

    ET.ElementTree(root).write(
        source,
        encoding="utf-8",
        xml_declaration=True,
    )

    with pytest.raises(
        PilotExtractionError,
        match="reference missing OSM nodes",
    ):
        _build_policy_filtered_xml(source, output)


def test_policy_xml_rejects_empty_source(tmp_path):
    source = tmp_path / "empty.osm.xml"
    output = tmp_path / "filtered.osm.xml"

    root = ET.Element("osm", version="0.6")
    ET.ElementTree(root).write(
        source,
        encoding="utf-8",
        xml_declaration=True,
    )

    with pytest.raises(
        PilotExtractionError,
        match="contains no ways",
    ):
        _build_policy_filtered_xml(source, output)


def test_policy_xml_does_not_overwrite_source_file(tmp_path):
    source = tmp_path / "source.osm.xml"
    output = tmp_path / "filtered.osm.xml"

    _write_synthetic_osm(source)
    original_bytes = source.read_bytes()

    _build_policy_filtered_xml(source, output)

    assert source.read_bytes() == original_bytes
    assert output.is_file()
    assert output.resolve() != source.resolve()
