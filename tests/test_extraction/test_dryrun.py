"""Tests for the M2-U1 dry-run extraction plan (tmp project, tiny inputs)."""

import hashlib
import json

from traffic_twin.extraction.dryrun import (
    build_extraction_plan,
    load_manifest,
    render_plan_text,
)

PBF_BYTES = b"synthetic-pbf-bytes-for-dryrun-test"
BOUNDARY_DOC = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"DISTRICT": "TEST", "GaPa_NaPa": "Test City"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[85.30, 27.70], [85.31, 27.70], [85.31, 27.71], [85.30, 27.71], [85.30, 27.70]]],
            },
        }
    ],
}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _project(tmp_path, *, pbf_bytes=PBF_BYTES, boundary_sha=None, write_pbf=True):
    boundary_path = tmp_path / "boundaries" / "test.geojson"
    boundary_path.parent.mkdir(parents=True)
    boundary_bytes = json.dumps(BOUNDARY_DOC).encode("utf-8")
    boundary_path.write_bytes(boundary_bytes)
    boundary_sha = boundary_sha or _sha(boundary_bytes)
    pbf_path = tmp_path / "osm" / "nepal-latest.osm.pbf"
    pbf_path.parent.mkdir(parents=True)
    if write_pbf:
        pbf_path.write_bytes(pbf_bytes)
    manifest_path = tmp_path / "MANIFEST.csv"
    manifest_path.write_text(
        "asset_id,relative_path,size_bytes,sha256,source_url,licence,redistribution_allowed,acquired_date,used_by_milestone\n"
        f"osm_nepal_pbf,osm/nepal-latest.osm.pbf,{len(pbf_bytes)},{_sha(pbf_bytes)},,ODbL,yes,2026-12-10,M2 test\n"
        f"bagmati_boundary_geojson,boundaries/test.geojson,{len(boundary_bytes)},{_sha(boundary_bytes)},,CC BY 4.0,yes,2026-12-10,M2 test\n",
        encoding="utf-8",
    )
    config = {
        "schema_version": 1,
        "study_area": {
            "aoi_id": "test_aoi",
            "boundary": {
                "path": "boundaries/test.geojson",
                "feature_filter": {"DISTRICT": "TEST"},
                "sha256": boundary_sha,
                "geometry_crs": "OGC:CRS84",
            },
        },
        "coordinate_reference_systems": {"geographic": "EPSG:4326", "projected": "EPSG:32645"},
        "osm_extraction": {
            "network_type": "motor_vehicle",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
            "buffer_metres": 100,
            "tier": "L3_junction",
            "seed": 7,
            "output_dir": "data/generated/osm",
            "source_pbf_path": "osm/nepal-latest.osm.pbf",
            "audit_tags": ["lanes", "maxspeed"],
        },
    }
    return config, load_manifest(manifest_path)


def test_ready_plan_measures_area_in_metric_crs(tmp_path):
    config, manifest = _project(tmp_path)
    plan = build_extraction_plan(config, project_root=tmp_path, manifest=manifest)
    assert plan["status"] == "ready", plan["problems"]
    assert plan["problems"] == []
    # 0.01deg x 0.01deg near 27.7N is roughly 0.98 km x 1.11 km ~ 1.09 km^2 in EPSG:32645.
    assert 0.9 < plan["boundary"]["area_km2"] < 1.3
    assert plan["boundary"]["buffered_area_km2"] > plan["boundary"]["area_km2"]
    assert plan["boundary"]["sha256_matches"] is True
    assert plan["boundary"]["manifest_sha256_matches"] is True
    assert plan["source_pbf"]["sha256_matches"] is True
    assert plan["tier"] == "L3_junction" and plan["seed"] == 7
    text = render_plan_text(plan)
    assert "status: ready" in text and "test_aoi" in text


def test_missing_pbf_blocks_plan(tmp_path):
    config, manifest = _project(tmp_path, write_pbf=False)
    plan = build_extraction_plan(config, project_root=tmp_path, manifest=manifest)
    assert plan["status"] == "blocked"
    assert any("PBF missing" in p for p in plan["problems"])


def test_hash_mismatch_blocks_plan(tmp_path):
    config, manifest = _project(tmp_path, boundary_sha="0" * 64)
    plan = build_extraction_plan(config, project_root=tmp_path, manifest=manifest)
    assert plan["status"] == "blocked"
    assert any("config pin" in p for p in plan["problems"])


def test_unverified_hashes_reported_not_matching(tmp_path):
    config, manifest = _project(tmp_path)
    plan = build_extraction_plan(config, project_root=tmp_path, manifest=manifest, verify_hashes=False)
    assert plan["boundary"]["sha256_matches"] is None
    assert plan["provenance"]["hashes_verified"] is False
