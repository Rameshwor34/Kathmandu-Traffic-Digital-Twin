"""Metadata-oriented OSM extraction preflight and provenance reports."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from traffic_twin.config import (
    ConfigError,
    PROJECT_ROOT,
    load_config,
    resolve_project_path,
    validate_all_configs,
)


REQUIRED_DISTRIBUTIONS = {
    "geopandas": "geopandas",
    "networkx": "networkx",
    "osmium": "osmium",
    "osmnx": "osmnx",
    "pyproj": "pyproj",
    "shapely": "shapely",
    "PyYAML": "yaml",
}


def _portable_path(path: Path, project_root: Path) -> str:
    resolved = path.resolve(strict=False)
    try:
        return resolved.relative_to(project_root).as_posix()
    except ValueError:
        return f"<external>/{path.name}"


def _digest_file(path: Path) -> dict[str, str]:
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    return {"md5": md5.hexdigest(), "sha256": sha256.hexdigest()}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _distribution_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for distribution in REQUIRED_DISTRIBUTIONS:
        try:
            versions[distribution] = importlib.metadata.version(distribution)
        except importlib.metadata.PackageNotFoundError:
            versions[distribution] = None
    return dict(sorted(versions.items()))


def _git_provenance(project_root: Path) -> dict[str, Any]:
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=project_root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return {
            "revision": None,
            "working_tree_dirty": None,
            "status": "NOT_AVAILABLE",
        }
    return {
        "revision": revision or None,
        "working_tree_dirty": bool(status.strip()),
        "status": "PASS" if revision else "NOT_AVAILABLE",
    }


def _nearest_existing_directory(path: Path) -> Path | None:
    candidate = path
    while not candidate.exists():
        parent = candidate.parent
        if parent == candidate:
            return None
        candidate = parent
    return candidate if candidate.is_dir() else None


def _record(
    checks: list[dict[str, Any]],
    name: str,
    status: str,
    message: str,
    **details: Any,
) -> None:
    checks.append(
        {
            "name": name,
            "status": status,
            "message": message,
            **details,
        }
    )


def _overall_status(checks: list[dict[str, Any]]) -> str:
    if any(check["status"] == "FAIL" for check in checks):
        return "FAIL"
    if any(check["status"] in {"WARNING", "NOT_AVAILABLE"} for check in checks):
        return "WARNING"
    return "PASS"


_REQUIRED_CONFIG_FIELDS = (
    ("study_area", "name"),
    ("study_area", "boundary", "path"),
    ("study_area", "boundary", "sha256"),
    ("study_area", "boundary", "geometry_crs"),
    ("study_area", "boundary", "area_km2_epsg32645"),
    ("coordinate_reference_systems", "geographic"),
    ("coordinate_reference_systems", "projected"),
    ("osm_extraction", "road_selection_policy"),
)


def _nested(config: dict[str, Any], keys: tuple[str, ...]) -> Any:
    value: Any = config
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def _check_configuration_details(
    config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Validate required fields and CRS definitions without reading data files."""
    checks: list[dict[str, Any]] = []
    missing = [
        ".".join(keys)
        for keys in _REQUIRED_CONFIG_FIELDS
        if _nested(config, keys) in (None, "")
    ]
    _record(
        checks,
        "configuration_fields",
        "FAIL" if missing else "PASS",
        "Required study-area, CRS, and extraction fields are configured."
        if not missing
        else "One or more required configuration fields are missing.",
        missing=missing,
    )

    try:
        from pyproj import CRS
        from pyproj.exceptions import CRSError
    except ImportError as exc:
        _record(
            checks,
            "configuration_crs",
            "NOT_AVAILABLE",
            f"PyProj is unavailable, so configured CRS values were not validated: {exc}",
        )
        return checks

    crs_settings = config.get("coordinate_reference_systems")
    resolved: dict[str, str] = {}
    invalid: list[str] = []
    for key, expect_geographic in (("geographic", True), ("projected", False)):
        raw = crs_settings.get(key) if isinstance(crs_settings, dict) else None
        try:
            parsed = CRS.from_user_input(raw)
        except (CRSError, TypeError, ValueError):
            invalid.append(key)
            continue
        if parsed.is_geographic is not expect_geographic:
            invalid.append(key)
            continue
        resolved[key] = parsed.to_string()
    _record(
        checks,
        "configuration_crs",
        "FAIL" if invalid else "PASS",
        "Configured geographic and projected CRS values are valid and of the "
        "expected kind."
        if not invalid
        else "Configured CRS values are invalid or of the wrong kind.",
        crs=resolved,
        invalid=invalid,
    )
    return checks


DEFAULT_DATASET_METADATA = "datasets/metadata/kathmandu-metropolitan-pilot.yaml"


def _dataset_metadata_path(config: dict[str, Any], root: Path) -> Path:
    """Dataset metadata named by ``study_area.metadata_path``, else the KMC pilot file."""
    study_area = config.get("study_area")
    configured = study_area.get("metadata_path") if isinstance(study_area, dict) else None
    if isinstance(configured, str) and configured.strip():
        return resolve_project_path(configured, root)
    return root / DEFAULT_DATASET_METADATA


def _read_dataset_metadata(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read dataset metadata {path.name}: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigError(f"dataset metadata {path.name} must be a mapping")
    return value


def _check_boundary(
    boundary_path: Path,
    network_config: dict[str, Any],
    dataset_metadata: dict[str, Any],
    *,
    is_symlink: bool = False,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    checks: list[dict[str, Any]] = []
    details: dict[str, Any] = {
        "filename": boundary_path.name,
        "size_bytes": None,
        "checksum": None,
        "crs": None,
        "geometry_type": None,
        "feature_count": None,
        "area_km2_epsg32645": None,
    }
    study_area = network_config.get("study_area")
    boundary_settings = (
        study_area.get("boundary")
        if isinstance(study_area, dict)
        else None
    )
    if not isinstance(boundary_settings, dict):
        _record(
            checks,
            "boundary_configuration",
            "FAIL",
            "Network configuration is missing study-area boundary settings.",
        )
        return details, checks

    try:
        file_stat = boundary_path.lstat()
    except OSError as exc:
        _record(
            checks,
            "boundary_file",
            "FAIL",
            f"Boundary file is unavailable: {exc}",
        )
        return details, checks

    regular_file = stat.S_ISREG(file_stat.st_mode) and not is_symlink
    details["size_bytes"] = file_stat.st_size
    _record(
        checks,
        "boundary_file",
        "PASS" if regular_file else "FAIL",
        "Boundary is a regular file."
        if regular_file
        else "Boundary must be a non-symlink regular file.",
        size_bytes=file_stat.st_size,
    )
    if not regular_file:
        return details, checks

    configured_sha256 = boundary_settings.get("sha256")
    pin_text = configured_sha256.lower() if isinstance(configured_sha256, str) else ""
    pin_valid = len(pin_text) == 64 and all(
        character in "0123456789abcdef" for character in pin_text
    )
    if not pin_valid:
        _record(
            checks,
            "boundary_checksum",
            "FAIL",
            "No usable boundary SHA-256 pin is configured, so boundary "
            "identity could not be verified.",
            algorithm="sha256",
            expected=None,
            actual=None,
        )
    else:
        try:
            actual_sha256 = _sha256_file(boundary_path)
        except OSError as exc:
            _record(
                checks,
                "boundary_checksum",
                "FAIL",
                f"Boundary checksum computation failed: {exc}",
                algorithm="sha256",
                expected=pin_text,
                actual=None,
            )
        else:
            details["checksum"] = {
                "algorithm": "sha256",
                "expected": pin_text,
                "actual": actual_sha256,
            }
            checksum_matches = actual_sha256 == pin_text
            _record(
                checks,
                "boundary_checksum",
                "PASS" if checksum_matches else "FAIL",
                "Boundary checksum matches the configured pin."
                if checksum_matches
                else "Boundary checksum does not match the configured pin.",
                **details["checksum"],
            )

    distribution_versions = _distribution_versions()
    if distribution_versions["geopandas"] is None:
        _record(
            checks,
            "boundary_geometry",
            "NOT_AVAILABLE",
            "GeoPandas is unavailable; boundary geometry was not read.",
        )
        _record(
            checks,
            "boundary_crs",
            "NOT_AVAILABLE",
            "GeoPandas is unavailable; boundary CRS was not read.",
        )
        return details, checks

    try:
        import geopandas as gpd
        from pyproj import CRS
        from pyproj.exceptions import CRSError
        from shapely.geometry import MultiPolygon, Polygon
    except ImportError as exc:
        _record(
            checks,
            "boundary_geometry",
            "NOT_AVAILABLE",
            f"Geospatial dependencies could not be imported: {exc}",
        )
        _record(
            checks,
            "boundary_crs",
            "NOT_AVAILABLE",
            "Boundary CRS validation could not run.",
        )
        return details, checks

    try:
        frame = gpd.read_file(boundary_path)
    except Exception as exc:
        _record(
            checks,
            "boundary_geometry",
            "FAIL",
            f"Boundary could not be read: {type(exc).__name__}: {exc}",
        )
        _record(
            checks,
            "boundary_crs",
            "NOT_AVAILABLE",
            "Boundary CRS validation could not run because reading failed.",
        )
        return details, checks

    details["feature_count"] = len(frame)
    feature_filter = boundary_settings.get("feature_filter", {})
    if not isinstance(feature_filter, dict):
        _record(
            checks,
            "boundary_configuration",
            "FAIL",
            "Configured boundary feature_filter must be a mapping.",
        )
        return details, checks
    mask = frame
    for key, expected_value in feature_filter.items():
        if key not in frame.columns:
            mask = frame.iloc[0:0]
            break
        mask = mask[mask[key] == expected_value]

    if len(mask) != 1:
        _record(
            checks,
            "boundary_geometry",
            "FAIL",
            "Expected exactly one feature matching the configured municipality.",
            matching_feature_count=len(mask),
        )
        _record(
            checks,
            "boundary_crs",
            "NOT_AVAILABLE",
            "Municipal feature selection failed; CRS was not validated.",
        )
        return details, checks

    if "geometry" not in mask.columns:
        _record(
            checks,
            "boundary_geometry",
            "FAIL",
            "Boundary dataset has no geometry column.",
        )
        return details, checks

    geometry = mask.geometry.iloc[0]
    geometry_type_valid = isinstance(geometry, (Polygon, MultiPolygon))
    geometry_valid = (
        geometry_type_valid
        and not geometry.is_empty
        and geometry.is_valid
    )
    details["geometry_type"] = getattr(geometry, "geom_type", None)
    _record(
        checks,
        "boundary_geometry",
        "PASS" if geometry_valid else "FAIL",
        "Municipal geometry is a valid, non-empty polygon."
        if geometry_valid
        else "Municipal geometry must be a valid, non-empty polygon.",
        geometry_type=details["geometry_type"],
    )

    source_crs = frame.crs
    if source_crs is None:
        _record(
            checks,
            "boundary_crs",
            "FAIL",
            "Boundary has no declared CRS.",
        )
        return details, checks

    try:
        parsed_crs = CRS.from_user_input(source_crs)
        expected_crs = CRS.from_user_input(
            boundary_settings.get("geometry_crs", "EPSG:4326")
        )
        same_crs = parsed_crs.equals(expected_crs, ignore_axis_order=True)
    except (CRSError, TypeError, ValueError) as exc:
        _record(
            checks,
            "boundary_crs",
            "FAIL",
            f"Boundary CRS is invalid: {exc}",
        )
        return details, checks

    details["crs"] = parsed_crs.to_string()
    _record(
        checks,
        "boundary_crs",
        "PASS" if same_crs else "FAIL",
        "Boundary CRS matches the configured geographic CRS."
        if same_crs
        else "Boundary CRS does not match the configured geographic CRS.",
        actual=parsed_crs.to_string(),
        expected=expected_crs.to_string(),
    )

    if geometry_valid and same_crs:
        area_tolerance: float | None = None
        try:
            projected = mask.to_crs("EPSG:32645")
            measured_area = float(projected.geometry.area.iloc[0] / 1_000_000)
            expected_area = float(
                boundary_settings["area_km2_epsg32645"]
            )
            area_tolerance = max(0.01, expected_area * 0.001)
        except (KeyError, ValueError, TypeError, CRSError, OverflowError) as exc:
            _record(
                checks,
                "boundary_area",
                "FAIL",
                f"Could not measure the boundary in EPSG:32645: {exc}",
            )
        else:
            details["area_km2_epsg32645"] = round(measured_area, 6)
            matches = abs(measured_area - expected_area) <= area_tolerance
            _record(
                checks,
                "boundary_area",
                "PASS" if matches else "FAIL",
                "Municipal area matches the configured study-area metadata."
                if matches
                else "Municipal area differs from the configured study-area metadata.",
                measured_km2=round(measured_area, 6),
                expected_km2=expected_area,
                tolerance_km2=round(area_tolerance, 6),
            )
    else:
        _record(
            checks,
            "boundary_area",
            "NOT_AVAILABLE",
            "Area was not measured because geometry or CRS validation failed.",
        )

    metadata_geometry = dataset_metadata.get("geometry", {})
    metadata_source = dataset_metadata.get("source", {})
    if isinstance(metadata_source, dict):
        expected_bytes = metadata_source.get("bytes")
        if (
            isinstance(expected_bytes, int)
            and not isinstance(expected_bytes, bool)
            and expected_bytes != file_stat.st_size
        ):
            _record(
                checks,
                "boundary_metadata_size",
                "WARNING",
                "Boundary byte size differs from the dataset manifest.",
                expected_bytes=expected_bytes,
                actual_bytes=file_stat.st_size,
            )
        elif isinstance(expected_bytes, int) and not isinstance(expected_bytes, bool):
            _record(
                checks,
                "boundary_metadata_size",
                "PASS",
                "Boundary byte size matches the dataset manifest.",
                expected_bytes=expected_bytes,
            )

    cross_check = dataset_metadata.get("cross_check", {})
    expected_relation = boundary_settings.get(
        "osm_relation_id_name_crosscheck"
    )
    metadata_relation = (
        cross_check.get("openstreetmap_relation_id")
        if isinstance(cross_check, dict)
        else None
    )
    metadata_area = (
        metadata_geometry.get("area_km2")
        if isinstance(metadata_geometry, dict)
        else None
    )
    relation_matches = metadata_relation == expected_relation
    area_matches = (
        isinstance(metadata_area, (int, float))
        and not isinstance(metadata_area, bool)
        and details["area_km2_epsg32645"] is not None
        and area_tolerance is not None
        and abs(float(metadata_area) - details["area_km2_epsg32645"])
        <= area_tolerance
    ) if geometry_valid and same_crs else False
    study_name = study_area.get("name") if isinstance(study_area, dict) else None
    metadata_dataset = dataset_metadata.get("dataset", {})
    if not isinstance(metadata_dataset, dict):
        metadata_dataset = {}
    represents_full_valley = metadata_dataset.get(
        "represents_full_kathmandu_valley"
    )
    scope_is_pilot = represents_full_valley is False
    metadata_valid = (
        relation_matches
        and area_matches
        and bool(study_name)
        and scope_is_pilot
    )
    _record(
        checks,
        "study_area_metadata",
        "PASS" if metadata_valid else "FAIL",
        "Study-area identity, relation cross-check, area, and pilot scope agree."
        if metadata_valid
        else "Study-area metadata does not consistently identify the municipal pilot.",
        study_area_name=study_name,
        expected_relation_id=expected_relation,
        metadata_relation_id=metadata_relation,
        metadata_area_km2=metadata_area,
        represents_full_valley=represents_full_valley,
    )
    return details, checks


def run_extraction_preflight(
    *,
    pbf_path: str | Path,
    boundary_path: str | Path,
    output_dir: str | Path,
    expected_pbf_md5: str,
    project_root: str | Path = PROJECT_ROOT,
    minimum_free_bytes: int | None = None,
    run_id: str | None = None,
    generated_at_utc: str | None = None,
) -> dict[str, Any]:
    """Check pinned inputs and output safety without parsing the source PBF."""
    root = Path(project_root).resolve()
    pbf = Path(pbf_path)
    boundary = Path(boundary_path)
    destination = Path(output_dir)
    if not pbf.is_absolute():
        pbf = root / pbf
    if not boundary.is_absolute():
        boundary = root / boundary
    if not destination.is_absolute():
        destination = root / destination
    pbf_symlink = pbf.is_symlink()
    boundary_symlink = boundary.is_symlink()
    destination_symlink = destination.is_symlink()
    if isinstance(minimum_free_bytes, bool) or (
        minimum_free_bytes is not None
        and (not isinstance(minimum_free_bytes, int) or minimum_free_bytes < 0)
    ):
        raise ValueError("minimum_free_bytes must be a non-negative integer")
    if not isinstance(expected_pbf_md5, str):
        expected_pbf_md5 = ""
    expected_pbf_md5 = expected_pbf_md5.lower()
    expected_pin_valid = len(expected_pbf_md5) == 32
    if expected_pin_valid:
        try:
            int(expected_pbf_md5, 16)
        except ValueError:
            expected_pin_valid = False

    pbf = pbf.resolve(strict=False)
    boundary = boundary.resolve(strict=False)
    destination = destination.resolve(strict=False)

    active_run_id = run_id or uuid4().hex
    if (
        not isinstance(active_run_id, str)
        or not active_run_id.isascii()
        or not active_run_id.isalnum()
    ):
        raise ValueError("run_id must contain only ASCII letters and digits")
    generated_at = generated_at_utc or datetime.now(timezone.utc).isoformat()

    checks: list[dict[str, Any]] = []
    network_config_path = root / "configs/network/network.yaml"
    metadata_path = root / DEFAULT_DATASET_METADATA
    config: dict[str, Any] = {}
    dataset_metadata: dict[str, Any] = {}
    config_bytes: bytes | None = None

    try:
        config_bytes = network_config_path.read_bytes()
        config = load_config(network_config_path, project_root=root)
        validate_all_configs(project_root=root)
    except (OSError, ConfigError, ValueError) as exc:
        _record(
            checks,
            "configuration",
            "FAIL",
            f"Project configuration failed validation: {exc}",
        )
    else:
        _record(
            checks,
            "configuration",
            "PASS",
            "Network configuration and cross-config consistency validate.",
            config_file=_portable_path(network_config_path, root),
            sha256=hashlib.sha256(config_bytes).hexdigest(),
            road_selection_policy=config["osm_extraction"].get(
                "road_selection_policy"
            ),
        )

    if config:
        checks.extend(_check_configuration_details(config))

    try:
        if config:
            metadata_path = _dataset_metadata_path(config, root)
        dataset_metadata = _read_dataset_metadata(metadata_path)
    except ConfigError as exc:
        _record(
            checks,
            "dataset_metadata",
            "FAIL",
            str(exc),
        )
    else:
        _record(
            checks,
            "dataset_metadata",
            "PASS",
            "Pinned study-area dataset metadata is readable.",
            metadata_file=_portable_path(metadata_path, root),
        )

    pbf_details: dict[str, Any] = {
        "filename": pbf.name,
        "size_bytes": None,
        "checksum": {
            "algorithm": "md5",
            "expected": expected_pbf_md5 if expected_pin_valid else None,
            "actual": None,
        },
        "sha256": None,
    }
    try:
        pbf_stat = pbf.lstat()
    except OSError as exc:
        _record(
            checks,
            "source_pbf_file",
            "FAIL",
            f"Source PBF is unavailable: {exc}",
        )
    else:
        is_regular = stat.S_ISREG(pbf_stat.st_mode) and not pbf_symlink
        is_usable = is_regular and pbf_stat.st_size > 0
        pbf_details["size_bytes"] = pbf_stat.st_size
        _record(
            checks,
            "source_pbf_file",
            "PASS" if is_usable else "FAIL",
            "Source PBF is a non-empty regular file."
            if is_usable
            else "Source PBF must be a non-symlink, non-empty regular file.",
            size_bytes=pbf_stat.st_size,
        )
        if is_regular:
            try:
                digests = _digest_file(pbf)
            except OSError as exc:
                _record(
                    checks,
                    "source_pbf_checksum",
                    "FAIL",
                    f"Could not calculate source PBF checksums: {exc}",
                )
            else:
                pbf_details["checksum"]["actual"] = digests["md5"]
                pbf_details["sha256"] = digests["sha256"]
                checksum_matches = (
                    expected_pin_valid
                    and digests["md5"] == expected_pbf_md5
                )
                if checksum_matches:
                    checksum_message = (
                        "Source PBF MD5 matches the pinned snapshot."
                    )
                elif not expected_pin_valid:
                    checksum_message = (
                        "No usable MD5 pin is configured, so source identity "
                        "could not be verified."
                    )
                else:
                    checksum_message = (
                        "Source PBF MD5 does not match the pinned snapshot."
                    )
                _record(
                    checks,
                    "source_pbf_checksum",
                    "PASS" if checksum_matches else "FAIL",
                    checksum_message,
                    algorithm="md5",
                    expected=(
                        expected_pbf_md5 if expected_pin_valid else None
                    ),
                    actual=digests["md5"],
                    sha256=digests["sha256"],
                )

    if not expected_pin_valid:
        _record(
            checks,
            "source_pbf_pin",
            "FAIL",
            "Expected PBF MD5 must be exactly 32 hexadecimal characters.",
        )
    else:
        _record(
            checks,
            "source_pbf_pin",
            "PASS",
            "Exact PBF checksum pin is available.",
            expected_md5=expected_pbf_md5,
        )

    boundary_details: dict[str, Any] = {}
    if config and dataset_metadata:
        boundary_details, boundary_checks = _check_boundary(
            boundary,
            config,
            dataset_metadata,
            is_symlink=boundary_symlink,
        )
        checks.extend(boundary_checks)
    else:
        _record(
            checks,
            "boundary_validation",
            "NOT_AVAILABLE",
            "Boundary checks require valid network and dataset metadata.",
        )

    versions = _distribution_versions()
    missing_dependencies = [
        name for name, version in versions.items() if version is None
    ]
    _record(
        checks,
        "required_dependencies",
        "FAIL" if missing_dependencies else "PASS",
        "Required extraction and QA distributions are installed."
        if not missing_dependencies
        else "One or more required distributions are missing.",
        versions=versions,
        missing=missing_dependencies,
    )

    staging_prefix = f".{destination.name}.staging-"
    stage_candidates = (
        list(destination.parent.glob(f"{staging_prefix}*"))
        if destination.parent.is_dir()
        else []
    )
    input_collisions = [
        path.name
        for path in (pbf, boundary)
        if path == destination
        or path.is_relative_to(destination)
        or destination.is_relative_to(path)
    ]
    external_dataset_output = (
        destination.is_relative_to((root / "datasets/external").resolve())
    )
    parent_directory = _nearest_existing_directory(destination.parent)
    destination_valid = (
        not destination.exists()
        and not destination_symlink
        and not stage_candidates
        and not input_collisions
        and not external_dataset_output
        and parent_directory is not None
    )
    _record(
        checks,
        "extraction_destination",
        "PASS" if destination_valid else "FAIL",
        "Destination is new, outside source datasets, and has no staging collision."
        if destination_valid
        else "Destination collides with existing output/staging, source data, "
        "an external dataset, or has no usable parent directory.",
        destination=_portable_path(destination, root),
        existing=destination.exists() or destination_symlink,
        staging_collisions=[
            _portable_path(candidate, root) for candidate in stage_candidates
        ],
        input_collisions=input_collisions,
        inside_external_datasets=external_dataset_output,
    )

    disk_details: dict[str, Any] = {
        "available_bytes": None,
        "minimum_required_bytes": minimum_free_bytes,
        "required_footprint_estimate": "NOT_AVAILABLE",
    }
    if parent_directory is None:
        disk_status = "NOT_AVAILABLE"
        disk_message = "No existing destination parent was available for disk measurement."
    else:
        try:
            usage = shutil.disk_usage(parent_directory)
        except OSError as exc:
            disk_status = "NOT_AVAILABLE"
            disk_message = f"Available disk space could not be measured: {exc}"
        else:
            disk_details["available_bytes"] = usage.free
            if minimum_free_bytes is not None and usage.free < minimum_free_bytes:
                disk_status = "FAIL"
                disk_message = "Available disk space is below the requested minimum."
            elif minimum_free_bytes is not None:
                disk_status = "PASS"
                disk_message = "Available disk space meets the requested minimum."
            else:
                disk_status = "WARNING"
                disk_message = (
                    "Free space was measured, but total extraction requirements "
                    "cannot be established without scanning the PBF."
                )
    _record(
        checks,
        "available_disk_space",
        disk_status,
        disk_message,
        **disk_details,
    )

    study_area = config.get("study_area", {}) if config else {}
    boundary_config = study_area.get("boundary", {})
    runtime = {
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "libraries": versions,
    }
    git = _git_provenance(root)
    operations = {
        "preflight_executed": True,
        "pbf_hashed": pbf_details["checksum"]["actual"] is not None,
        "pbf_parsed": False,
        "extraction_executed": False,
        "graph_qa_executed": False,
    }
    report = {
        "schema_version": 1,
        "run_id": active_run_id,
        "generated_at_utc": generated_at,
        "git": git,
        "operations": operations,
        "study_area": {
            "name": study_area.get("name"),
            "represents_full_kathmandu_valley": (
                dataset_metadata.get("dataset", {}).get(
                    "represents_full_kathmandu_valley"
                )
                if isinstance(dataset_metadata.get("dataset", {}), dict)
                else None
            ),
            "osm_relation_id": boundary_config.get(
                "osm_relation_id_name_crosscheck"
            ),
            "area_km2_epsg32645": boundary_details.get(
                "area_km2_epsg32645"
            ),
            "crs": boundary_details.get("crs"),
        },
        "source_provenance": {
            "pbf": pbf_details,
            "boundary": boundary_details,
            "configuration": {
                "filename": network_config_path.name,
                "sha256": (
                    hashlib.sha256(config_bytes).hexdigest()
                    if config_bytes is not None
                    else None
                ),
                "osm_extraction": config.get("osm_extraction"),
            },
        },
        "runtime": runtime,
        "preflight": {
            "status": _overall_status(checks),
            "checks": checks,
            "warnings": [
                check
                for check in checks
                if check["status"] in {"WARNING", "NOT_AVAILABLE"}
            ],
            "errors": [
                check for check in checks if check["status"] == "FAIL"
            ],
        },
        "extraction": {
            "status": "NOT_RUN",
            "started_at_utc": None,
            "completed_at_utc": None,
            "outputs": [],
            "output_checksums": {},
            "validation_status": "NOT_RUN",
        },
        "graph_qa": {
            "status": "NOT_RUN",
            "results": None,
        },
        "validation_status": "NOT_RUN",
        "known_limitations": [
            "Preflight hashes the PBF but does not parse or scan its OSM contents.",
            "PBF node count and sparse-index storage requirements are NOT_AVAILABLE "
            "without a separate PBF scan.",
            "Extraction, traffic measurement, and traffic calibration were not "
            "performed. Graph QA remains NOT_RUN unless an existing GraphML is "
            "explicitly supplied.",
        ],
    }
    return report


def render_readiness_markdown(report: dict[str, Any]) -> str:
    """Render a concise, human-readable companion to the JSON report."""
    preflight = report["preflight"]
    lines = [
        "# Kathmandu OSM extraction readiness",
        "",
        f"- Run ID: `{report['run_id']}`",
        f"- Generated (UTC): `{report['generated_at_utc']}`",
        f"- Git HEAD: `{report['git'].get('revision') or 'NOT_AVAILABLE'}`",
        f"- Preflight: **{preflight['status']}**",
        f"- Extraction: **{report['extraction']['status']}**",
        f"- Graph QA: **{report['graph_qa']['status']}**",
        f"- Validation status: **{report['validation_status']}**",
        "",
        "## Study area",
        "",
        f"- Name: {report['study_area'].get('name')}",
        f"- OSM relation cross-check: `{report['study_area'].get('osm_relation_id')}`",
        f"- Area: {report['study_area'].get('area_km2_epsg32645')} km²",
        f"- CRS: `{report['study_area'].get('crs')}`",
        "- Scope: Kathmandu Metropolitan City pilot, not the full Kathmandu Valley.",
        "",
        "## Source provenance",
        "",
        f"- PBF: `{report['source_provenance']['pbf']['filename']}`",
        f"- PBF size: {report['source_provenance']['pbf']['size_bytes']} bytes",
        f"- PBF MD5: `{report['source_provenance']['pbf']['checksum']['actual']}`",
        f"- Boundary: `{report['source_provenance']['boundary']['filename']}`",
        f"- Boundary SHA-256: "
        f"`{(report['source_provenance']['boundary'].get('checksum') or {}).get('actual')}`",
        "",
        "## Preflight checks",
        "",
        "| Check | Status | Result |",
        "|---|---|---|",
    ]
    for check in preflight["checks"]:
        message = str(check["message"]).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{check['name']}` | **{check['status']}** | {message} |"
        )

    disk_check = next(
        (
            check
            for check in preflight["checks"]
            if check["name"] == "available_disk_space"
        ),
        {},
    )
    available = disk_check.get("available_bytes")
    extraction_status = report["extraction"]["status"]
    graph_qa = report["graph_qa"]
    graph_qa_status = graph_qa["status"]
    if extraction_status == "NOT_RUN":
        operation_summary = "No extraction was run."
    else:
        operation_summary = f"Extraction status: `{extraction_status}`."
    if graph_qa_status == "NOT_RUN":
        operation_summary += " Graph QA was not run."
    else:
        operation_summary += f" Graph QA status: `{graph_qa_status}`."
    operations = report.get("operations") or {}
    if operations.get("pbf_parsed") is False:
        operation_summary += " No PBF records were parsed."

    lines.extend(
        [
            "",
            "## Extraction and graph QA",
            "",
            operation_summary
            + " An input checksum match is not an extraction result.",
            f"Available disk space measured: "
            f"{available if available is not None else 'NOT_AVAILABLE'} bytes. "
            "Total required space remains unknown because the PBF was not scanned.",
        ]
    )
    graph_results = graph_qa.get("results")
    if isinstance(graph_results, dict):
        graph_summary = graph_results.get("graph", {})
        integrity = graph_results.get("integrity", {})
        spatial = graph_results.get("spatial", {})
        connectivity = graph_results.get("connectivity", {})
        attributes = graph_results.get("attributes", {})
        policy = graph_results.get("access_policy", {})
        lines.extend(
            [
                "",
                f"- GraphML input: `{graph_qa.get('input_file')}` "
                f"({graph_qa.get('input_size_bytes')} bytes; SHA-256 "
                f"`{graph_qa.get('input_sha256')}`)",
                f"- Graph: {graph_summary.get('node_count')} nodes, "
                f"{graph_summary.get('edge_count')} edges; CRS "
                f"`{graph_summary.get('crs')}`",
                f"- Integrity: **{integrity.get('status', 'NOT_AVAILABLE')}**",
                f"- Spatial: **{spatial.get('status', 'NOT_AVAILABLE')}**; "
                f"{spatial.get('outside_area_edge_count')} outside-area edges; "
                f"{spatial.get('boundary_crossing_edge_count')} boundary-crossing edges",
                f"- Connectivity: **{connectivity.get('status', 'NOT_AVAILABLE')}**; "
                f"{(connectivity.get('weak_components') or {}).get('count')} weak "
                f"components",
                f"- Attributes: **{attributes.get('status', 'NOT_AVAILABLE')}**",
                f"- Access policy: **{policy.get('status', 'NOT_AVAILABLE')}**; "
                f"derived membership {policy.get('derived_policy_membership_counts', {})}; "
                f"routing review {policy.get('routing_eligibility_triage_counts', {})}",
            ]
        )
        for heading, items in (
            ("Graph QA errors", graph_results.get("errors", [])),
            ("Graph QA warnings", graph_results.get("warnings", [])),
        ):
            if items:
                lines.extend(["", f"### {heading}", ""])
                lines.extend(
                    f"- `{item.get('code')}`: {item.get('message')} "
                    f"(affected features: {item.get('affected_count')})"
                    for item in items[:50]
                )
                if len(items) > 50:
                    lines.append(f"- {len(items) - 50} additional findings are in JSON.")
    lines.extend(["", "## Known limitations", ""])
    lines.extend(f"- {item}" for item in report["known_limitations"])
    lines.extend(
        [
            "",
            "OSM road-network results are not vehicle counts, observed traffic "
            "flow, calibrated travel times, or a calibrated SUMO model.",
            "",
        ]
    )
    return "\n".join(lines)


def write_readiness_reports(
    report: dict[str, Any],
    *,
    json_path: str | Path,
    markdown_path: str | Path,
) -> tuple[Path, Path]:
    """Write unique JSON and Markdown reports without overwriting existing files."""
    json_target = Path(json_path)
    markdown_target = Path(markdown_path)
    if json_target.resolve(strict=False) == markdown_target.resolve(strict=False):
        raise ValueError("JSON and Markdown report paths must be different")
    for target in (json_target, markdown_target):
        if target.exists() or target.is_symlink():
            raise FileExistsError(
                f"refusing to overwrite readiness report: {target.name}"
            )
        target.parent.mkdir(parents=True, exist_ok=True)

    json_text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    markdown_text = render_readiness_markdown(report)
    staged: list[tuple[Path, Path]] = []
    try:
        for target, text in (
            (json_target, json_text),
            (markdown_target, markdown_text),
        ):
            temporary = target.with_name(
                f".{target.name}.tmp-{uuid4().hex}"
            )
            with temporary.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
            staged.append((temporary, target))
    except OSError:
        for temporary, _ in staged:
            temporary.unlink(missing_ok=True)
        raise
    for temporary, target in staged:
        os.replace(temporary, target)
    return json_target, markdown_target
