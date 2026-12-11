from types import SimpleNamespace
import xml.etree.ElementTree as ET

import networkx as nx
import pytest
from shapely.geometry import box

import scripts.extract_osm_pilot as pilot
from scripts.extract_osm_pilot import (
    VALLEY_FEATURES,
    PilotExtractionError,
    _assert_complete_way_geometry,
    _graph_summary,
    _inspect_way_geometry,
    _select_aoi_polygon,
    _select_pilot_polygon,
    _select_valley_polygon,
    _verify_snapshot,
)


def _feature(name, district="KATHMANDU", coords=None):
    if coords is None:
        coords = [[[85.30, 27.65], [85.31, 27.65], [85.31, 27.66], [85.30, 27.66], [85.30, 27.65]]]
    return {
        "type": "Feature",
        "properties": {"DISTRICT": district, "GaPa_NaPa": name},
        "geometry": {
            "type": "Polygon",
            "coordinates": coords,
        },
    }


def test_selects_only_kathmandu_municipality_in_correct_district():
    polygon = _select_pilot_polygon(
        {"features": [_feature("Kathmandu", "LALITPUR"), _feature("Kathmandu")]}
    )
    assert polygon.is_valid
    assert not polygon.is_empty


def _valley_features():
    features = []
    for index, (district, name) in enumerate(VALLEY_FEATURES):
        lon0 = 85.30 + 0.01 * index
        coords = [[[lon0, 27.65], [lon0 + 0.01, 27.65], [lon0 + 0.01, 27.66], [lon0, 27.66], [lon0, 27.65]]]
        features.append(_feature(name, district, coords))
    return features


def test_selects_valley_union_of_five_municipalities():
    features = _valley_features()
    # Decoys: right name/wrong district and an unrelated municipality.
    features.append(_feature("Kathmandu", "LALITPUR"))
    features.append(_feature("Pokhara", "KASKI"))
    polygon = _select_valley_polygon({"features": features})
    assert polygon.is_valid
    assert not polygon.is_empty
    assert polygon.bounds[0] == pytest.approx(85.30)
    assert polygon.bounds[2] == pytest.approx(85.35)


def test_valley_selector_rejects_missing_municipality():
    with pytest.raises(PilotExtractionError, match="expected five Kathmandu Valley"):
        _select_valley_polygon({"features": _valley_features()[:-1]})


def test_valley_selector_rejects_duplicate_municipality():
    features = _valley_features()
    features.append(features[2])
    with pytest.raises(PilotExtractionError, match="duplicate Kathmandu Valley"):
        _select_valley_polygon({"features": features})


def test_aoi_selector_dispatches_and_rejects_unknown():
    data = {"features": _valley_features()}
    assert _select_aoi_polygon(data, "valley").is_valid
    assert _select_aoi_polygon(data, "kmc_pilot").is_valid
    with pytest.raises(PilotExtractionError, match="unknown AOI"):
        _select_aoi_polygon(data, "pokhara")


def test_boundary_loader_applies_valley_area_range(tmp_path, monkeypatch):
    import hashlib
    import json as _json

    coords = [[[85.30, 27.65], [85.43, 27.65], [85.43, 27.75], [85.30, 27.75], [85.30, 27.65]]]
    features = [_feature(name, district, coords) for district, name in VALLEY_FEATURES]
    path = tmp_path / "boundary.geojson"
    raw = _json.dumps({"type": "FeatureCollection", "features": features}).encode("utf-8")
    path.write_bytes(raw)
    monkeypatch.setattr(pilot, "BOUNDARY_SHA256", hashlib.sha256(raw).hexdigest())

    _polygon, area_km2, _digest = pilot._load_pilot_polygon(path, aoi="valley")
    assert 90.0 <= area_km2 <= 160.0

    with pytest.raises(PilotExtractionError, match="outside expected review range"):
        pilot._load_pilot_polygon(path, aoi="kmc_pilot")


def test_boundary_loader_rejects_checksum_mismatch(tmp_path, monkeypatch):
    path = tmp_path / "boundary.geojson"
    path.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    monkeypatch.setattr(pilot, "BOUNDARY_SHA256", "incorrect-pin")

    with pytest.raises(PilotExtractionError, match="checksum mismatch"):
        pilot._load_pilot_polygon(path)


def test_snapshot_loader_rejects_md5_mismatch(tmp_path, monkeypatch):
    snapshot = tmp_path / "nepal-latest.osm.pbf"
    snapshot.write_bytes(b"not-a-real-pbf")
    monkeypatch.setattr(pilot, "PBF_MD5", "00000000000000000000000000000000")

    with pytest.raises(PilotExtractionError, match="snapshot PBF MD5 mismatch"):
        _verify_snapshot(snapshot)


@pytest.mark.parametrize("features", [[], [_feature("Kathmandu"), _feature("Kathmandu")]])
def test_rejects_missing_or_ambiguous_municipality(features):
    with pytest.raises(PilotExtractionError, match="expected one Kathmandu municipality"):
        _select_pilot_polygon({"features": features})


def test_graph_summary_reports_topology_and_source_tag_coverage():
    graph = nx.MultiDiGraph()
    graph.add_node(1, highway="traffic_signals")
    graph.add_node(2)
    graph.add_edge(1, 2, length=1000, maxspeed="30", lanes="2")
    graph.add_edge(2, 1, length=1000)

    result = _graph_summary(graph)
    assert result["node_count"] == 2
    assert result["directed_edge_count"] == 2
    assert result["weak_component_count"] == 1
    assert result["largest_weak_component_fraction"] == 1
    assert result["edge_length_km_sum_directed"] == 2
    assert result["edges_with_maxspeed_tag"] == 1
    assert result["edges_with_lanes_tag"] == 1
    assert result["traffic_signal_node_count"] == 1



def test_network_settings_load_authoritative_boundary_connector_policy():
    settings = pilot._load_network_settings()

    assert settings["network_type"] == "motor_vehicle"
    assert settings["simplify"] is True
    assert settings["retain_all"] is True
    assert settings["truncate_by_edge"] is True


def test_configured_truncation_retains_boundary_connector_only():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"

    # Node 1 is inside the polygon.
    graph.add_node(1, x=0.5, y=0.5)

    # Node 2 is outside but directly connected to the inside node.
    graph.add_node(2, x=1.1, y=0.5)

    # Node 3 is unrelated and outside the polygon.
    graph.add_node(3, x=2.0, y=2.0)

    graph.add_edge(1, 2, length=100.0)
    graph.add_edge(2, 1, length=100.0)

    polygon = box(0.0, 0.0, 1.0, 1.0)

    settings = pilot._load_network_settings()
    truncated = pilot._truncate_pilot_graph(
        graph,
        polygon,
        settings=settings,
    )

    assert set(truncated.nodes) == {1, 2}
    assert truncated.number_of_edges() == 2

    # The source graph must remain unchanged.
    assert set(graph.nodes) == {1, 2, 3}


def _way_with_locations(*locations):
    refs = []
    for ref_id, (valid, lon, lat) in enumerate(locations, start=1):
        location = SimpleNamespace(
            valid=lambda valid=valid: valid,
            lon=lon,
            lat=lat,
        )
        refs.append(SimpleNamespace(ref=ref_id, location=location))
    return SimpleNamespace(nodes=refs)


def _write_way_fixture(path, nodes, ways):
    root = ET.Element("osm", version="0.6")
    for node_id, (lon, lat, tags) in nodes.items():
        node = ET.SubElement(
            root,
            "node",
            id=str(node_id),
            lon=str(lon),
            lat=str(lat),
        )
        for key, value in tags.items():
            ET.SubElement(node, "tag", k=key, v=value)
    for way_id, refs, tags in ways:
        way = ET.SubElement(root, "way", id=str(way_id))
        for ref_id in refs:
            ET.SubElement(way, "nd", ref=str(ref_id))
        for key, value in tags.items():
            ET.SubElement(way, "tag", k=key, v=value)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def test_way_geometry_never_returns_partial_geometry():
    way = _way_with_locations(
        (True, 85.30, 27.70),
        (False, 0.0, 0.0),
        (True, 85.31, 27.70),
    )

    (
        points,
        refs,
        reference_count,
        missing_count,
        invalid_count,
        skip_reason,
        line,
    ) = _inspect_way_geometry(way)

    assert points == []
    assert refs == []
    assert reference_count == 3
    assert missing_count == 1
    assert invalid_count == 0
    assert skip_reason == "incomplete_locations"
    assert line is None


def test_way_geometry_reports_zero_resolved_references_as_incomplete():
    way = _way_with_locations(
        (False, 0.0, 0.0),
        (False, 0.0, 0.0),
    )

    (
        points,
        refs,
        reference_count,
        missing_count,
        invalid_count,
        skip_reason,
        line,
    ) = _inspect_way_geometry(way)

    assert points == []
    assert refs == []
    assert reference_count == 2
    assert missing_count == 2
    assert invalid_count == 0
    assert skip_reason == "incomplete_locations"
    assert line is None


@pytest.mark.parametrize(
    "coordinates",
    [
        (float("nan"), 27.70),
        (181.0, 91.0),
    ],
)
def test_way_geometry_rejects_invalid_coordinates_without_partial_geometry(
    coordinates,
):
    way = _way_with_locations(
        (True, 85.30, 27.70),
        (True, coordinates[0], coordinates[1]),
    )

    (
        points,
        refs,
        reference_count,
        missing_count,
        invalid_count,
        skip_reason,
        line,
    ) = _inspect_way_geometry(way)

    assert points == []
    assert refs == []
    assert reference_count == 2
    assert missing_count == 0
    assert invalid_count == 1
    assert skip_reason == "incomplete_locations"
    assert line is None


def test_build_pilot_xml_indexes_globally_and_filters_only_complete_geometry(
    tmp_path,
    monkeypatch,
):
    source = tmp_path / "synthetic.osm"
    output = tmp_path / "pilot.osm.xml"
    nodes = {
        1: (-2.0, 0.5, {}),
        2: (-1.0, 0.5, {}),
        3: (-0.05, 0.5, {}),
        4: (-0.01, 0.5, {}),
        5: (-0.05, 0.5, {}),
        6: (0.5, 0.5, {}),
        7: (0.25, 0.25, {}),
        8: (0.75, 0.75, {}),
        9: (0.9, 0.9, {"highway": "traffic_signals"}),
    }
    ways = [
        (101, [1, 2], {"highway": "residential"}),
        (102, [3, 4], {"highway": "residential"}),
        (103, [5, 6], {"highway": "residential"}),
        (104, [7, 8], {"highway": "residential"}),
    ]
    _write_way_fixture(source, nodes, ways)

    actual_create_map = pilot.osmium.index.create_map
    requested_maps = []

    def create_memory_map(map_type):
        requested_maps.append(map_type)
        return actual_create_map("sparse_mem_array")

    monkeypatch.setattr(pilot.osmium.index, "create_map", create_memory_map)
    scratch_dir = tmp_path / "index-scratch"
    scratch_dir.mkdir()
    counts = pilot._build_pilot_xml(
        source,
        box(0.0, 0.0, 1.0, 1.0),
        output,
        index_path=scratch_dir / "node-locations.store",
    )

    assert requested_maps == [
        f"sparse_file_array,{scratch_dir / 'node-locations.store'}"
    ]
    assert counts["selected_way_count"] == 2
    assert counts["missing_node_reference_count"] == 0
    assert counts["ways_without_indexed_locations"] == 0

    root = ET.parse(output).getroot()
    assert {way.attrib["id"] for way in root.findall("way")} == {"103", "104"}
    assert {node.attrib["id"] for node in root.findall("node")} == {
        "5",
        "6",
        "7",
        "8",
        "9",
    }
    signal = next(node for node in root.findall("node") if node.attrib["id"] == "9")
    assert signal.find("tag").attrib == {"k": "highway", "v": "traffic_signals"}


@pytest.mark.parametrize(
    ("way_id", "nodes", "refs", "expected_resolved", "expected_missing"),
    [
        (201, {}, [101, 102], 0, 2),
        (202, {1: (2.0, 0.5, {})}, [1, 102], 1, 1),
    ],
)
def test_build_pilot_xml_fails_for_zero_or_partial_locations(
    tmp_path,
    way_id,
    nodes,
    refs,
    expected_resolved,
    expected_missing,
):
    source = tmp_path / f"way-{way_id}.osm"
    output = tmp_path / f"way-{way_id}.osm.xml"
    _write_way_fixture(
        source,
        nodes,
        [(way_id, refs, {"highway": "residential"})],
    )

    with pytest.raises(PilotExtractionError, match="authoritative extraction aborted") as error:
        pilot._build_pilot_xml(source, box(0.0, 0.0, 1.0, 1.0), output)

    diagnostics = error.value.diagnostics
    assert diagnostics["missing_node_reference_count"] == expected_missing
    assert diagnostics["ways_without_indexed_locations"] == int(
        expected_resolved == 0
    )
    assert diagnostics["incomplete_way_details"] == [
        {
            "way_id": way_id,
            "reference_count": 2,
            "resolved_reference_count": expected_resolved,
            "missing_reference_count": expected_missing,
            "invalid_coordinate_reference_count": 0,
        }
    ]
    assert str(way_id) in str(error.value)
    assert not output.exists()


def test_build_pilot_xml_rejects_highway_way_with_no_node_references(tmp_path):
    source = tmp_path / "empty-way.osm"
    output = tmp_path / "empty-way.osm.xml"
    way_id = 203
    _write_way_fixture(
        source,
        {},
        [(way_id, [], {"highway": "residential"})],
    )

    parsed_geometry = []

    class GeometryCapture(pilot.osmium.SimpleHandler):
        def way(self, way):
            parsed_geometry.append(_inspect_way_geometry(way))

    reader = pilot.osmium.io.Reader(str(source))
    pilot.osmium.apply(reader, GeometryCapture())
    reader.close()

    assert parsed_geometry == [([], [], 0, 0, 0, "invalid_geometry", None)]
    reference_count, missing_count, invalid_count = parsed_geometry[0][2:5]
    assert reference_count - missing_count - invalid_count == 0

    with pytest.raises(
        PilotExtractionError,
        match="authoritative extraction aborted",
    ) as error:
        pilot._build_pilot_xml(source, box(0.0, 0.0, 1.0, 1.0), output)

    diagnostics = error.value.diagnostics
    assert diagnostics["invalid_geometry_count"] == 1
    assert diagnostics["invalid_geometry_way_ids"] == [way_id]
    assert diagnostics["missing_node_reference_count"] == 0
    assert diagnostics["invalid_node_coordinate_count"] == 0
    assert diagnostics["incomplete_way_details"] == []
    assert str(way_id) in str(error.value)
    assert not output.exists()


def test_build_pilot_xml_reports_invalid_coordinates_for_way(
    tmp_path,
    monkeypatch,
):
    source = tmp_path / "invalid-coordinate.osm"
    output = tmp_path / "invalid-coordinate.osm.xml"
    way_id = 204
    _write_way_fixture(
        source,
        {
            1: (85.30, 27.7, {}),
            2: (85.31, 27.7, {}),
        },
        [(way_id, [1, 2], {"highway": "residential"})],
    )

    real_apply = pilot.osmium.apply

    def apply_with_invalid_location(reader, *handlers):
        if len(handlers) != 2:
            return real_apply(reader, *handlers)

        locations, pilot_handler = handlers

        class InvalidLocationAdapter(pilot.osmium.SimpleHandler):
            def way(self, way):
                refs = []
                for ref in way.nodes:
                    location = ref.location
                    if ref.ref == 1:
                        location = SimpleNamespace(
                            valid=lambda: True,
                            lon=181.0,
                            lat=27.7,
                        )
                    refs.append(
                        SimpleNamespace(ref=ref.ref, location=location)
                    )
                pilot_handler.way(
                    SimpleNamespace(
                        id=way.id,
                        tags=way.tags,
                        nodes=refs,
                    )
                )

        return real_apply(reader, locations, InvalidLocationAdapter())

    monkeypatch.setattr(pilot.osmium, "apply", apply_with_invalid_location)

    with pytest.raises(
        PilotExtractionError,
        match="authoritative extraction aborted",
    ) as error:
        pilot._build_pilot_xml(source, box(85.29, 27.69, 85.32, 27.71), output)

    diagnostics = error.value.diagnostics
    assert diagnostics["invalid_node_coordinate_count"] == 1
    assert diagnostics["ways_affected_by_invalid_coordinates"] == 1
    assert diagnostics["incomplete_way_details"] == [
        {
            "way_id": way_id,
            "reference_count": 2,
            "resolved_reference_count": 1,
            "missing_reference_count": 0,
            "invalid_coordinate_reference_count": 1,
        }
    ]
    assert diagnostics["invalid_geometry_count"] == 0
    assert str(way_id) in str(error.value)
    assert not output.exists()


def test_incomplete_way_geometry_is_a_hard_failure_with_accounting():
    diagnostics = {
        "missing_node_reference_count": 2,
        "ways_affected_by_missing_locations": 1,
        "ways_skipped_missing_locations": 1,
        "invalid_node_coordinate_count": 0,
        "invalid_geometry_count": 0,
        "ways_skipped_invalid_geometry": 0,
        "incomplete_way_details": [
            {
                "way_id": 45,
                "reference_count": 2,
                "resolved_reference_count": 0,
                "missing_reference_count": 2,
                "invalid_coordinate_reference_count": 0,
            }
        ],
    }

    with pytest.raises(
        PilotExtractionError,
        match="authoritative extraction aborted",
    ) as error:
        _assert_complete_way_geometry(diagnostics)

    assert error.value.diagnostics == diagnostics
