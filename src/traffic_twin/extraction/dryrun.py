"""Dry-run extraction planning against the parameterized AOI config (M2-U1).

A dry run validates the network config, resolves the boundary and source PBF
paths, verifies SHA-256 hashes against ``assets/MANIFEST.csv`` (and the
boundary pin in the config), measures the AOI area in EPSG:32645, and prints
the full extraction plan. It extracts NOTHING and writes nothing unless an
explicit ``--output-json`` path inside the project is given.

Strategy (ADR 2026-12-10): offline only - pinned osmium sparse index ->
policy-filtered OSM XML -> OSMnx ``graph_from_xml`` on clipped extracts.
The whole Valley PBF is never loaded as dense Python objects.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from shapely import transform as shapely_transform
from shapely.geometry import MultiPolygon, Polygon

from traffic_twin.config import ConfigError, load_config, resolve_project_path
from traffic_twin.extraction.audit import DEFAULT_AUDIT_TAGS
from traffic_twin.extraction.boundary import (
    BoundaryError,
    load_boundary_geojson,
    parse_geometry,
    select_feature,
    validate_boundary,
)

DEFAULT_TIER = "L1_valley"
DEFAULT_SEED = 42
DEFAULT_OUTPUT_DIR = "data/generated/osm"
DEFAULT_PBF_ASSET_ID = "osm_nepal_pbf"
BOUNDARY_ASSET_ID = "bagmati_boundary_geojson"
OUTPUT_FILENAMES = {
    "graphml": "graph.graphml",
    "audit_report": "audit_report.json",
    "gap_register": "gap_register.csv",
    "extraction_manifest": "extraction_manifest.json",
}
MEMORY_NOTES = (
    "Offline strategy: osmium sparse node index, then policy-filtered XML clip, "
    "then OSMnx graph_from_xml on the clipped extract (16 GB RAM safe).",
    "The full Valley PBF is never loaded as dense Python objects; index/clip first.",
    "No Overpass/network calls in extraction readiness or dry-run modes.",
)


class DryRunError(ValueError):
    """Raised when a dry-run plan cannot be built at all (vs merely blocked)."""


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file, read in 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path: str | Path) -> dict[str, dict[str, str]]:
    """Load assets/MANIFEST.csv into {asset_id: row} (UTF-8)."""
    source = Path(path)
    if not source.is_file():
        raise DryRunError(f"manifest not found: {source}")
    with source.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    manifest: dict[str, dict[str, str]] = {}
    for row in rows:
        asset_id = (row.get("asset_id") or "").strip()
        if not asset_id:
            raise DryRunError(f"manifest row without asset_id: {row!r}")
        if asset_id in manifest:
            raise DryRunError(f"duplicate manifest asset_id: {asset_id}")
        manifest[asset_id] = row
    return manifest


def manifest_row_for_path(
    manifest: Mapping[str, Mapping[str, str]], relative_path: str
) -> tuple[str | None, Mapping[str, str] | None]:
    """Find the manifest row whose ``relative_path`` equals ``relative_path``.

    Paths are compared in POSIX form, so ``a\\b`` and ``a/b`` match. Falls back
    to ``BOUNDARY_ASSET_ID`` only when no row names the configured path, which
    keeps configs that point straight at the source asset working.
    """
    wanted = relative_path.replace("\\", "/").strip().removeprefix("./")
    for asset_id, row in manifest.items():
        candidate = (row.get("relative_path") or "").replace("\\", "/").strip().removeprefix("./")
        if candidate and candidate == wanted:
            return asset_id, row
    if BOUNDARY_ASSET_ID in manifest:
        return BOUNDARY_ASSET_ID, manifest[BOUNDARY_ASSET_ID]
    return None, None


def _verify_file(path: Path, expected_sha256: str | None, *, verify_hash: bool) -> dict[str, Any]:
    exists = path.is_file()
    actual: str | None = None
    if exists and verify_hash and expected_sha256:
        actual = sha256_file(path)
    return {
        "exists": exists,
        "size_bytes": path.stat().st_size if exists else None,
        "sha256_expected": expected_sha256,
        "sha256_actual": actual,
        "sha256_matches": (actual == expected_sha256) if (actual is not None and expected_sha256) else None,
    }


def _git_commit(project_root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = result.stdout.strip()
    return commit if result.returncode == 0 and commit else None


def _buffered_area_km2(geometry: Polygon | MultiPolygon, *, source_crs: str, metric_crs: str, buffer_metres: float) -> float:
    """Area in km^2 of geometry buffered by buffer_metres, measured in the metric CRS."""
    from pyproj import Transformer

    transformer = Transformer.from_crs(source_crs, metric_crs, always_xy=True)
    projected = shapely_transform(geometry, transformer.transform, interleaved=False)
    return projected.buffer(buffer_metres).area / 1_000_000.0


def build_extraction_plan(
    config: Mapping[str, Any],
    *,
    project_root: str | Path,
    manifest: Mapping[str, Mapping[str, str]] | None = None,
    verify_hashes: bool = True,
    config_sha256: str | None = None,
) -> dict[str, Any]:
    """Build the extraction plan dict for a validated network config.

    Never raises for missing/mismatched inputs: those become plan problems
    with status 'blocked'. Raises DryRunError only for structurally unusable
    config (missing sections the contract requires).
    """
    root = Path(project_root).resolve()
    problems: list[str] = []

    study_area = config.get("study_area")
    boundary_cfg = study_area.get("boundary") if isinstance(study_area, Mapping) else None
    settings = config.get("osm_extraction")
    if not isinstance(boundary_cfg, Mapping) or not isinstance(settings, Mapping):
        raise DryRunError("config must contain study_area.boundary and osm_extraction mappings")

    crs_cfg = config.get("coordinate_reference_systems") or {}
    storage_crs = str(crs_cfg.get("geographic") or "EPSG:4326")
    metric_crs = str(crs_cfg.get("projected") or "EPSG:32645")
    source_crs = str(boundary_cfg.get("geometry_crs") or storage_crs)

    boundary_rel = boundary_cfg.get("path")
    if not isinstance(boundary_rel, str) or not boundary_rel.strip():
        raise DryRunError("study_area.boundary.path must be a non-empty project-relative string")
    boundary_path = resolve_project_path(boundary_rel, root)
    boundary_expected_sha = boundary_cfg.get("sha256")
    boundary_expected_sha = str(boundary_expected_sha) if isinstance(boundary_expected_sha, str) else None
    boundary_check = _verify_file(boundary_path, boundary_expected_sha, verify_hash=verify_hashes)
    if not boundary_check["exists"]:
        problems.append(f"boundary file missing: {boundary_rel}")
    if boundary_check["sha256_matches"] is False:
        problems.append(f"boundary SHA-256 does not match config pin: {boundary_rel}")

    boundary_manifest_match: bool | None = None
    boundary_asset_id: str | None = None
    if manifest is not None:
        boundary_asset_id, row = manifest_row_for_path(manifest, boundary_rel)
        if row is not None:
            boundary_manifest_match = boundary_check["sha256_actual"] == row.get("sha256")
            if boundary_manifest_match is False:
                problems.append(f"boundary SHA-256 does not match MANIFEST asset {boundary_asset_id}")

    area_km2: float | None = None
    buffered_km2: float | None = None
    bounds: list[float] | None = None
    feature_count: int | None = None
    if boundary_check["exists"]:
        try:
            document = load_boundary_geojson(boundary_path)
            features = document.get("features") or []
            feature_count = len(features)
            feature_filter = boundary_cfg.get("feature_filter") or {}
            feature = select_feature(document, feature_filter, label="AOI")
            geometry = parse_geometry(feature)
            expected_area = boundary_cfg.get("area_km2_epsg32645")
            validation = validate_boundary(
                geometry,
                source_crs=source_crs,
                metric_crs=metric_crs,
                expected_area_km2=float(expected_area) if isinstance(expected_area, (int, float)) else None,
            )
            area_km2 = validation.area_km2
            bounds = list(validation.bounds)
            buffer_metres = float(settings.get("buffer_metres", 500))
            buffered_km2 = _buffered_area_km2(
                geometry, source_crs=source_crs, metric_crs=metric_crs, buffer_metres=buffer_metres
            )
        except (BoundaryError, ConfigError, ValueError) as exc:
            problems.append(f"boundary validation failed: {exc}")

    pbf_rel = settings.get("source_pbf_path") or (
        manifest.get(DEFAULT_PBF_ASSET_ID, {}).get("relative_path") if manifest else None
    ) or "datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf"
    pbf_manifest_sha: str | None = None
    if manifest is not None and DEFAULT_PBF_ASSET_ID in manifest:
        pbf_manifest_sha = manifest[DEFAULT_PBF_ASSET_ID].get("sha256") or None
    pbf_path = resolve_project_path(str(pbf_rel), root)
    pbf_check = _verify_file(pbf_path, pbf_manifest_sha, verify_hash=verify_hashes)
    if not pbf_check["exists"]:
        problems.append(f"source PBF missing: {pbf_rel}")
    if pbf_check["sha256_matches"] is False:
        problems.append(f"source PBF SHA-256 does not match MANIFEST asset {DEFAULT_PBF_ASSET_ID}")

    output_dir_rel = str(settings.get("output_dir") or DEFAULT_OUTPUT_DIR)
    output_dir = resolve_project_path(output_dir_rel, root)
    audit_tags = list(settings.get("audit_tags") or DEFAULT_AUDIT_TAGS)

    return {
        "status": "ready" if not problems else "blocked",
        "problems": problems,
        "aoi_id": (study_area.get("aoi_id") if isinstance(study_area, Mapping) else None) or "kmc_pilot",
        "tier": str(settings.get("tier") or DEFAULT_TIER),
        "seed": settings.get("seed") if isinstance(settings.get("seed"), int) else DEFAULT_SEED,
        "crs": {"storage": storage_crs, "metric": metric_crs, "boundary_source": source_crs},
        "boundary": {
            "path": boundary_rel,
            "asset_id": boundary_asset_id,
            "feature_count_in_file": feature_count,
            "area_km2": area_km2,
            "buffered_area_km2": buffered_km2,
            "bounds": bounds,
            **boundary_check,
            "manifest_sha256_matches": boundary_manifest_match,
        },
        "source_pbf": {
            "path": str(pbf_rel),
            "asset_id": DEFAULT_PBF_ASSET_ID,
            **pbf_check,
        },
        "extraction": {
            "network_type": settings.get("network_type"),
            "simplify": settings.get("simplify"),
            "retain_all": settings.get("retain_all"),
            "truncate_by_edge": settings.get("truncate_by_edge"),
            "buffer_metres": settings.get("buffer_metres", 500),
            "custom_filter": settings.get("custom_filter"),
            "audit_tags": audit_tags,
        },
        "outputs": {
            "output_dir": output_dir_rel,
            **{key: str(output_dir / filename) for key, filename in OUTPUT_FILENAMES.items()},
        },
        "provenance": {
            "config_sha256": config_sha256,
            "git_commit": _git_commit(root),
            "hashes_verified": bool(verify_hashes),
        },
        "estimated_feature_counts": None,
        "notes": [
            *MEMORY_NOTES,
            "Estimated node/edge counts are NOT computed in dry-run (would require a PBF scan); reported as null.",
        ],
    }


def render_plan_text(plan: Mapping[str, Any]) -> str:
    """Render a plan dict as deterministic human-readable lines."""
    boundary = plan.get("boundary") or {}
    pbf = plan.get("source_pbf") or {}
    extraction = plan.get("extraction") or {}
    lines = [
        f"status: {plan.get('status')}",
        f"aoi_id: {plan.get('aoi_id')}",
        f"tier: {plan.get('tier')}  seed: {plan.get('seed')}",
        f"crs: storage={plan['crs']['storage']} metric={plan['crs']['metric']}",
        (
            f"boundary: {boundary.get('path')} exists={boundary.get('exists')} "
            f"features_in_file={boundary.get('feature_count_in_file')} "
            f"area_km2={boundary.get('area_km2')} buffered_area_km2={boundary.get('buffered_area_km2')}"
        ),
        f"boundary sha256 matches_config_pin={boundary.get('sha256_matches')} matches_manifest={boundary.get('manifest_sha256_matches')}",
        (
            f"source_pbf: {pbf.get('path')} exists={pbf.get('exists')} "
            f"size_bytes={pbf.get('size_bytes')} sha256_matches_manifest={pbf.get('sha256_matches')}"
        ),
        (
            f"extraction: network_type={extraction.get('network_type')} simplify={extraction.get('simplify')} "
            f"retain_all={extraction.get('retain_all')} truncate_by_edge={extraction.get('truncate_by_edge')} "
            f"buffer_metres={extraction.get('buffer_metres')}"
        ),
        f"audit_tags({len(extraction.get('audit_tags') or [])}): {', '.join(extraction.get('audit_tags') or [])}",
        f"outputs: {plan.get('outputs', {}).get('output_dir')}",
        f"git_commit: {plan.get('provenance', {}).get('git_commit')}",
    ]
    for problem in plan.get("problems") or []:
        lines.append(f"PROBLEM: {problem}")
    for note in plan.get("notes") or []:
        lines.append(f"note: {note}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: print (and optionally persist) the extraction plan. Exit 0 ready, 2 blocked, 1 error."""
    from traffic_twin.config import PROJECT_ROOT

    parser = argparse.ArgumentParser(description="Dry-run OSM extraction plan (writes nothing by default).")
    parser.add_argument("--config", default="configs/network/network.yaml")
    parser.add_argument("--manifest", default="assets/MANIFEST.csv")
    parser.add_argument("--output-json", default=None, help="Optional plan JSON path inside the project.")
    parser.add_argument("--no-verify-hashes", action="store_true", help="Skip SHA-256 verification (faster; reported in plan).")
    args = parser.parse_args(argv)

    try:
        config_path = resolve_project_path(args.config)
        manifest = load_manifest(resolve_project_path(args.manifest))
        config = load_config(config_path, project_root=PROJECT_ROOT)
        plan = build_extraction_plan(
            config,
            project_root=PROJECT_ROOT,
            manifest=manifest,
            verify_hashes=not args.no_verify_hashes,
            config_sha256=sha256_file(config_path),
        )
    except (ConfigError, DryRunError, OSError) as exc:
        print(f"dry-run failed: {exc}")
        return 1

    print(render_plan_text(plan), end="")
    if args.output_json:
        import json

        target = resolve_project_path(args.output_json)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        print(f"plan written: {target}")
    return 0 if plan["status"] == "ready" else 2


__all__ = [
    "BOUNDARY_ASSET_ID",
    "manifest_row_for_path",
    "DEFAULT_AUDIT_TAGS",
    "DEFAULT_OUTPUT_DIR",
    "DEFAULT_PBF_ASSET_ID",
    "DEFAULT_SEED",
    "DEFAULT_TIER",
    "MEMORY_NOTES",
    "OUTPUT_FILENAMES",
    "DryRunError",
    "build_extraction_plan",
    "load_manifest",
    "main",
    "render_plan_text",
    "sha256_file",
]
