import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import networkx as nx
import pytest
from shapely.geometry import Polygon

from scripts import extract_osm_pilot as pilot
from scripts.extract_osm_pilot import PilotExtractionError


def _independent_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write_file_index_source(path):
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<osm version="0.6">'
        '<node id="1" lon="85.30" lat="27.70"/>'
        '<node id="2" lon="85.31" lat="27.70"/>'
        '<way id="9001"><nd ref="1"/><nd ref="2"/>'
        '<tag k="highway" v="residential"/></way>'
        '</osm>',
        encoding="utf-8",
    )


def _install_invalid_location_adapter(monkeypatch):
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
                    SimpleNamespace(id=way.id, tags=way.tags, nodes=refs)
                )

        return real_apply(reader, locations, InvalidLocationAdapter())

    monkeypatch.setattr(pilot.osmium, "apply", apply_with_invalid_location)


def test_extract_pilot_uses_policy_flow_and_records_distinct_metadata(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "pilot-output"
    boundary_path = tmp_path / "synthetic-boundary.geojson"
    pbf_path = tmp_path / "synthetic-nepal.osm.pbf"
    pbf_path.write_bytes(b"synthetic-pinned-pbf")
    boundary_path.write_bytes(b"synthetic-boundary")

    polygon = Polygon([
        (85.29, 27.69),
        (85.31, 27.69),
        (85.31, 27.71),
        (85.29, 27.71),
        (85.29, 27.69),
    ])

    settings = {
        "provider": "OpenStreetMap",
        "network_type": "motor_vehicle",
        "road_selection_policy": "kathmandu_mixed_motor_vehicle_v1",
        "simplify": True,
        "retain_all": True,
        "truncate_by_edge": True,
        "custom_filter": None,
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
    }

    graph = nx.MultiDiGraph()
    graph.graph["created_date"] = "synthetic-test-date"
    graph.add_node(1, x=85.30, y=27.70)
    graph.add_node(
        2,
        x=85.301,
        y=27.70,
        highway="traffic_signals",
    )
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=9001,
        length=100.0,
        highway="residential",
        access="private",
        motor_vehicle="private",
        lanes="2",
        maxspeed="30",
        traffic_twin_policy_id="kathmandu_mixed_motor_vehicle_v1",
        traffic_twin_included_in_general_road_graph="true",
        traffic_twin_is_area_feature="false",
        traffic_twin_effective_access_key="motor_vehicle",
        traffic_twin_effective_access_value="private",
        traffic_twin_effective_access_status="restricted",
        traffic_twin_routing_access_status="restricted_access",
        traffic_twin_routing_scope="general_road_candidate",
        traffic_twin_vehicle_specific_access_json="{}",
        traffic_twin_conditional_access_json="{}",
    )

    calls = []

    def fake_load_polygon(path, *, snapshot_path, aoi="kmc_pilot"):
        assert path == boundary_path
        boundary_bytes = path.read_bytes()
        snapshot_path.write_bytes(boundary_bytes)
        digest = hashlib.sha256(boundary_bytes).hexdigest()
        return polygon, 49.475, digest

    def fake_load_settings(config_path):
        assert config_path.read_bytes() == (
            pilot.ROOT / "configs/network/network.yaml"
        ).read_bytes()
        return settings

    def fake_verify_snapshot(path):
        assert path == pbf_path
        return hashlib.md5(path.read_bytes()).hexdigest(), pilot._sha256_file(path)

    def fake_build_source_xml(pbf_path, active_polygon, xml_path):
        calls.append("build_source_xml")
        expected_polygon = pilot._buffer_polygon(polygon, settings.get("buffer_metres", 500))
        assert active_polygon.equals(expected_polygon)
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        xml_path.write_text("synthetic-source-xml", encoding="utf-8")
        return {
            "included_node_count": 12,
            "selected_way_count": 7,
            "traffic_signal_node_count": 1,
            "missing_node_reference_count": 0,
            "ways_affected_by_missing_locations": 0,
            "ways_skipped_missing_locations": 0,
            "invalid_node_coordinate_count": 0,
            "ways_affected_by_invalid_coordinates": 0,
            "invalid_geometry_count": 0,
            "ways_skipped_invalid_geometry": 0,
            "ways_without_indexed_locations": 0,
            "incomplete_way_details": [],
            "incomplete_way_details_truncated": False,
            "invalid_geometry_way_ids": [],
            "invalid_geometry_way_ids_truncated": False,
        }

    def fake_build_policy_xml(source_xml_path, filtered_xml_path):
        calls.append("build_policy_xml")
        assert source_xml_path.name == "pilot.osm.xml"
        assert source_xml_path.read_text(encoding="utf-8") == (
            "synthetic-source-xml"
        )
        filtered_xml_path.write_text(
            "synthetic-policy-filtered-xml",
            encoding="utf-8",
        )
        return {
            "policy_id": "kathmandu_mixed_motor_vehicle_v1",
            "source_way_count": 7,
            "included_way_count": 5,
            "excluded_way_count": 2,
            "retained_node_count": 10,
            "retained_traffic_signal_node_count": 1,
            "exclusion_reason_counts": {
                "non_motor_highway_class": 2,
            },
            "effective_access_status_counts": {
                "allowed": 2,
                "restricted": 1,
                "unspecified": 2,
            },
            "routing_access_status_counts": {
                "explicitly_allowed": 2,
                "restricted_access": 1,
                "default_rules_required": 2,
            },
            "routing_scope_counts": {
                "general_road_candidate": 5,
                "not_in_general_road_graph": 2,
            },
        }

    def fake_load_policy_graph(filtered_xml_path, active_settings):
        calls.append("load_policy_graph")
        assert filtered_xml_path.name == "pilot.policy.osm.xml"
        assert filtered_xml_path.read_text(encoding="utf-8") == (
            "synthetic-policy-filtered-xml"
        )
        assert active_settings is settings
        return graph.copy()

    def fake_truncate(active_graph, active_polygon, *, settings):
        calls.append("truncate_graph")
        expected_polygon = pilot._buffer_polygon(polygon, settings.get("buffer_metres", 500))
        assert active_polygon.equals(expected_polygon)
        assert settings is active_settings_placeholder[0]
        return active_graph

    active_settings_placeholder = [settings]

    def fake_save_graphml(active_graph, filepath):
        assert active_graph.number_of_edges() == 1
        Path(filepath).write_bytes(b"synthetic-graphml")

    def fake_load_graphml(filepath):
        assert Path(filepath).read_bytes() == b"synthetic-graphml"
        return graph.copy()

    monkeypatch.setattr(pilot, "_load_pilot_polygon", fake_load_polygon)
    monkeypatch.setattr(pilot, "_load_network_settings", fake_load_settings)
    monkeypatch.setattr(pilot, "_verify_snapshot", fake_verify_snapshot)
    monkeypatch.setattr(pilot, "_build_pilot_xml", fake_build_source_xml)
    monkeypatch.setattr(
        pilot,
        "_build_policy_filtered_xml",
        fake_build_policy_xml,
    )
    monkeypatch.setattr(
        pilot,
        "_load_policy_graph",
        fake_load_policy_graph,
    )
    monkeypatch.setattr(
        pilot,
        "_truncate_pilot_graph",
        fake_truncate,
    )
    monkeypatch.setattr(pilot.ox, "save_graphml", fake_save_graphml)
    monkeypatch.setattr(pilot.ox, "load_graphml", fake_load_graphml)
    monkeypatch.setattr(
        pilot,
        "_git_provenance",
        lambda: {
            "revision": "synthetic-revision",
            "working_tree_dirty": True,
        },
    )

    metadata = pilot.extract_pilot(
        boundary_path=boundary_path,
        output_dir=output_dir,
        pbf_path=pbf_path,
    )

    assert calls == [
        "build_source_xml",
        "build_policy_xml",
        "load_policy_graph",
        "truncate_graph",
    ]

    source_xml = output_dir / "pilot.osm.xml"
    filtered_xml = output_dir / "pilot.policy.osm.xml"

    assert source_xml.read_text(encoding="utf-8") == (
        "synthetic-source-xml"
    )
    assert filtered_xml.read_text(encoding="utf-8") == (
        "synthetic-policy-filtered-xml"
    )
    assert (output_dir / "drive.graphml").is_file()
    assert list(tmp_path.glob(".pilot-output.staging-*")) == []

    road_network = metadata["road_network"]

    # Source extraction counts remain distinct from policy counts.
    assert road_network["osm_xml_file"] == "pilot.osm.xml"
    assert road_network["osm_xml_included_node_count"] == 12
    assert road_network["osm_xml_selected_way_count"] == 7

    assert road_network["policy_id"] == (
        "kathmandu_mixed_motor_vehicle_v1"
    )
    assert road_network["policy_filtered_osm_xml_file"] == (
        "pilot.policy.osm.xml"
    )
    assert road_network["policy_source_way_count"] == 7
    assert road_network["policy_included_way_count"] == 5
    assert road_network["policy_excluded_way_count"] == 2
    assert road_network["policy_retained_node_count"] == 10
    assert road_network["policy_retained_traffic_signal_node_count"] == 1
    assert road_network["traffic_signal_node_count"] == 1
    assert metadata["completion_status"] == "success"
    assert metadata["sumo_readiness"] == {
        "status": "not_assessed",
        "sumo_ready": False,
    }
    assert metadata["geometry_completeness"] == {
        "status": "complete_for_candidate_highway_ways",
        "missing_node_reference_count": 0,
        "invalid_node_coordinate_count": 0,
        "invalid_geometry_count": 0,
        "ways_without_indexed_locations": 0,
        "authoritative": False,
    }

    provenance = metadata["provenance"]
    assert provenance["source_pbf"]["sha256"] == _independent_sha256(pbf_path)
    assert provenance["source_pbf"]["size_bytes"] == pbf_path.stat().st_size
    assert provenance["boundary"]["sha256"] == _independent_sha256(boundary_path)
    assert provenance["configuration"]["sha256"] == _independent_sha256(
        pilot.ROOT / "configs/network/network.yaml"
    )
    assert provenance["extraction_script"]["sha256"] == _independent_sha256(
        Path(pilot.__file__).resolve()
    )
    assert provenance["git"] == {
        "revision": "synthetic-revision",
        "working_tree_dirty": True,
    }
    assert provenance["artifacts"]["source_osm_xml_sha256"] == _independent_sha256(
        source_xml
    )
    assert provenance["artifacts"]["policy_osm_xml_sha256"] == _independent_sha256(
        filtered_xml
    )
    assert provenance["artifacts"]["graphml_sha256"] == _independent_sha256(
        output_dir / "drive.graphml"
    )

    assert road_network["policy_exclusion_reason_counts"] == {
        "non_motor_highway_class": 2,
    }
    assert road_network["policy_effective_access_status_counts"] == {
        "allowed": 2,
        "restricted": 1,
        "unspecified": 2,
    }
    assert road_network["policy_routing_access_status_counts"] == {
        "explicitly_allowed": 2,
        "restricted_access": 1,
        "default_rules_required": 2,
    }
    assert road_network["policy_routing_scope_counts"] == {
        "general_road_candidate": 5,
        "not_in_general_road_graph": 2,
    }

    persisted_metadata = json.loads(
        (output_dir / "metadata.json").read_text(encoding="utf-8")
    )
    assert persisted_metadata == metadata
    assert metadata["run_id"]
    assert (output_dir / "boundary.geojson").read_bytes() == boundary_path.read_bytes()
    assert (output_dir / "network-config.yaml").read_bytes() == (
        pilot.ROOT / "configs/network/network.yaml"
    ).read_bytes()


def _configure_successful_extract(tmp_path, monkeypatch, output_name):
    output_dir = tmp_path / output_name
    boundary_path = tmp_path / f"{output_name}-boundary.geojson"
    pbf_path = tmp_path / f"{output_name}.osm.pbf"
    boundary_path.write_bytes(b"synthetic-boundary-for-transaction-test")
    pbf_path.write_bytes(b"synthetic-pbf-for-transaction-test")
    polygon = Polygon([
        (85.29, 27.69),
        (85.31, 27.69),
        (85.31, 27.71),
        (85.29, 27.71),
        (85.29, 27.69),
    ])
    settings = {
        "network_type": "motor_vehicle",
        "simplify": False,
        "retain_all": True,
        "truncate_by_edge": True,
        "preserve_access_tags": ["access", "motor_vehicle"],
    }
    edge_annotations = {
        "traffic_twin_policy_id": "test-policy",
        "traffic_twin_included_in_general_road_graph": "true",
        "traffic_twin_is_area_feature": "false",
        "traffic_twin_effective_access_key": "motor_vehicle",
        "traffic_twin_effective_access_value": "yes",
        "traffic_twin_effective_access_status": "allowed",
        "traffic_twin_routing_access_status": "explicitly_allowed",
        "traffic_twin_routing_scope": "general_road_candidate",
        "traffic_twin_vehicle_specific_access_json": "{}",
        "traffic_twin_conditional_access_json": "{}",
    }
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=85.30, y=27.70)
    graph.add_node(2, x=85.301, y=27.70, highway="traffic_signals")
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=9001,
        highway="residential",
        length=100.0,
        access="yes",
        motor_vehicle="yes",
        lanes="2",
        maxspeed="30",
        **edge_annotations,
    )

    def fake_load_polygon(path, *, snapshot_path, aoi="kmc_pilot"):
        boundary_bytes = path.read_bytes()
        snapshot_path.write_bytes(boundary_bytes)
        return (
            polygon,
            49.475,
            hashlib.sha256(boundary_bytes).hexdigest(),
        )

    config_source = pilot.ROOT / "configs/network/network.yaml"

    def fake_load_settings(config_path):
        assert config_path.read_bytes() == config_source.read_bytes()
        return settings

    def fake_build_source_xml(_pbf_path, _polygon, xml_path):
        xml_path.write_bytes(b"<osm>source</osm>")
        return {
            "included_node_count": 2,
            "selected_way_count": 1,
            "traffic_signal_node_count": 1,
            "missing_node_reference_count": 0,
            "ways_affected_by_missing_locations": 0,
            "ways_skipped_missing_locations": 0,
            "invalid_node_coordinate_count": 0,
            "ways_affected_by_invalid_coordinates": 0,
            "invalid_geometry_count": 0,
            "ways_skipped_invalid_geometry": 0,
            "ways_without_indexed_locations": 0,
            "incomplete_way_details": [],
            "incomplete_way_details_truncated": False,
            "invalid_geometry_way_ids": [],
            "invalid_geometry_way_ids_truncated": False,
        }

    def fake_build_policy_xml(_source, policy_path):
        policy_path.write_bytes(b"<osm>policy</osm>")
        return {
            "policy_id": "test-policy",
            "source_way_count": 1,
            "included_way_count": 1,
            "excluded_way_count": 0,
            "retained_node_count": 2,
            "retained_traffic_signal_node_count": 1,
            "exclusion_reason_counts": {},
            "effective_access_status_counts": {"allowed": 1},
            "routing_access_status_counts": {"explicitly_allowed": 1},
            "routing_scope_counts": {"general_road_candidate": 1},
        }

    def fake_verify_snapshot(path):
        content = path.read_bytes()
        return hashlib.md5(content).hexdigest(), hashlib.sha256(content).hexdigest()

    monkeypatch.setattr(pilot, "_load_pilot_polygon", fake_load_polygon)
    monkeypatch.setattr(pilot, "_load_network_settings", fake_load_settings)
    monkeypatch.setattr(pilot, "_verify_snapshot", fake_verify_snapshot)
    monkeypatch.setattr(pilot, "_build_pilot_xml", fake_build_source_xml)
    monkeypatch.setattr(
        pilot,
        "_build_policy_filtered_xml",
        fake_build_policy_xml,
    )
    monkeypatch.setattr(pilot, "_load_policy_graph", lambda *_args: graph.copy())
    monkeypatch.setattr(
        pilot,
        "_truncate_pilot_graph",
        lambda active_graph, *_args, **_kwargs: active_graph,
    )
    monkeypatch.setattr(
        pilot.ox,
        "save_graphml",
        lambda _graph, filepath: Path(filepath).write_bytes(b"synthetic-graphml"),
    )
    monkeypatch.setattr(pilot.ox, "load_graphml", lambda _path: graph.copy())
    monkeypatch.setattr(
        pilot,
        "_git_provenance",
        lambda: {"revision": "synthetic", "working_tree_dirty": True},
    )

    return output_dir, boundary_path, pbf_path


def _run_configured_extract(output_dir, boundary_path, pbf_path, run_id="testrun"):
    return pilot.extract_pilot(
        boundary_path=boundary_path,
        output_dir=output_dir,
        pbf_path=pbf_path,
        _run_id=run_id,
    )


def test_manifest_generation_failure_cleans_only_owned_staging(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "manifest-generation-failure",
    )
    unrelated = output_dir.parent / ".manifest-generation-failure.staging-other"
    unrelated.mkdir()
    unrelated_marker = unrelated / ".traffic-twin-run-id"
    unrelated_marker.write_text("other-run", encoding="ascii")

    def fail_manifest(*_args, **_kwargs):
        raise RuntimeError("synthetic manifest generation failure")

    monkeypatch.setattr(pilot, "_write_completion_manifest", fail_manifest)

    with pytest.raises(RuntimeError, match="manifest generation failure"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".manifest-generation-failure.staging-testrun")) == []
    assert unrelated_marker.read_text(encoding="ascii") == "other-run"


def test_manifest_temporary_write_failure_cleans_staging(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "manifest-write-failure",
    )
    original_write_text = Path.write_text

    def fail_temporary_manifest(self, data, *args, **kwargs):
        if self.name == ".metadata.json.tmp":
            raise OSError("synthetic temporary manifest write failure")
        return original_write_text(self, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_temporary_manifest)

    with pytest.raises(OSError, match="temporary manifest write failure"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".manifest-write-failure.staging-*")) == []


def test_manifest_verification_failure_never_publishes(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "manifest-verification-failure",
    )

    def fail_verification(*_args, **_kwargs):
        raise PilotExtractionError("synthetic manifest verification failure")

    monkeypatch.setattr(pilot, "_verify_completion_manifest", fail_verification)

    with pytest.raises(PilotExtractionError, match="manifest verification failure"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".manifest-verification-failure.staging-*")) == []


def _fail_after_published_verification(
    monkeypatch,
    output_dir,
    marker_value,
):
    verify_manifest = pilot._verify_completion_manifest

    def fail_after_publish(directory, **kwargs):
        result = verify_manifest(directory, **kwargs)
        if directory == output_dir:
            marker_path = directory / pilot.RUN_MARKER_NAME
            if marker_value is None:
                marker_path.unlink()
            else:
                marker_path.write_text(marker_value, encoding="ascii")
            raise PilotExtractionError("synthetic post-publication failure")
        return result

    monkeypatch.setattr(pilot, "_verify_completion_manifest", fail_after_publish)


def test_current_run_cleans_its_failed_publication(tmp_path, monkeypatch):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "owned-publication",
    )
    _fail_after_published_verification(
        monkeypatch,
        output_dir,
        marker_value="testrun",
    )

    with pytest.raises(PilotExtractionError, match="post-publication failure"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".owned-publication.staging-*")) == []


@pytest.mark.parametrize(
    "marker_value",
    ["otherrun", "malformed run marker!", None],
)
def test_failed_publication_preserves_unowned_or_unmarked_destination(
    tmp_path,
    monkeypatch,
    marker_value,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "preserved-publication",
    )
    _fail_after_published_verification(
        monkeypatch,
        output_dir,
        marker_value=marker_value,
    )

    with pytest.raises(PilotExtractionError, match="could not be removed"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert output_dir.is_dir()
    assert (output_dir / "metadata.json").is_file()
    marker_path = output_dir / pilot.RUN_MARKER_NAME
    if marker_value is None:
        assert not marker_path.exists()
    else:
        assert marker_path.read_text(encoding="ascii") == marker_value
    assert list(tmp_path.glob(".preserved-publication.staging-*")) == []


def test_source_pbf_change_during_extraction_prevents_publication(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "pbf-change",
    )
    build_xml = pilot._build_pilot_xml

    def build_then_change_pbf(active_pbf, polygon, xml_path):
        counts = build_xml(active_pbf, polygon, xml_path)
        active_pbf.write_bytes(b"changed-pbf")
        return counts

    monkeypatch.setattr(pilot, "_build_pilot_xml", build_then_change_pbf)

    with pytest.raises(PilotExtractionError, match="PBF changed during extraction"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".pbf-change.staging-*")) == []


def test_final_rename_failure_cleans_staging_without_publishing(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "rename-failure",
    )
    original_rename = Path.rename

    def fail_publication(self, target):
        if Path(target) == output_dir:
            raise OSError("synthetic final rename failure")
        return original_rename(self, target)

    monkeypatch.setattr(Path, "rename", fail_publication)

    with pytest.raises(OSError, match="final rename failure"):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert not output_dir.exists()
    assert list(tmp_path.glob(".rename-failure.staging-*")) == []


def test_destination_race_preserves_appeared_directory(
    tmp_path,
    monkeypatch,
):
    output_dir, boundary_path, pbf_path = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "destination-race",
    )
    original_rename = Path.rename
    sentinel = output_dir / "another-run.txt"

    def create_destination_then_rename(self, target):
        if Path(target) == output_dir:
            output_dir.mkdir()
            sentinel.write_text("another run", encoding="utf-8")
        return original_rename(self, target)

    monkeypatch.setattr(Path, "rename", create_destination_then_rename)

    with pytest.raises((OSError, PilotExtractionError)):
        _run_configured_extract(output_dir, boundary_path, pbf_path)

    assert sentinel.read_text(encoding="utf-8") == "another run"
    assert list(tmp_path.glob(".destination-race.staging-*")) == []


def test_extract_pilot_refuses_existing_output_without_modifying_it(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "already-authoritative"
    output_dir.mkdir()
    sentinel = output_dir / "metadata.json"
    sentinel.write_text('{"completion_status":"success"}', encoding="utf-8")
    original = sentinel.read_bytes()

    def unexpected_input_access(*args, **kwargs):
        raise AssertionError("existing output must be rejected before input access")

    monkeypatch.setattr(pilot, "_load_pilot_polygon", unexpected_input_access)

    with pytest.raises(PilotExtractionError, match="refusing to overwrite"):
        pilot.extract_pilot(output_dir=output_dir)

    assert sentinel.read_bytes() == original


def test_failed_extraction_removes_only_its_staging_directory(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "failed-output"
    boundary_path = tmp_path / "synthetic-boundary.geojson"
    pbf_path = tmp_path / "synthetic-nepal.osm.pbf"
    pbf_path.write_bytes(b"synthetic-pbf")
    polygon = Polygon([
        (85.29, 27.69),
        (85.31, 27.69),
        (85.31, 27.71),
        (85.29, 27.71),
        (85.29, 27.69),
    ])

    def fake_load_polygon(_path, *, snapshot_path, aoi="kmc_pilot"):
        snapshot_path.write_bytes(b"synthetic boundary")
        return polygon, 49.475, hashlib.sha256(b"synthetic boundary").hexdigest()

    monkeypatch.setattr(pilot, "_load_pilot_polygon", fake_load_polygon)
    monkeypatch.setattr(
        pilot,
        "_load_network_settings",
        lambda _config_path: {},
    )
    monkeypatch.setattr(
        pilot,
        "_verify_snapshot",
        lambda _path: ("b" * 32, "c" * 64),
    )

    def write_source_then_fail(_pbf_path, _polygon, xml_path):
        xml_path.write_text("<osm/>", encoding="utf-8")
        return {}

    def fail_policy_stage(_source_path, _filtered_path):
        raise PilotExtractionError("synthetic policy failure")

    monkeypatch.setattr(pilot, "_build_pilot_xml", write_source_then_fail)
    monkeypatch.setattr(
        pilot,
        "_build_policy_filtered_xml",
        fail_policy_stage,
    )

    with pytest.raises(PilotExtractionError, match="synthetic policy failure"):
        pilot.extract_pilot(
            boundary_path=boundary_path,
            output_dir=output_dir,
            pbf_path=pbf_path,
        )

    assert not output_dir.exists()
    assert list(tmp_path.glob(".failed-output.staging-*")) == []


def test_incomplete_candidate_way_prevents_publication_and_preserves_unowned_dirs(
    tmp_path,
    monkeypatch,
):
    build_pilot_xml = pilot._build_pilot_xml
    output_dir, boundary_path, _ = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "incomplete-geometry",
    )
    source_path = tmp_path / "synthetic-incomplete.osm"
    source_path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<osm version="0.6">'
        '<node id="1" lon="85.0" lat="27.7"/>'
        '<way id="7001"><nd ref="1"/><nd ref="999"/>'
        '<tag k="highway" v="residential"/></way>'
        '</osm>',
        encoding="utf-8",
    )
    monkeypatch.setattr(pilot, "_build_pilot_xml", build_pilot_xml)

    unrelated = tmp_path / ".incomplete-geometry.staging-other"
    unrelated.mkdir()
    (unrelated / pilot.RUN_MARKER_NAME).write_text(
        "other",
        encoding="ascii",
    )
    sentinel = unrelated / "keep.txt"
    sentinel.write_text("preserve", encoding="utf-8")

    with pytest.raises(
        PilotExtractionError,
        match="authoritative extraction aborted",
    ) as error:
        pilot.extract_pilot(
            boundary_path=boundary_path,
            output_dir=output_dir,
            pbf_path=source_path,
            _run_id="incompleterun",
        )

    assert error.value.diagnostics["incomplete_way_details"][0]["way_id"] == 7001
    assert not output_dir.exists()
    assert list(tmp_path.glob(".incomplete-geometry.staging-incompleterun")) == []
    assert sentinel.read_text(encoding="utf-8") == "preserve"


def test_invalid_coordinates_prevent_publication_with_way_diagnostics(
    tmp_path,
    monkeypatch,
):
    build_pilot_xml = pilot._build_pilot_xml
    output_dir, boundary_path, _ = _configure_successful_extract(
        tmp_path,
        monkeypatch,
        "invalid-coordinate",
    )
    source_path = tmp_path / "synthetic-invalid-coordinate.osm"
    source_path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<osm version="0.6">'
        '<node id="1" lon="85.30" lat="27.7"/>'
        '<node id="2" lon="85.31" lat="27.7"/>'
        '<way id="7002"><nd ref="1"/><nd ref="2"/>'
        '<tag k="highway" v="residential"/></way>'
        '</osm>',
        encoding="utf-8",
    )
    monkeypatch.setattr(pilot, "_build_pilot_xml", build_pilot_xml)
    _install_invalid_location_adapter(monkeypatch)

    with pytest.raises(
        PilotExtractionError,
        match="authoritative extraction aborted",
    ) as error:
        pilot.extract_pilot(
            boundary_path=boundary_path,
            output_dir=output_dir,
            pbf_path=source_path,
            _run_id="invalidcoordinates",
        )

    assert error.value.diagnostics["invalid_node_coordinate_count"] == 1
    assert error.value.diagnostics["incomplete_way_details"] == [
        {
            "way_id": 7002,
            "reference_count": 2,
            "resolved_reference_count": 1,
            "missing_reference_count": 0,
            "invalid_coordinate_reference_count": 1,
        }
    ]
    assert not output_dir.exists()
    assert list(tmp_path.glob(".invalid-coordinate.staging-invalidcoordinates")) == []


@pytest.mark.parametrize(
    ("write_graphml", "expected_error"),
    [
        (True, "missing required attribute"),
        (False, "GraphML output is missing or empty"),
    ],
)
def test_incomplete_graphml_is_not_published(
    tmp_path,
    monkeypatch,
    write_graphml,
    expected_error,
):
    output_dir = tmp_path / "invalid-graph-output"
    boundary_path = tmp_path / "synthetic-boundary.geojson"
    pbf_path = tmp_path / "synthetic-nepal.osm.pbf"
    pbf_path.write_bytes(b"synthetic-pbf")
    polygon = Polygon([
        (85.29, 27.69),
        (85.31, 27.69),
        (85.31, 27.71),
        (85.29, 27.71),
        (85.29, 27.69),
    ])
    settings = {
        "network_type": "motor_vehicle",
        "simplify": False,
        "retain_all": True,
        "truncate_by_edge": True,
        "preserve_access_tags": ["access"],
    }
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=85.30, y=27.70)
    graph.add_node(2, x=85.301, y=27.70)
    graph.add_edge(1, 2, osmid=9001, highway="residential", length=10)

    def fake_load_polygon(_path, *, snapshot_path, aoi="kmc_pilot"):
        snapshot_path.write_bytes(b"synthetic boundary")
        return polygon, 49.475, hashlib.sha256(b"synthetic boundary").hexdigest()

    monkeypatch.setattr(pilot, "_load_pilot_polygon", fake_load_polygon)
    monkeypatch.setattr(
        pilot,
        "_load_network_settings",
        lambda _config_path: settings,
    )
    monkeypatch.setattr(
        pilot,
        "_verify_snapshot",
        lambda _path: ("b" * 32, "c" * 64),
    )

    def write_xml(_pbf_path, _polygon, xml_path):
        xml_path.write_text("<osm/>", encoding="utf-8")
        return {
            "included_node_count": 2,
            "selected_way_count": 1,
            "traffic_signal_node_count": 0,
            "missing_node_reference_count": 0,
            "ways_affected_by_missing_locations": 0,
            "ways_skipped_missing_locations": 0,
            "invalid_geometry_count": 0,
            "ways_skipped_invalid_geometry": 0,
        }

    def write_policy(_source_path, filtered_path):
        filtered_path.write_text("<osm/>", encoding="utf-8")
        return {"policy_id": "test"}

    monkeypatch.setattr(pilot, "_build_pilot_xml", write_xml)
    monkeypatch.setattr(pilot, "_build_policy_filtered_xml", write_policy)
    monkeypatch.setattr(pilot, "_load_policy_graph", lambda *_: graph.copy())
    monkeypatch.setattr(pilot, "_truncate_pilot_graph", lambda active, *_args, **_kwargs: active)
    def fake_save_graphml(_active, filepath):
        if write_graphml:
            Path(filepath).write_bytes(b"graph")

    monkeypatch.setattr(pilot.ox, "save_graphml", fake_save_graphml)
    monkeypatch.setattr(pilot.ox, "load_graphml", lambda _path: graph.copy())

    with pytest.raises(PilotExtractionError, match=expected_error):
        pilot.extract_pilot(
            boundary_path=boundary_path,
            output_dir=output_dir,
            pbf_path=pbf_path,
        )

    assert not output_dir.exists()
    assert not (output_dir / "metadata.json").exists()
    assert list(tmp_path.glob(".invalid-graph-output.staging-*")) == []


def test_timeout_cleanup_removes_only_matching_incomplete_output(tmp_path):
    output_dir = tmp_path / "timed-out-output"
    output_dir.mkdir()
    (output_dir / pilot.RUN_MARKER_NAME).write_text(
        "ownedrun",
        encoding="ascii",
    )

    pilot._cleanup_timed_out_publication(output_dir, "ownedrun")

    assert not output_dir.exists()


@pytest.mark.parametrize(
    "marker_value",
    ["anotherrun", "malformed run marker!", None],
)
def test_timeout_publication_cleanup_preserves_unowned_or_unmarked_output(
    tmp_path,
    marker_value,
):
    output_dir = tmp_path / "unowned-timed-out-output"
    output_dir.mkdir()
    sentinel = output_dir / "keep.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    marker_path = output_dir / pilot.RUN_MARKER_NAME
    if marker_value is not None:
        marker_path.write_text(marker_value, encoding="ascii")

    with pytest.raises(PilotExtractionError, match="refusing to remove"):
        pilot._cleanup_timed_out_publication(output_dir, "expectedrun")

    assert sentinel.read_text(encoding="utf-8") == "preserve"


@pytest.mark.parametrize(
    ("marker_value", "should_remove"),
    [
        ("expectedrun", True),
        ("anotherrun", False),
        ("malformed run marker!", False),
        (None, False),
    ],
)
def test_timeout_staging_cleanup_requires_matching_run_marker(
    tmp_path,
    marker_value,
    should_remove,
):
    staging_dir = tmp_path / ".pilot.staging-expectedrun"
    staging_dir.mkdir()
    marker_path = staging_dir / pilot.RUN_MARKER_NAME
    if marker_value is not None:
        marker_path.write_text(marker_value, encoding="ascii")

    if should_remove:
        pilot._cleanup_timed_out_staging(staging_dir, "expectedrun")
    else:
        with pytest.raises(PilotExtractionError, match="refusing to remove"):
            pilot._cleanup_timed_out_staging(staging_dir, "expectedrun")

    if should_remove:
        assert not staging_dir.exists()
    else:
        assert staging_dir.is_dir()


def test_timeout_cleanup_preserves_completed_output(tmp_path):
    output_dir = tmp_path / "completed-output"
    output_dir.mkdir()
    (output_dir / pilot.RUN_MARKER_NAME).write_text(
        "ownedrun",
        encoding="ascii",
    )
    (output_dir / "metadata.json").write_text(
        '{"completion_status":"success"}',
        encoding="utf-8",
    )

    pilot._cleanup_timed_out_publication(output_dir, "ownedrun")

    assert output_dir.is_dir()
    assert (output_dir / "metadata.json").is_file()


def test_sparse_file_array_worker_success_cleans_owned_scratch_after_exit(
    tmp_path,
    monkeypatch,
):
    run_id = f"fileindex{uuid4().hex}"
    monkeypatch.setattr(pilot.tempfile, "gettempdir", lambda: str(tmp_path))
    index_dir = pilot._create_index_scratch_dir(run_id)
    output_dir = tmp_path / "published-file-index"
    output_dir.mkdir()
    (output_dir / pilot.RUN_MARKER_NAME).write_text(run_id, encoding="ascii")
    (output_dir / "metadata.json").write_text(
        '{"completion_status":"success"}',
        encoding="utf-8",
    )
    staging_dir = pilot._staging_path(output_dir, run_id)
    staging_dir.mkdir()
    (staging_dir / pilot.RUN_MARKER_NAME).write_text(run_id, encoding="ascii")

    source_path = tmp_path / "file-index-source.osm"
    _write_file_index_source(source_path)
    index_path = index_dir / "node-locations.store"
    generated_xml = staging_dir / "pilot.osm.xml"
    worker_code = (
        "import json,sys\n"
        "from pathlib import Path\n"
        "from shapely.geometry import box\n"
        "from scripts import extract_osm_pilot as pilot\n"
        "counts=pilot._build_pilot_xml("
        "Path(sys.argv[1]),box(85.29,27.69,85.32,27.71),"
        "Path(sys.argv[2]),index_path=Path(sys.argv[3]))\n"
        "print(json.dumps(counts))"
    )

    try:
        completed = pilot._run_worker_process(
            [
                sys.executable,
                "-c",
                worker_code,
                str(source_path),
                str(generated_xml),
                str(index_path),
            ],
            cwd=pilot.ROOT,
            env=dict(os.environ),
            timeout=30,
        )

        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout)["selected_way_count"] == 1
        assert generated_xml.is_file()
        assert index_path.is_file()
        assert index_dir.parent == tmp_path
        assert index_dir != staging_dir
        assert pilot._cleanup_terminated_worker_run(
            index_dir,
            staging_dir,
            output_dir,
            run_id,
        ) == []
        assert not index_dir.exists()
        assert not staging_dir.exists()
        assert output_dir.is_dir()
        assert (output_dir / "metadata.json").is_file()
    finally:
        if index_dir.exists():
            pilot._remove_owned_directory(index_dir, run_id, "OSM index scratch directory")
        if staging_dir.exists():
            pilot._remove_owned_directory(staging_dir, run_id, "staging directory")


def test_timed_out_worker_is_waited_for_before_scratch_cleanup(
    tmp_path,
    monkeypatch,
    request,
):
    run_id = "timeoutworker"
    monkeypatch.setattr(
        pilot.tempfile,
        "gettempdir",
        lambda: str(tmp_path),
    )
    index_dir = pilot._create_index_scratch_dir(run_id)
    staging_dir = tmp_path / ".worker.staging-timeoutworker"
    staging_dir.mkdir()
    (staging_dir / pilot.RUN_MARKER_NAME).write_text(
        run_id,
        encoding="ascii",
    )
    unrelated_staging = tmp_path / ".worker.staging-other"
    unrelated_staging.mkdir()
    unrelated_sentinel = unrelated_staging / "keep.txt"
    unrelated_sentinel.write_text("preserve", encoding="utf-8")
    output_dir = tmp_path / "completed-worker-output"
    output_dir.mkdir()
    (output_dir / pilot.RUN_MARKER_NAME).write_text(
        run_id,
        encoding="ascii",
    )
    (output_dir / "metadata.json").write_text(
        '{"completion_status":"success"}',
        encoding="utf-8",
    )

    source_path = tmp_path / "timeout-worker-source.osm"
    _write_file_index_source(source_path)
    pid_file = tmp_path / "worker.pid"
    ready_file = tmp_path / "worker.ready"
    index_file = index_dir / "node-locations.store"
    worker_code = (
        "import os, pathlib, sys, threading\n"
        "from shapely.geometry import box\n"
        "from scripts import extract_osm_pilot as pilot\n"
        "ready=pathlib.Path(sys.argv[4])\n"
        "original_apply=pilot.osmium.apply\n"
        "apply_calls=[0]\n"
        "def apply_and_hold_index(reader,*handlers):\n"
        " result=original_apply(reader,*handlers)\n"
        " apply_calls[0]+=1\n"
        " if apply_calls[0]==2:\n"
        "  pathlib.Path(sys.argv[5]).write_text(str(os.getpid()),encoding='ascii')\n"
        "  ready.write_text('ready',encoding='ascii')\n"
        "  threading.Event().wait()\n"
        " return result\n"
        "pilot.osmium.apply=apply_and_hold_index\n"
        "pilot._build_pilot_xml("
        "pathlib.Path(sys.argv[1]),box(85.29,27.69,85.32,27.71),"
        "pathlib.Path(sys.argv[2]),index_path=pathlib.Path(sys.argv[3]))"
    )
    real_popen = subprocess.Popen
    workers = []

    def cleanup_owned_worker_paths():
        if workers and workers[0].poll() is None:
            pilot._terminate_worker_and_wait(workers[0])
        errors = pilot._cleanup_terminated_worker_run(
            index_dir,
            staging_dir,
            output_dir,
            run_id,
        )
        assert errors == []

    request.addfinalizer(cleanup_owned_worker_paths)

    def track_worker(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        original_communicate = process.communicate

        def wait_until_ready_then_timeout(timeout=None):
            if timeout is None:
                return original_communicate()
            deadline = time.monotonic() + 30
            while not ready_file.is_file():
                if process.poll() is not None:
                    stdout, stderr = original_communicate()
                    raise AssertionError(
                        "worker exited before the file-backed index was ready: "
                        f"{stdout}\n{stderr}"
                    )
                if time.monotonic() >= deadline:
                    raise AssertionError(
                        "worker did not signal file-backed index readiness"
                    )
                time.sleep(0.01)
            return original_communicate(timeout=0)

        process.communicate = wait_until_ready_then_timeout
        workers.append(process)
        return process

    monkeypatch.setattr(pilot.subprocess, "Popen", track_worker)
    with pytest.raises(subprocess.TimeoutExpired):
        pilot._run_worker_process(
            [
                sys.executable,
                "-c",
                worker_code,
                str(source_path),
                str(staging_dir / "pilot.osm.xml"),
                str(index_file),
                str(ready_file),
                str(pid_file),
            ],
            cwd=pilot.ROOT,
            env=dict(os.environ),
            timeout=30,
        )

    assert len(workers) == 1
    worker_pid = int(pid_file.read_text(encoding="utf-8"))
    assert ready_file.read_text(encoding="ascii") == "ready"
    assert workers[0].poll() is not None
    with pytest.raises(OSError):
        os.kill(worker_pid, 0)
    assert index_file.is_file()

    real_remove = pilot._remove_owned_directory

    def remove_only_after_parent_wait(directory, active_run_id, label):
        assert workers[0].poll() is not None
        with pytest.raises(OSError):
            os.kill(worker_pid, 0)
        return real_remove(directory, active_run_id, label)

    monkeypatch.setattr(pilot, "_remove_owned_directory", remove_only_after_parent_wait)
    assert pilot._cleanup_terminated_worker_run(
        index_dir,
        staging_dir,
        output_dir,
        run_id,
    ) == []

    assert not index_dir.exists()
    assert not staging_dir.exists()
    assert unrelated_sentinel.read_text(encoding="utf-8") == "preserve"
    assert output_dir.is_dir()
    assert (output_dir / "metadata.json").is_file()


def test_index_scratch_cleanup_failure_does_not_remove_completed_output(
    tmp_path,
    monkeypatch,
):
    run_id = "cleanupfailure"
    monkeypatch.setattr(pilot.tempfile, "gettempdir", lambda: str(tmp_path))
    index_dir = pilot._create_index_scratch_dir(run_id)
    staging_dir = tmp_path / ".worker.staging-cleanupfailure"
    staging_dir.mkdir()
    (staging_dir / pilot.RUN_MARKER_NAME).write_text(
        run_id,
        encoding="ascii",
    )
    output_dir = tmp_path / "completed-cleanup-output"
    output_dir.mkdir()
    (output_dir / "metadata.json").write_text(
        '{"completion_status":"success"}',
        encoding="utf-8",
    )

    real_remove = pilot._remove_owned_directory

    def fail_index_cleanup(directory, active_run_id, label):
        if directory == index_dir:
            raise PilotExtractionError("synthetic locked index")
        return real_remove(directory, active_run_id, label)

    monkeypatch.setattr(pilot, "_remove_owned_directory", fail_index_cleanup)
    errors = pilot._cleanup_terminated_worker_run(
        index_dir,
        staging_dir,
        output_dir,
        run_id,
    )

    assert len(errors) == 1
    assert "synthetic locked index" in errors[0]
    assert index_dir.is_dir()
    assert not staging_dir.exists()
    assert output_dir.is_dir()
    assert (output_dir / "metadata.json").is_file()
