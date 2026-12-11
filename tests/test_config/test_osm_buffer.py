"""Tests for the metric-CRS AOI buffer support in extract_osm_pilot.py."""

from __future__ import annotations

import math
from types import SimpleNamespace

import networkx as nx
import pytest
from pyproj import Transformer
from shapely.geometry import Point, box
from shapely import transform as shapely_transform
from shapely.validation import make_valid

import scripts.extract_osm_pilot as pilot
from scripts.extract_osm_pilot import (
    PilotExtractionError,
    _buffer_polygon,
    _graph_summary,
    _load_network_settings,
    _polygon_area_km2_epsg32645,
    _tag_aoi_classes,
    _validate_buffer_metres,
)

KMC_LON = 85.3240
KMC_LAT = 27.7172


def _core_box() -> box:
    """Small core polygon around Kathmandu (degrees)."""
    return box(
        KMC_LON - 0.002, KMC_LAT - 0.002, KMC_LON + 0.002, KMC_LAT + 0.002
    )


def _graph_with_nodes(node_specs):
    """Build a directed graph; node_specs: list of (node_id, lon, lat)."""
    graph = nx.MultiDiGraph()
    for node_id, lon, lat in node_specs:
        graph.add_node(node_id, x=lon, y=lat)
    return graph


def _edge_attr(graph, u, v):
    """Return the attribute dict for the (single) edge u->v."""
    return graph[u][v][0]


# --- Test 5: validation errors (rejected before any PBF I/O) ---


@pytest.mark.parametrize(
    "bad_value",
    [-1.0, -0.001, float("nan"), float("inf"), float("-inf"), "500", None, [100], 5000.001],
)
def test_validate_buffer_metres_rejects_invalid(bad_value) -> None:
    with pytest.raises(PilotExtractionError, match="buffer_metres"):
        _validate_buffer_metres(bad_value)


@pytest.mark.parametrize("good_value", [0, 0.0, 100, 500, 5000])
def test_validate_buffer_metres_accepts_valid(good_value) -> None:
    result = _validate_buffer_metres(good_value)
    assert isinstance(result, float)
    assert math.isfinite(result)
    assert 0.0 <= result <= 5000.0


def test_validation_happens_before_pbf_io(tmp_path, monkeypatch) -> None:
    """_validate_buffer_metres must raise before _verify_snapshot touches the PBF."""
    snapshot_touched = False

    def fake_verify_snapshot(path):
        nonlocal snapshot_touched
        snapshot_touched = True
        return ("md5", "sha256")

    monkeypatch.setattr(pilot, "_verify_snapshot", fake_verify_snapshot)
    monkeypatch.setattr(
        pilot,
        "_load_network_settings",
        lambda config_path=None: {
            "buffer_metres": -50,
            "network_type": "x",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
        },
    )
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    pbf = tmp_path / "nepal-latest.osm.pbf"
    pbf.write_bytes(b"not-a-pbf")

    with pytest.raises(PilotExtractionError, match="buffer_metres"):
        pilot.extract_pilot(
            output_dir=tmp_path / "out",
            boundary_path=boundary,
            pbf_path=pbf,
        )
    assert not snapshot_touched, "PBF must not be read when buffer_metres is invalid"


# --- Test 4: CLI > config > default precedence ---


def _calls_validate(calls):
    def fake(value):
        calls.append(value)
        raise PilotExtractionError("stopped after recording buffer_metres")

    return fake


def test_precedence_cli_overrides_config_overrides_default(tmp_path, monkeypatch) -> None:
    calls: list = []

    def fake_load_settings(config_path=None):
        return {
            "buffer_metres": 200.0,
            "network_type": "motor_vehicle",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
        }

    monkeypatch.setattr(pilot, "_load_network_settings", fake_load_settings)
    monkeypatch.setattr(pilot, "_validate_buffer_metres", _calls_validate(calls))
    monkeypatch.setattr(
        pilot, "_load_pilot_polygon", lambda *a, **k: (box(0, 0, 1, 1), 1.0, "digest")
    )
    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("{}", encoding="utf-8")
    pbf = tmp_path / "pbf.osm.pbf"
    pbf.write_bytes(b"x")

    # CLI=100 wins over config=200
    with pytest.raises(PilotExtractionError, match="stopped after recording"):
        pilot.extract_pilot(
            output_dir=tmp_path / "out",
            boundary_path=boundary,
            pbf_path=pbf,
            buffer_metres=100,
        )
    assert calls[-1] == 100.0

    calls.clear()
    # No CLI: config=200 used
    with pytest.raises(PilotExtractionError, match="stopped after recording"):
        pilot.extract_pilot(
            output_dir=tmp_path / "out2",
            boundary_path=boundary,
            pbf_path=pbf,
        )
    assert calls[-1] == 200.0

    calls.clear()
    # Neither CLI nor config key: default 500
    monkeypatch.setattr(
        pilot,
        "_load_network_settings",
        lambda config_path=None: {
            "network_type": "motor_vehicle",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
            # no buffer_metres key
        },
    )
    with pytest.raises(PilotExtractionError, match="stopped after recording"):
        pilot.extract_pilot(
            output_dir=tmp_path / "out3",
            boundary_path=boundary,
            pbf_path=pbf,
        )
    assert calls[-1] == 500.0


# --- Test 3: metric correctness ---


def test_buffer_distance_in_metres_matches_buffer_metres() -> None:
    core = _core_box()
    buffered = _buffer_polygon(core, 100.0)

    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    core_utm = shapely_transform(core, to_utm, interleaved=False)
    buffered_utm = shapely_transform(buffered, to_utm, interleaved=False)

    gap = buffered_utm.boundary.distance(core_utm.boundary)
    assert abs(gap - 100.0) <= 1.0, f"buffered boundary gap {gap} m != 100 m"


def test_degree_based_buffer_would_fail_metric_test() -> None:
    """A naive buffer in degrees does not produce a uniform metre offset."""
    core = _core_box()
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    core_utm = shapely_transform(core, to_utm, interleaved=False)

    # Degree-based buffer: ~100 m / 111320 m per degree
    deg_buffer = 100.0 / 111320.0
    buffered_deg = core.buffer(deg_buffer)
    buffered_deg_utm = shapely_transform(buffered_deg, to_utm, interleaved=False)
    gap_deg = buffered_deg_utm.boundary.distance(core_utm.boundary)

    assert abs(gap_deg - 100.0) > 5.0, (
        f"degree-based buffer should not give 100 m offset; got {gap_deg} m"
    )


# --- Test 1: buffer_metres == 0 reproduces pre-change behaviour ---


def test_buffer_metres_zero_returns_original_polygon() -> None:
    core = _core_box()
    assert _buffer_polygon(core, 0) is core


def test_tagging_with_zero_buffer_marks_everything_core() -> None:
    core = _core_box()
    graph = _graph_with_nodes(
        [
            (1, KMC_LON, KMC_LAT),        # deep inside core
            (2, KMC_LON + 0.001, KMC_LAT),  # inside core
            (3, KMC_LON + 0.01, KMC_LAT),   # outside core (and outside zero-width buffer)
        ]
    )
    graph.add_edge(1, 2, length=100.0)
    graph.add_edge(2, 3, length=100.0)

    tagged = _tag_aoi_classes(graph, core, core)  # buffer == core when buffer_metres=0
    assert tagged.nodes[1]["in_core"] is True
    assert tagged.nodes[2]["in_core"] is True
    assert tagged.nodes[3]["in_core"] is False
    assert _edge_attr(tagged, 1, 2)["aoi_class"] == "core"    # both in core
    assert _edge_attr(tagged, 2, 3)["aoi_class"] == "boundary"  # one in, one out


# --- Test 2: buffer_metres > 0 is a strict superset of core ---


def test_buffered_polygon_is_strict_superset_of_core() -> None:
    core = _core_box()
    buffered = _buffer_polygon(core, 100.0)

    assert buffered.covers(core)
    assert _polygon_area_km2_epsg32645(buffered) > _polygon_area_km2_epsg32645(core)
    assert make_valid(buffered).is_valid


def test_nodes_added_by_buffer_are_within_buffer_metres_of_core() -> None:
    core = _core_box()
    buffered = _buffer_polygon(core, 100.0)

    ring_lon = KMC_LON + 0.0025  # just outside the 0.002-wide core box
    ring_lat = KMC_LAT
    ring_point = Point(ring_lon, ring_lat)

    assert not core.covers(ring_point), "ring node must be outside core"
    assert buffered.covers(ring_point), "ring node must be inside buffered polygon"

    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    core_utm = shapely_transform(core, to_utm, interleaved=False)
    ring_utm = shapely_transform(ring_point, to_utm, interleaved=False)
    dist_to_core = core_utm.boundary.distance(ring_utm)
    assert dist_to_core <= 101.0, f"ring node {dist_to_core} m from core boundary"


# --- Test 6: tagging correctness ---


def test_aoi_class_tagging_boundary_buffer_core() -> None:
    core = _core_box()
    buffered = _buffer_polygon(core, 100.0)

    graph = _graph_with_nodes(
        [
            (1, KMC_LON, KMC_LAT),                # in core
            (2, KMC_LON + 0.0025, KMC_LAT),       # outside core, inside buffer
            (3, KMC_LON + 0.0005, KMC_LAT),       # in core
        ]
    )
    graph.add_edge(1, 2, length=100.0)   # core -> buffer: boundary
    graph.add_edge(1, 3, length=50.0)    # core -> core: core

    tagged = _tag_aoi_classes(graph, core, buffered)

    assert tagged.nodes[1]["in_core"] is True
    assert tagged.nodes[3]["in_core"] is True
    assert tagged.nodes[2]["in_core"] is False
    assert _edge_attr(tagged, 1, 2)["aoi_class"] == "boundary"
    assert _edge_attr(tagged, 1, 3)["aoi_class"] == "core"

    # buffer_edge: node 2 is deep in the ring, not within 1 m of the buffered edge.
    assert tagged.nodes[1]["buffer_edge"] is False
    assert tagged.nodes[2]["buffer_edge"] is False


# --- Test 7: config consumption (no dead keys) ---


def test_load_network_settings_consumes_buffer_metres() -> None:
    settings = _load_network_settings()
    assert "buffer_metres" in settings
    assert isinstance(settings["buffer_metres"], float)
    assert settings["buffer_metres"] == 500.0


def test_no_dead_config_keys_are_supported() -> None:
    """Every key the script reads from osm_extraction is present and consumed."""
    settings = _load_network_settings()
    supported = {
        "network_type",
        "simplify",
        "retain_all",
        "truncate_by_edge",
        "preserve_access_tags",
        "buffer_metres",
    }
    for key in supported:
        assert key in settings, f"osm_extraction.{key} is not consumed by the script"


# --- Test 8: manifest contains buffer fields ---


def test_manifest_buffer_fields_recorded(tmp_path, monkeypatch) -> None:
    """extract_pilot manifest records buffer_metres, areas, counts, WKT hash."""
    core = _core_box()
    buffered = _buffer_polygon(core, 100.0)

    captured: dict = {}

    def fake_load_settings(config_path=None):
        return {
            "buffer_metres": 100.0,
            "network_type": "motor_vehicle",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
            "preserve_access_tags": ["access", "vehicle"],
        }

    def fake_load_polygon(path, *, snapshot_path=None, aoi="kmc_pilot"):
        return core, _polygon_area_km2_epsg32645(core), "boundary-digest"

    def fake_verify_snapshot(path):
        return ("md5", "sha256")

    def fake_build_pilot_xml(pbf_path, polygon, xml_path, index_path=None):
        captured["polygon_passed"] = polygon
        return {
            "included_node_count": 2,
            "selected_way_count": 1,
            "missing_node_reference_count": 0,
            "ways_affected_by_missing_locations": 0,
            "ways_skipped_missing_locations": 0,
            "invalid_node_coordinate_count": 0,
            "ways_affected_by_invalid_coordinates": 0,
            "invalid_geometry_count": 0,
            "ways_skipped_invalid_geometry": 0,
            "ways_without_indexed_locations": 0,
            "incomplete_way_count": 0,
        }

    def fake_build_policy_filtered_xml(source_xml_path, filtered_xml_path):
        return {
            "policy_id": "pol1",
            "source_way_count": 1,
            "included_way_count": 1,
            "excluded_way_count": 0,
            "retained_node_count": 2,
            "retained_traffic_signal_node_count": 0,
            "exclusion_reason_counts": {},
            "effective_access_status_counts": {},
            "routing_access_status_counts": {},
            "routing_scope_counts": {},
        }

    graph = _graph_with_nodes(
        [
            (1, KMC_LON, KMC_LAT),                # in core
            (3, KMC_LON + 0.0005, KMC_LAT),       # in core
            (2, KMC_LON + 0.0025, KMC_LAT),       # outside core, inside buffer
        ]
    )
    graph.add_edge(1, 3, length=50.0)    # core -> core: core
    graph.add_edge(1, 2, length=100.0)   # core -> buffer: boundary

    def fake_load_policy_graph(filtered_xml_path, settings):
        return graph

    def fake_truncate_pilot_graph(graph, polygon, *, settings=None):
        return graph

    def fake_tag_aoi_classes(graph, core_polygon, buffered_polygon):
        return _tag_aoi_classes(graph, core_polygon, buffered_polygon)

    def fake_sha256_file(path):
        return "abc" * 20 + "d" * 4

    def fake_attribute_coverage(graph):
        return {}

    monkeypatch.setattr(pilot, "_load_network_settings", fake_load_settings)
    monkeypatch.setattr(pilot, "_load_pilot_polygon", fake_load_polygon)
    monkeypatch.setattr(pilot, "_verify_snapshot", fake_verify_snapshot)
    monkeypatch.setattr(pilot, "_build_pilot_xml", fake_build_pilot_xml)
    monkeypatch.setattr(
        pilot, "_build_policy_filtered_xml", fake_build_policy_filtered_xml
    )
    monkeypatch.setattr(pilot, "_load_policy_graph", fake_load_policy_graph)
    monkeypatch.setattr(pilot, "_truncate_pilot_graph", fake_truncate_pilot_graph)
    monkeypatch.setattr(pilot, "_tag_aoi_classes", fake_tag_aoi_classes)
    monkeypatch.setattr(pilot, "_sha256_file", fake_sha256_file)
    monkeypatch.setattr(
        pilot.attributes, "attribute_coverage", fake_attribute_coverage
    )
    monkeypatch.setattr(pilot.ox, "save_graphml", lambda g, filepath: None)
    monkeypatch.setattr(pilot.ox, "load_graphml", lambda filepath: graph)
    monkeypatch.setattr(
        pilot.graph_invariants,
        "assert_graph_invariants",
        lambda g: SimpleNamespace(as_dict=lambda: {}),
    )
    monkeypatch.setattr(pilot, "_validate_graphml_roundtrip", lambda *a, **k: None)

    captured_metadata = {}

    def fake_write_completion_manifest(output_dir, metadata):
        captured.update(metadata)

    monkeypatch.setattr(pilot, "_write_completion_manifest", fake_write_completion_manifest)
    monkeypatch.setattr(
        pilot, "_verify_completion_manifest", lambda *a, **k: captured
    )
    monkeypatch.setattr(pilot, "_require_output_file", lambda path, label: None)

    boundary = tmp_path / "boundary.geojson"
    boundary.write_text("{}", encoding="utf-8")
    pbf = tmp_path / "pbf.osm.pbf"
    pbf.write_bytes(b"x")

    metadata = pilot.extract_pilot(
        output_dir=tmp_path / "out",
        boundary_path=boundary,
        pbf_path=pbf,
    )

    buffer_section = metadata["buffer"]
    assert buffer_section["buffer_metres_used"] == 100.0
    assert buffer_section["core_polygon_area_km2_epsg32645"] > 0
    assert (
        buffer_section["buffered_polygon_area_km2_epsg32645"]
        > buffer_section["core_polygon_area_km2_epsg32645"]
    )
    assert buffer_section["core_node_count"] >= 2
    assert buffer_section["core_edge_count"] >= 1
    assert buffer_section["boundary_edge_count"] >= 1
    assert len(buffer_section["buffered_polygon_wkt_sha256"]) == 64

    # Polygon passed to XML build must be the buffered polygon
    assert captured["polygon_passed"].equals(buffered)
