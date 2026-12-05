"""Tests for the versioned extraction manifest contract."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from traffic_twin.extraction.manifest import (
    MANIFEST_SCHEMA_VERSION,
    DerivedOutput,
    ExtractionManifest,
    ExtractionPolicy,
    GraphDimensions,
    ManifestError,
    MetricValue,
    PublicationRecord,
    SourceFileIdentity,
    build_manifest,
    canonical_json,
    utc_now,
)

HEX = "a" * 64
HEX_B = "b" * 64
MD5 = "c" * 32


def _sources() -> dict[str, SourceFileIdentity]:
    return {
        "pbf": SourceFileIdentity(
            role="pbf",
            name="nepal-latest.osm.pbf",
            size_bytes=415_262_907,
            sha256=HEX,
            md5=MD5,
            source_url="https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf",
        ),
        "boundary": SourceFileIdentity(
            role="boundary",
            name="bagmati.geojson",
            size_bytes=1_234_567,
            sha256=HEX_B,
            source_url="https://localboundries.oknp.org/data/local-level/bagmati.geojson",
        ),
    }


def _policy(**overrides) -> ExtractionPolicy:
    values = dict(
        policy_id="kathmandu_mixed_motor_vehicle_v1",
        network_type="motor_vehicle",
        simplify=True,
        retain_all=True,
        truncate_by_edge=True,
        preserve_access_tags=("access", "motor_vehicle"),
        custom_filter=None,
    )
    values.update(overrides)
    return ExtractionPolicy(**values)


def _manifest(**overrides) -> ExtractionManifest:
    values = dict(
        run_id="run01",
        created_utc="2026-12-05T10:00:00.000000Z",
        generator={"tool": "traffic_twin.extraction", "version": "0.1", "python": "3.12.10"},
        git={"revision": "2515495", "working_tree_dirty": False},
        study_area={
            "name": "Kathmandu Metropolitan City",
            "osm_relation_id": 12394677,
            "crs_geographic": "EPSG:4326",
            "crs_projected": "EPSG:32645",
            "area_km2": {"value": 49.474625, "origin": "measured", "unit": "km2"},
        },
        sources=_sources(),
        config={
            "path": "configs/network/network.yaml",
            "sha256": HEX,
            "policy_id": "kathmandu_mixed_motor_vehicle_v1",
        },
        policy=_policy(),
        parameters={"max_extraction_seconds": 900},
        outputs=(
            DerivedOutput(
                kind="graphml",
                relative_path="datasets/processed/pilot/graph.graphml",
                size_bytes=1024,
                sha256=HEX,
            ),
        ),
        graph=GraphDimensions(
            node_count=10,
            directed_edge_count=12,
            weak_component_count=1,
            largest_weak_component_nodes=10,
        ),
        metrics={"selected_way_count": MetricValue(value=7, origin="measured")},
        publication=PublicationRecord(
            status="published", completed_utc="2026-12-05T10:05:00.000000Z"
        ),
    )
    values.update(overrides)
    return ExtractionManifest(**values)


# -- construction and defaults ------------------------------------------------


def test_manifest_round_trips_through_json() -> None:
    manifest = _manifest()
    restored = ExtractionManifest.from_json(manifest.to_json())
    assert restored.as_dict() == manifest.as_dict()


def test_schema_version_is_pinned_and_reported() -> None:
    payload = _manifest().as_dict()
    assert payload["schema_version"] == MANIFEST_SCHEMA_VERSION == 1


def test_unknown_top_level_key_is_rejected() -> None:
    payload = _manifest().as_dict()
    payload["surprise"] = True
    with pytest.raises(ManifestError, match="unknown keys: surprise"):
        ExtractionManifest.from_dict(payload)


def test_unknown_nested_key_is_rejected() -> None:
    payload = _manifest().as_dict()
    payload["policy"]["truck_policy"] = "yes"
    with pytest.raises(ManifestError, match="policy has unknown keys"):
        ExtractionManifest.from_dict(payload)


def test_unsupported_schema_version_is_rejected() -> None:
    payload = _manifest().as_dict()
    payload["schema_version"] = 2
    with pytest.raises(ManifestError, match="schema_version must be 1"):
        ExtractionManifest.from_dict(payload)


def test_boolean_schema_version_is_not_accepted_as_integer() -> None:
    payload = _manifest().as_dict()
    payload["schema_version"] = True
    with pytest.raises(ManifestError, match="schema_version must be 1"):
        ExtractionManifest.from_dict(payload)


def test_run_id_must_be_ascii_alphanumeric() -> None:
    with pytest.raises(ManifestError, match="run_id"):
        _manifest(run_id="run-01")
    with pytest.raises(ManifestError, match="run_id"):
        _manifest(run_id=" ")


def test_created_utc_must_be_iso_utc() -> None:
    with pytest.raises(ManifestError, match="ISO-8601 UTC"):
        _manifest(created_utc="2026-12-05 10:00:00")
    with pytest.raises(ManifestError, match="ISO-8601 UTC"):
        _manifest(created_utc="2026-12-05T10:00:00+05:45")


def test_utc_now_is_parseable() -> None:
    value = utc_now()
    parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ")
    assert parsed.tzinfo is None
    assert value.endswith("Z")


# -- source identity ----------------------------------------------------------


def test_zero_byte_source_is_rejected() -> None:
    with pytest.raises(ManifestError, match="zero bytes"):
        SourceFileIdentity(role="pbf", name="x.pbf", size_bytes=0, sha256=HEX)


def test_source_digest_must_be_lowercase_hex64() -> None:
    with pytest.raises(ManifestError, match="64-character hex"):
        SourceFileIdentity(role="pbf", name="x.pbf", size_bytes=1, sha256="A" * 64)


def test_source_role_is_restricted() -> None:
    with pytest.raises(ManifestError, match="source role"):
        SourceFileIdentity(role="shapefile", name="x", size_bytes=1, sha256=HEX)


def test_missing_source_role_is_rejected() -> None:
    sources = _sources()
    del sources["boundary"]
    with pytest.raises(ManifestError, match="missing required roles: boundary"):
        _manifest(sources=sources)


def test_source_role_must_match_its_key() -> None:
    sources = _sources()
    sources["pbf"] = SourceFileIdentity(
        role="boundary", name="bagmati.geojson", size_bytes=10, sha256=HEX
    )
    with pytest.raises(ManifestError, match="declares role"):
        _manifest(sources=sources)


def test_checksum_status_distinguishes_verified_from_unpinned() -> None:
    verified = SourceFileIdentity(
        role="pbf", name="x.pbf", size_bytes=1, sha256=HEX, checksum_status="verified"
    )
    unpinned = SourceFileIdentity(
        role="pbf", name="x.pbf", size_bytes=1, sha256=HEX, checksum_status="unpinned"
    )
    assert verified.checksum_status != unpinned.checksum_status
    with pytest.raises(ManifestError, match="checksum_status"):
        SourceFileIdentity(
            role="pbf", name="x.pbf", size_bytes=1, sha256=HEX, checksum_status="probably"
        )


# -- policy -------------------------------------------------------------------


def test_policy_preserves_declared_settings_verbatim() -> None:
    payload = _policy(simplify=False).as_dict()
    assert payload["simplify"] is False
    assert payload["preserve_access_tags"] == ["access", "motor_vehicle"]
    assert payload["custom_filter"] is None


def test_policy_rejects_empty_and_duplicate_access_tags() -> None:
    with pytest.raises(ManifestError, match="must not be empty"):
        _policy(preserve_access_tags=())
    with pytest.raises(ManifestError, match="duplicates"):
        _policy(preserve_access_tags=("access", "access"))


def test_policy_flags_must_be_real_booleans() -> None:
    with pytest.raises(ManifestError, match="simplify must be a boolean"):
        _policy(simplify="true")  # type: ignore[arg-type]


# -- outputs ------------------------------------------------------------------


def test_output_path_must_be_relative_posix() -> None:
    with pytest.raises(ManifestError, match="project-relative"):
        DerivedOutput(kind="graphml", relative_path="/abs/graph.graphml", size_bytes=1, sha256=HEX)
    with pytest.raises(ManifestError, match="escape the project"):
        DerivedOutput(kind="graphml", relative_path="a/../../b.graphml", size_bytes=1, sha256=HEX)
    with pytest.raises(ManifestError, match="forward slashes"):
        DerivedOutput(kind="graphml", relative_path="a\\b.graphml", size_bytes=1, sha256=HEX)


def test_duplicate_output_paths_are_rejected() -> None:
    output = DerivedOutput(
        kind="graphml", relative_path="a/graph.graphml", size_bytes=1, sha256=HEX
    )
    with pytest.raises(ManifestError, match="must not repeat"):
        _manifest(outputs=(output, output))


# -- graph dimensions and publication ----------------------------------------


def test_graph_dimensions_reject_impossible_values() -> None:
    with pytest.raises(ManifestError, match="cannot exceed node_count"):
        GraphDimensions(
            node_count=3,
            directed_edge_count=1,
            weak_component_count=1,
            largest_weak_component_nodes=4,
        )
    with pytest.raises(ManifestError, match="at least one weak component"):
        GraphDimensions(
            node_count=3,
            directed_edge_count=1,
            weak_component_count=0,
            largest_weak_component_nodes=0,
        )


def test_negative_counts_are_rejected() -> None:
    with pytest.raises(ManifestError, match="non-negative integer"):
        GraphDimensions(
            node_count=-1,
            directed_edge_count=0,
            weak_component_count=0,
            largest_weak_component_nodes=0,
        )


def test_published_publication_requires_timestamp_and_graph() -> None:
    with pytest.raises(ManifestError, match="must carry completed_utc"):
        PublicationRecord(status="published")
    with pytest.raises(ManifestError, match="must record graph dimensions"):
        _manifest(graph=None)


def test_staged_publication_is_the_default() -> None:
    manifest = build_manifest(
        run_id="run02",
        generator={"tool": "t", "version": "1", "python": "3.12"},
        git={"revision": None, "working_tree_dirty": None},
        study_area={
            "name": "Kathmandu Metropolitan City",
            "osm_relation_id": 12394677,
            "crs_geographic": "EPSG:4326",
            "crs_projected": "EPSG:32645",
        },
        sources=_sources(),
        config={"path": "configs/network/network.yaml", "sha256": HEX, "policy_id": "p"},
        policy=_policy(),
        parameters={"max_extraction_seconds": 900},
    )
    assert manifest.publication.status == "staged"
    assert manifest.outputs == ()
    assert manifest.graph is None


# -- metrics ------------------------------------------------------------------


def test_not_available_metric_cannot_carry_a_value() -> None:
    with pytest.raises(ManifestError, match="must not carry a value"):
        MetricValue(value=5, origin="not_available")


def test_metric_origins_are_restricted() -> None:
    with pytest.raises(ManifestError, match="metric origin"):
        MetricValue(value=5, origin="guessed")


def test_metric_round_trip_keeps_origin_and_unit() -> None:
    payload = _manifest(
        metrics={
            "area_km2": MetricValue(value=49.474625, origin="measured", unit="km2"),
            "lane_count": MetricValue(
                value=2, origin="inferred", note="configured default, not observed"
            ),
        }
    ).as_dict()
    restored = ExtractionManifest.from_dict(payload)
    assert restored.metrics["area_km2"].origin == "measured"
    assert restored.metrics["lane_count"].origin == "inferred"
    assert restored.metrics["area_km2"].unit == "km2"


def test_metric_rejects_nan() -> None:
    with pytest.raises(ManifestError, match="NaN"):
        MetricValue(value=float("nan"), origin="measured")


# -- determinism and atomic write --------------------------------------------


def test_fingerprint_ignores_volatile_timestamps() -> None:
    first = _manifest()
    second = _manifest(
        created_utc="2026-12-06T11:11:11.000000Z",
        publication=PublicationRecord(
            status="published", completed_utc="2026-12-06T11:12:00.000000Z"
        ),
    )
    assert first.fingerprint() == second.fingerprint()


def test_fingerprint_changes_with_content() -> None:
    first = _manifest()
    second = _manifest(
        outputs=(
            DerivedOutput(
                kind="graphml",
                relative_path="datasets/processed/pilot/other.graphml",
                size_bytes=1024,
                sha256=HEX,
            ),
        )
    )
    assert first.fingerprint() != second.fingerprint()


def test_canonical_json_is_key_order_independent() -> None:
    assert canonical_json({"b": 1, "a": 2}) == canonical_json({"a": 2, "b": 1})


def test_write_is_atomic_and_leaves_no_temporary_files(tmp_path) -> None:
    manifest = _manifest()
    destination = tmp_path / "nested" / "manifest.json"
    written = manifest.write(destination)
    assert written == destination
    assert ExtractionManifest.read(destination).as_dict() == manifest.as_dict()
    assert [item.name for item in destination.parent.iterdir()] == ["manifest.json"]


def test_read_reports_missing_file_clearly(tmp_path) -> None:
    with pytest.raises(ManifestError, match="cannot read manifest"):
        ExtractionManifest.read(tmp_path / "absent.json")


def test_invalid_json_is_reported_as_manifest_error() -> None:
    with pytest.raises(ManifestError, match="not valid JSON"):
        ExtractionManifest.from_json("{not json")


def test_serialized_json_is_stable_across_runs() -> None:
    manifest = _manifest()
    assert manifest.to_json() == json.dumps(
        manifest.as_dict(), indent=2, sort_keys=True
    ) + "\n"
    assert manifest.to_json() == _manifest().to_json()
