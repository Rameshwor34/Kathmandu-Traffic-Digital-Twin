import xml.etree.ElementTree as ET

import pytest

import scripts.extract_osm_pilot as pilot
from scripts.extract_osm_pilot import (
    PilotExtractionError,
    _build_policy_filtered_xml,
    _load_policy_graph,
)


def _write_synthetic_osm(path):
    root = ET.Element("osm", version="0.6", generator="policy-graph-test")

    coordinates = {
        1: (85.3000, 27.7000),
        2: (85.3010, 27.7000),
        3: (85.3020, 27.7000),
        4: (85.3030, 27.7000),
        5: (85.3040, 27.7000),
    }

    for node_id, (lon, lat) in coordinates.items():
        ET.SubElement(
            root,
            "node",
            id=str(node_id),
            lat=str(lat),
            lon=str(lon),
            version="1",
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

    add_way(
        201,
        [1, 2],
        {
            "highway": "residential",
            "access": "yes",
            "motor_vehicle": "yes",
            "oneway": "yes",
            "name": "Synthetic One-Way Road",
        },
    )

    add_way(
        202,
        [2, 3],
        {
            "highway": "residential",
            "access": "private",
            "motor_vehicle": "private",
            "motorcar": "no",
            "motorcycle": "yes",
            "oneway": "-1",
            "name": "Synthetic Restricted Road",
        },
    )

    add_way(
        203,
        [3, 4],
        {
            "highway": "residential",
            "motor_vehicle:conditional": "no @ (2025-03-01 -)",
            "name": "Synthetic Conditional Road",
        },
    )

    add_way(
        204,
        [4, 5],
        {
            "highway": "footway",
            "access": "yes",
            "name": "Synthetic Footway",
        },
    )

    ET.ElementTree(root).write(
        path,
        encoding="utf-8",
        xml_declaration=True,
    )


def _settings():
    return {
        "preserve_access_tags": [
            "access",
            "vehicle",
            "motor_vehicle",
            "motorcar",
            "motorcycle",
            "moped",
            "bus",
            "psv",
            "hgv",
            "goods",
            "motor_vehicle:conditional",
            "vehicle:conditional",
            "access:conditional",
        ],
        "simplify": False,
        "retain_all": True,
    }


def _edges_by_osmid(graph):
    result = {}

    for u, v, key, data in graph.edges(keys=True, data=True):
        osmid = str(data["osmid"])
        result.setdefault(osmid, []).append((str(u), str(v), data))

    return result


def test_policy_graph_preserves_direction_and_way_level_annotations(tmp_path):
    source = tmp_path / "source.osm.xml"
    filtered = tmp_path / "filtered.osm.xml"

    _write_synthetic_osm(source)
    counts = _build_policy_filtered_xml(source, filtered)

    assert counts["included_way_count"] == 3
    assert counts["excluded_way_count"] == 1

    original_useful_tags = pilot.ox.settings.useful_tags_way
    original_values = list(original_useful_tags)

    graph = _load_policy_graph(filtered, _settings())

    assert graph.number_of_nodes() == 4
    assert graph.number_of_edges() == 4

    # OSMnx's global settings object must be restored by identity.
    assert pilot.ox.settings.useful_tags_way is original_useful_tags
    assert pilot.ox.settings.useful_tags_way == original_values

    by_way = _edges_by_osmid(graph)

    assert set(by_way) == {"201", "202", "203"}
    assert len(by_way["201"]) == 1
    assert len(by_way["202"]) == 1
    assert len(by_way["203"]) == 2

    # OSM oneway=yes keeps only the forward direction.
    assert by_way["201"][0][0:2] == ("1", "2")

    # OSM oneway=-1 reverses the direction.
    assert by_way["202"][0][0:2] == ("3", "2")

    # No one-way restriction produces both directed edges.
    assert {
        (u, v)
        for u, v, _ in by_way["203"]
    } == {("3", "4"), ("4", "3")}

    allowed = by_way["201"][0][2]
    restricted = by_way["202"][0][2]
    conditional = by_way["203"][0][2]

    assert allowed["access"] == "yes"
    assert allowed["motor_vehicle"] == "yes"
    assert allowed["traffic_twin_policy_id"] == (
        "kathmandu_mixed_motor_vehicle_v1"
    )
    assert allowed["traffic_twin_routing_access_status"] == (
        "explicitly_allowed"
    )

    assert restricted["access"] == "private"
    assert restricted["motor_vehicle"] == "private"
    assert restricted["motorcar"] == "no"
    assert restricted["motorcycle"] == "yes"
    assert restricted["traffic_twin_effective_access_status"] == (
        "restricted"
    )
    assert restricted["traffic_twin_routing_access_status"] == (
        "restricted_access"
    )

    assert conditional["motor_vehicle:conditional"] == (
        "no @ (2025-03-01 -)"
    )
    assert conditional["traffic_twin_routing_access_status"] == (
        "conditional_review"
    )
    assert "traffic_twin_conditional_access_json" in conditional

    # The excluded footway must not enter the physical motor-vehicle graph.
    assert "204" not in by_way


def test_policy_graph_simplification_preserves_osm_way_boundaries(tmp_path):
    source = tmp_path / "source.osm.xml"
    filtered = tmp_path / "filtered.osm.xml"

    _write_synthetic_osm(source)
    _build_policy_filtered_xml(source, filtered)

    settings = _settings()
    settings["simplify"] = True

    graph = _load_policy_graph(filtered, settings)

    by_way = _edges_by_osmid(graph)

    assert graph.number_of_edges() == 4
    assert set(by_way) == {"201", "202", "203"}

    assert len(by_way["201"]) == 1
    assert len(by_way["202"]) == 1
    assert len(by_way["203"]) == 2

    assert by_way["202"][0][0:2] == ("3", "2")

    assert all(
        data["traffic_twin_policy_id"]
        == "kathmandu_mixed_motor_vehicle_v1"
        for _, _, data in graph.edges(data=True)
    )


def test_policy_graph_restores_osmnx_settings_when_loading_fails(
    tmp_path,
    monkeypatch,
):
    filtered = tmp_path / "synthetic-filtered.osm.xml"
    filtered.write_text(
        '<?xml version="1.0"?><osm version="0.6"></osm>',
        encoding="utf-8",
    )

    original_object = pilot.ox.settings.useful_tags_way
    original_values = list(original_object)

    def fail_graph_loading(*args, **kwargs):
        raise RuntimeError("synthetic OSMnx loading failure")

    monkeypatch.setattr(
        pilot.ox,
        "graph_from_xml",
        fail_graph_loading,
    )

    with pytest.raises(
        PilotExtractionError,
        match="synthetic OSMnx loading failure",
    ):
        _load_policy_graph(filtered, _settings())

    assert pilot.ox.settings.useful_tags_way is original_object
    assert pilot.ox.settings.useful_tags_way == original_values


def test_policy_graph_rejects_invalid_preservation_configuration(tmp_path):
    filtered = tmp_path / "synthetic-filtered.osm.xml"
    filtered.write_text(
        '<?xml version="1.0"?><osm version="0.6"></osm>',
        encoding="utf-8",
    )

    settings = _settings()
    settings["preserve_access_tags"] = []

    with pytest.raises(
        PilotExtractionError,
        match="preserve_access_tags",
    ):
        _load_policy_graph(filtered, settings)

def test_policy_graph_simplification_preserves_control_nodes(tmp_path):
    source = tmp_path / "control-nodes-source.osm.xml"
    filtered = tmp_path / "control-nodes-filtered.osm.xml"

    _write_synthetic_osm(source)

    # Add two intermediate nodes to one motor-vehicle way.
    # Ordinary simplification would remove both degree-2 nodes.
    tree = ET.parse(source)
    root = tree.getroot()

    ET.SubElement(
        root,
        "node",
        id="6",
        lat="27.7000",
        lon="85.3033",
        version="1",
    )
    signal_node = root.find("./node[@id='6']")
    ET.SubElement(
        signal_node,
        "tag",
        k="highway",
        v="traffic_signals",
    )

    ET.SubElement(
        root,
        "node",
        id="7",
        lat="27.7000",
        lon="85.3036",
        version="1",
    )
    junction_node = root.find("./node[@id='7']")
    ET.SubElement(
        junction_node,
        "tag",
        k="junction",
        v="yes",
    )

    way = ET.SubElement(
        root,
        "way",
        id="205",
        version="1",
    )

    for ref in ("4", "6", "7", "5"):
        ET.SubElement(way, "nd", ref=ref)

    ET.SubElement(way, "tag", k="highway", v="residential")
    ET.SubElement(way, "tag", k="name", v="Synthetic Control-Node Road")

    tree.write(source, encoding="utf-8", xml_declaration=True)

    counts = _build_policy_filtered_xml(source, filtered)
    assert counts["included_way_count"] == 4
    assert counts["excluded_way_count"] == 1

    settings = _settings()
    settings["simplify"] = True

    graph = _load_policy_graph(filtered, settings)

    nodes_by_id = {
        str(node): data
        for node, data in graph.nodes(data=True)
    }

    assert "6" in nodes_by_id
    assert "7" in nodes_by_id

    assert nodes_by_id["6"]["highway"] == "traffic_signals"
    assert nodes_by_id["7"]["junction"] == "yes"

    # The intermediate control nodes remain on the same original OSM way.
    way_205_edges = [
        (str(u), str(v), data)
        for u, v, data in graph.edges(data=True)
        if str(data.get("osmid")) == "205"
    ]

    assert len(way_205_edges) == 6
    assert all(
        data["traffic_twin_policy_id"]
        == "kathmandu_mixed_motor_vehicle_v1"
        for _, _, data in way_205_edges
    )



# ---------------------------------------------------------------------------
# Node-tag preservation regression tests
# ---------------------------------------------------------------------------

SIGNAL_NODE_TAGS = {
    "highway": "traffic_signals",
    "junction": "yes",
    "traffic_signals": "signal",
    "traffic_signals:direction": "forward",
    "crossing": "traffic_signals",
    "name": "Synthetic Signal",
    "name:ne": "synthetic",
    "public_transport": "stop_position",
    "designation": "synthetic_designation",
}


def _write_signal_node_osm(path):
    root = ET.Element("osm", version="0.6", generator="node-tag-test")

    for node_id, lon in ((1, 85.3000), (2, 85.3010), (3, 85.3020)):
        node = ET.SubElement(
            root,
            "node",
            id=str(node_id),
            lat="27.7000",
            lon=str(lon),
            version="1",
        )
        if node_id == 2:
            for key, value in SIGNAL_NODE_TAGS.items():
                ET.SubElement(node, "tag", k=key, v=value)

    way = ET.SubElement(root, "way", id="301", version="1")
    for ref in (1, 2, 3):
        ET.SubElement(way, "nd", ref=str(ref))
    ET.SubElement(way, "tag", k="highway", v="residential")
    ET.SubElement(way, "tag", k="motor_vehicle", v="yes")

    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def _node_tag_settings(simplify):
    return {
        "preserve_access_tags": ["access", "motor_vehicle"],
        "simplify": simplify,
        "retain_all": True,
    }


@pytest.mark.parametrize("simplify", [False, True])
def test_policy_node_tags_survive_graph_loading(tmp_path, simplify):
    xml_path = tmp_path / "signal.osm.xml"
    _write_signal_node_osm(xml_path)

    graph = _load_policy_graph(xml_path, _node_tag_settings(simplify))

    assert 2 in graph.nodes
    data = graph.nodes[2]

    for key, value in SIGNAL_NODE_TAGS.items():
        assert str(data.get(key)) == value, f"node tag {key!r} was lost"


def test_node_tag_setting_restored_after_successful_load(tmp_path):
    xml_path = tmp_path / "signal.osm.xml"
    _write_signal_node_osm(xml_path)

    original_node_tags = pilot.ox.settings.useful_tags_node
    original_way_tags = pilot.ox.settings.useful_tags_way

    _load_policy_graph(xml_path, _node_tag_settings(True))

    assert pilot.ox.settings.useful_tags_node is original_node_tags
    assert pilot.ox.settings.useful_tags_way is original_way_tags


def test_node_tag_setting_restored_after_load_failure(tmp_path, monkeypatch):
    xml_path = tmp_path / "signal.osm.xml"
    _write_signal_node_osm(xml_path)

    original_node_tags = pilot.ox.settings.useful_tags_node
    original_way_tags = pilot.ox.settings.useful_tags_way

    def _boom(*args, **kwargs):
        raise RuntimeError("synthetic graph-loading failure")

    monkeypatch.setattr(pilot.ox, "graph_from_xml", _boom)

    with pytest.raises(PilotExtractionError):
        _load_policy_graph(xml_path, _node_tag_settings(False))

    assert pilot.ox.settings.useful_tags_node is original_node_tags
    assert pilot.ox.settings.useful_tags_way is original_way_tags