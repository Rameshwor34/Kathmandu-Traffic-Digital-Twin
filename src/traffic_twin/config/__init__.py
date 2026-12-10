"""Safe loading and consistency checks for project YAML configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import yaml

from traffic_twin.extraction.policy import REQUIRED_ACCESS_TAGS


PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_FILES = {
    "network": "network/network.yaml",
    "demand": "demand/demand.yaml",
    "perception": "perception/perception.yaml",
    "forecasting": "forecasting/forecasting.yaml",
    "control": "control/control.yaml",
}


class ConfigError(ValueError):
    """Raised when a configuration cannot be safely loaded or validated."""


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader variant that rejects duplicate mapping keys."""


def _construct_unique_mapping(loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    loader.flatten_mapping(node)
    result: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in result
        except TypeError as exc:
            raise ConfigError(f"YAML mapping key must be hashable at line {key_node.start_mark.line + 1}") from exc
        if duplicate:
            raise ConfigError(f"duplicate YAML key {key!r} at line {key_node.start_mark.line + 1}")
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


def resolve_project_path(path: str | Path, project_root: str | Path = PROJECT_ROOT) -> Path:
    """Resolve a project-relative path and reject paths outside the project."""
    root = Path(project_root).resolve()
    candidate = Path(path)
    if candidate.is_absolute():
        raise ConfigError(f"expected a project-relative path, got {path!s}")
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ConfigError(f"path escapes project root: {path!s}") from exc
    return resolved


def load_config(path: str | Path, *, project_root: str | Path = PROJECT_ROOT) -> dict[str, Any]:
    """Safely load one YAML file, validating its root and schema version."""
    source = Path(path)
    if not source.is_absolute():
        source = resolve_project_path(source, project_root)
    try:
        content = source.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"cannot read config {source}: {exc}") from exc
    try:
        value = yaml.load(content, Loader=_UniqueKeyLoader)
    except ConfigError:
        raise
    except yaml.YAMLError as exc:
        raise ConfigError(f"malformed YAML in {source}: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigError(f"config root must be a mapping: {source}")
    validate_config(value, source=source)
    return value


def validate_config(config: Mapping[str, Any], *, source: str | Path = "<config>") -> None:
    """Check shared schema and domain constraints for a parsed config."""
    label = str(source)
    version = config.get("schema_version")
    if isinstance(version, bool) or version != 1:
        raise ConfigError(f"{label}: schema_version must be 1")

    _validate_osm_extraction(config, label)

    study_area = config.get("study_area")
    if isinstance(study_area, Mapping):
        aoi_id = study_area.get("aoi_id")
        if aoi_id is not None and (not isinstance(aoi_id, str) or not aoi_id.strip()):
            raise ConfigError(f"{label}: study_area.aoi_id must be a non-empty string")

    if "demand_model" in config:
        demand_model = config["demand_model"]
        if not isinstance(demand_model, Mapping):
            raise ConfigError(f"{label}: demand_model must be a mapping")
        seconds = demand_model.get("temporal_resolution_seconds")
        if not _positive_number(seconds):
            raise ConfigError(f"{label}: demand temporal_resolution_seconds must be positive")
    if "perception_pipeline" in config:
        counting = config.get("counting")
        if not isinstance(counting, Mapping):
            raise ConfigError(f"{label}: counting must be a mapping")
        seconds = counting.get("interval_seconds")
        if not _positive_number(seconds):
            raise ConfigError(f"{label}: counting interval_seconds must be positive")
    if "data_splitting" in config:
        split = config["data_splitting"]
        if not isinstance(split, Mapping):
            raise ConfigError(f"{label}: data_splitting must be a mapping")
        fractions = [split.get(k) for k in ("train_fraction", "validation_fraction", "test_fraction")]
        if not all(_positive_number(x) for x in fractions) or abs(sum(fractions) - 1.0) > 1e-9:
            raise ConfigError(f"{label}: train/validation/test fractions must be positive and sum to 1")
    if "control_pipeline" in config:
        control = config["control_pipeline"]
        if not isinstance(control, Mapping):
            raise ConfigError(f"{label}: control_pipeline must be a mapping")
        if control.get("execution_environment") != "simulation_only":
            raise ConfigError(f"{label}: control execution must remain simulation_only")
        deployment = config.get("deployment")
        if not isinstance(deployment, Mapping):
            raise ConfigError(f"{label}: deployment must be a mapping")
        if deployment.get("real_world_signal_access") is not False:
            raise ConfigError(f"{label}: real_world_signal_access must be false")




def _validate_osm_extraction(config: Mapping[str, Any], label: str) -> None:
    """Validate the versioned mixed motor-vehicle extraction policy."""
    if "osm_extraction" not in config:
        return

    settings = config["osm_extraction"]
    if not isinstance(settings, Mapping):
        raise ConfigError(f"{label}: osm_extraction must be a mapping")

    provider = settings.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        raise ConfigError(f"{label}: osm_extraction.provider must be a non-empty string")

    if settings.get("network_type") != "motor_vehicle":
        raise ConfigError(
            f"{label}: osm_extraction.network_type must be 'motor_vehicle'"
        )

    if settings.get("road_selection_policy") != "kathmandu_mixed_motor_vehicle_v1":
        raise ConfigError(
            f"{label}: unsupported or missing road_selection_policy"
        )

    for key in ("simplify", "retain_all", "truncate_by_edge"):
        if not isinstance(settings.get(key), bool):
            raise ConfigError(
                f"{label}: osm_extraction.{key} must be a boolean"
            )

    if settings.get("custom_filter") is not None:
        raise ConfigError(
            f"{label}: osm_extraction.custom_filter must be null "
            "until custom filter semantics are implemented"
        )

    tags = settings.get("preserve_access_tags")
    if not isinstance(tags, list):
        raise ConfigError(
            f"{label}: osm_extraction.preserve_access_tags must be a list"
        )

    if any(not isinstance(tag, str) or not tag.strip() for tag in tags):
        raise ConfigError(
            f"{label}: preserve_access_tags must contain non-empty strings"
        )

    if len(tags) != len(set(tags)):
        raise ConfigError(
            f"{label}: preserve_access_tags must not contain duplicates"
        )

    missing_tags = sorted(REQUIRED_ACCESS_TAGS - set(tags))
    if missing_tags:
        raise ConfigError(
            f"{label}: preserve_access_tags is missing required tags: "
            f"{', '.join(missing_tags)}"
        )

    _validate_aoi_contract(settings, label)


EXTRACTION_TIERS = ("L1_valley", "L2_corridor", "L3_junction")


def _validate_aoi_contract(settings: Mapping[str, Any], label: str) -> None:
    """Validate the OPTIONAL M2-U1 AOI contract fields (ADR 2026-12-10).

    Every field is optional: absent fields take the documented defaults at
    plan time, so existing configs remain valid unmodified. Present fields
    must have the declared types/domains.
    """
    tier = settings.get("tier")
    if tier is not None and tier not in EXTRACTION_TIERS:
        raise ConfigError(
            f"{label}: osm_extraction.tier must be one of {EXTRACTION_TIERS}; got {tier!r}"
        )

    seed = settings.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ConfigError(f"{label}: osm_extraction.seed must be an integer")

    buffer_metres = settings.get("buffer_metres")
    if buffer_metres is not None and (
        isinstance(buffer_metres, bool)
        or not isinstance(buffer_metres, (int, float))
        or buffer_metres < 0
    ):
        raise ConfigError(f"{label}: osm_extraction.buffer_metres must be a non-negative number")

    output_dir = settings.get("output_dir")
    if output_dir is not None:
        if not isinstance(output_dir, str) or not output_dir.strip():
            raise ConfigError(f"{label}: osm_extraction.output_dir must be a non-empty string")
        # Raises ConfigError for absolute paths or escapes outside the project.
        resolve_project_path(output_dir)

    source_pbf_path = settings.get("source_pbf_path")
    if source_pbf_path is not None:
        if not isinstance(source_pbf_path, str) or not source_pbf_path.strip():
            raise ConfigError(f"{label}: osm_extraction.source_pbf_path must be a non-empty string")
        resolve_project_path(source_pbf_path)

    audit_tags = settings.get("audit_tags")
    if audit_tags is not None:
        if not isinstance(audit_tags, list) or any(
            not isinstance(tag, str) or not tag.strip() for tag in audit_tags
        ):
            raise ConfigError(f"{label}: osm_extraction.audit_tags must be a list of non-empty strings")
        if len(audit_tags) != len(set(audit_tags)):
            raise ConfigError(f"{label}: osm_extraction.audit_tags must not contain duplicates")

def _positive_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _walk_items(value: Any):
    if isinstance(value, dict):
        for key, child in value.items():
            yield str(key), child
            yield from _walk_items(child)


def validate_all_configs(config_dir: str | Path = "configs", *, project_root: str | Path = PROJECT_ROOT) -> dict[str, dict[str, Any]]:
    """Load all five project configs and check references and shared intervals."""
    configs: dict[str, dict[str, Any]] = {}
    for name, relative in CONFIG_FILES.items():
        configs[name] = load_config(Path(config_dir) / relative, project_root=project_root)

    root = Path(project_root).resolve()
    for name, config in configs.items():
        for key, value in _walk_items(config):
            if key == "path" and value is not None:
                try:
                    resolve_project_path(value, root)
                except (ConfigError, TypeError) as exc:
                    raise ConfigError(f"{name}: invalid project-relative path: {value!r}") from exc
            if key.endswith("_reference") and value not in (None, "not_selected"):
                try:
                    reference = resolve_project_path(value, root)
                except (ConfigError, TypeError) as exc:
                    raise ConfigError(f"{name}: invalid {key}: {value!r}") from exc
                if not reference.is_file():
                    raise ConfigError(f"{name}: {key} does not exist: {value}")

    demand_interval = configs["demand"]["demand_model"]["temporal_resolution_seconds"]
    forecast_interval = configs["forecasting"]["forecasting_pipeline"]["input"]["temporal_resolution_seconds"]
    control_interval = configs["control"]["control_pipeline"]["temporal_resolution_seconds"]
    perception_interval = configs["perception"]["counting"]["interval_seconds"]
    if len({demand_interval, forecast_interval, control_interval, perception_interval}) != 1:
        raise ConfigError("demand, perception, forecasting, and control intervals must agree")
    return configs


__all__ = ["CONFIG_FILES", "PROJECT_ROOT", "ConfigError", "load_config", "resolve_project_path", "validate_all_configs", "validate_config"]
