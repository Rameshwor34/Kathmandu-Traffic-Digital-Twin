"""Extraction configuration and road-selection policy validation.

This module turns the declarative `osm_extraction` configuration into an
explicit, validated :class:`PipelineSettings` object before any OSM data is
read. It enforces two different kinds of rule and keeps them distinguishable:

* **Schema rules** — a value has the wrong type or an unsupported spelling.
* **Project policies** — deliberate restrictions of this pipeline (for example:
  the run must never infer missing speed, capacity, or traffic counts).

Both raise :class:`PolicyError`, and every message names the exact key at fault
so an operator can fix the file without reading this source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Mapping

from traffic_twin.extraction.manifest import ExtractionPolicy, ManifestError

POLICY_ID = "kathmandu_mixed_motor_vehicle_v1"
SUPPORTED_NETWORK_TYPE = "motor_vehicle"

#: Tags the road-selection policy depends on. Extraction must preserve all of
#: them or later access decisions would be made on incomplete evidence.
REQUIRED_ACCESS_TAGS = frozenset(
    {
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
    }
)

#: Node tags that must survive graph construction, because traffic-control
#: semantics are attached to nodes rather than ways.
REQUIRED_CONTROL_NODE_TAGS = frozenset(
    {
        "highway",
        "junction",
        "traffic_signals",
        "traffic_signals:direction",
        "crossing",
    }
)

#: Inferences the project forbids: fabricating them would make a modelled value
#: indistinguishable from an observed one.
FORBIDDEN_INFERENCES = (
    "infer_missing_traffic_counts",
    "infer_missing_capacity",
    "infer_missing_speed",
)

DEFAULT_WORKER_TIMEOUT_SECONDS = 900
DEFAULT_MAX_EXTRACTION_SECONDS = 900

# A Windows drive prefix or UNC share is absolute regardless of the platform
# that parses it, so it is rejected explicitly rather than relying on
# `PurePosixPath.is_absolute()`, which reports False for "C:/out".
_WINDOWS_ABSOLUTE = re.compile(r"^(?:[A-Za-z]:|\\\\|//)")


class PolicyError(ValueError):
    """Raised when extraction configuration is missing, malformed, or unsupported."""


@dataclass(frozen=True)
class PipelineSettings:
    """Validated, immutable view of the extraction configuration."""

    policy: ExtractionPolicy
    max_extraction_seconds: int
    worker_timeout_seconds: int
    output_directory: str | None
    reports_directory: str | None
    retain_control_nodes: bool
    preserve_source_identifiers: bool

    def __post_init__(self) -> None:
        if self.worker_timeout_seconds <= 0:
            raise PolicyError("worker_timeout_seconds must be positive")
        if self.worker_timeout_seconds > self.max_extraction_seconds:
            raise PolicyError(
                "worker_timeout_seconds must not exceed max_extraction_seconds"
            )
        if not self.retain_control_nodes:
            raise PolicyError(
                "control-node retention is required: traffic-signal semantics "
                "live on OSM nodes, not ways"
            )

    @property
    def boundary_policy(self) -> str:
        """The declared boundary behaviour, derived from the truncation flag."""
        return "truncate_by_edge" if self.policy.truncate_by_edge else "truncate_vertices"

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy.policy_id,
            "boundary_policy": self.boundary_policy,
            "max_extraction_seconds": self.max_extraction_seconds,
            "worker_timeout_seconds": self.worker_timeout_seconds,
            "output_directory": self.output_directory,
            "reports_directory": self.reports_directory,
            "retain_control_nodes": self.retain_control_nodes,
            "preserve_source_identifiers": self.preserve_source_identifiers,
        }


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PolicyError(f"{label} must be a mapping")
    return value


def _boolean(settings: Mapping[str, Any], key: str) -> bool:
    value = settings.get(key)
    if not isinstance(value, bool):
        raise PolicyError(f"osm_extraction.{key} must be a boolean")
    return value


def _positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PolicyError(f"{label} must be a positive integer")
    return value


def _relative_container(value: Any, label: str) -> str | None:
    """Validate a project-relative POSIX directory path."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise PolicyError(f"{label} must be a non-empty string or null")
    normalized = value.strip().replace("\\", "/")
    path = PurePosixPath(normalized)
    if path.is_absolute() or _WINDOWS_ABSOLUTE.match(normalized):
        raise PolicyError(f"{label} must be project-relative: {value!r}")
    if ".." in path.parts:
        raise PolicyError(f"{label} must not escape the project: {value!r}")
    return path.as_posix()


def validate_access_tags(value: Any) -> tuple[str, ...]:
    """Validate the preserved access-tag list and report every missing tag."""
    if not isinstance(value, list):
        raise PolicyError("osm_extraction.preserve_access_tags must be a list")
    if not value:
        raise PolicyError("osm_extraction.preserve_access_tags must not be empty")
    normalized: list[str] = []
    for tag in value:
        if not isinstance(tag, str) or not tag.strip():
            raise PolicyError(
                "osm_extraction.preserve_access_tags must contain non-empty strings"
            )
        normalized.append(tag.strip())
    if len(set(normalized)) != len(normalized):
        raise PolicyError(
            "osm_extraction.preserve_access_tags must not contain duplicates"
        )
    missing = sorted(REQUIRED_ACCESS_TAGS - set(normalized))
    if missing:
        raise PolicyError(
            "osm_extraction.preserve_access_tags is missing required tags: "
            + ", ".join(missing)
        )
    return tuple(normalized)


def _validate_data_quality(config: Mapping[str, Any]) -> tuple[bool, bool]:
    """Return (retain_control_nodes, preserve_source_identifiers)."""
    block = config.get("data_quality")
    if block is None:
        return True, True
    block = _mapping(block, "data_quality")

    for key in FORBIDDEN_INFERENCES:
        value = block.get(key, False)
        if value is not False:
            raise PolicyError(
                f"data_quality.{key} must be false: this pipeline must never "
                "present an inferred value as an observation"
            )

    preserve_tags = block.get("preserve_osm_tags", True)
    if preserve_tags is not False and not isinstance(preserve_tags, bool):
        raise PolicyError("data_quality.preserve_osm_tags must be a boolean")

    identifiers = block.get("preserve_source_identifiers", True)
    if not isinstance(identifiers, bool):
        raise PolicyError("data_quality.preserve_source_identifiers must be a boolean")
    if not identifiers:
        raise PolicyError(
            "data_quality.preserve_source_identifiers must be true: OSM IDs are "
            "required for every later provenance check"
        )
    return True, identifiers


def load_pipeline_settings(
    config: Mapping[str, Any],
    *,
    max_extraction_seconds: int = DEFAULT_MAX_EXTRACTION_SECONDS,
    worker_timeout_seconds: int | None = None,
    output_directory: str | None = None,
    reports_directory: str | None = None,
) -> PipelineSettings:
    """Validate a parsed network configuration into pipeline settings.

    Execution-scoped values (timeouts, output directories) may be supplied by
    the caller; the declarative configuration supplies everything else.
    """
    if not isinstance(config, Mapping):
        raise PolicyError("configuration must be a mapping")

    settings = _mapping(config.get("osm_extraction"), "osm_extraction")

    provider = settings.get("provider")
    if not isinstance(provider, str) or not provider.strip():
        raise PolicyError("osm_extraction.provider must be a non-empty string")

    network_type = settings.get("network_type")
    if network_type != SUPPORTED_NETWORK_TYPE:
        raise PolicyError(
            f"osm_extraction.network_type must be {SUPPORTED_NETWORK_TYPE!r}, "
            f"got {network_type!r}"
        )

    policy_id = settings.get("road_selection_policy")
    if policy_id != POLICY_ID:
        raise PolicyError(
            f"osm_extraction.road_selection_policy must be {POLICY_ID!r}, "
            f"got {policy_id!r}"
        )

    simplify = _boolean(settings, "simplify")
    retain_all = _boolean(settings, "retain_all")
    truncate_by_edge = _boolean(settings, "truncate_by_edge")

    if settings.get("custom_filter") is not None:
        raise PolicyError(
            "osm_extraction.custom_filter must be null until custom filter "
            "semantics are implemented"
        )

    if not retain_all:
        raise PolicyError(
            "osm_extraction.retain_all must be true: a truncated extraction "
            "must not silently drop disconnected components"
        )

    access_tags = validate_access_tags(settings.get("preserve_access_tags"))

    retain_control_nodes, preserve_identifiers = _validate_data_quality(config)

    study_area = config.get("study_area")
    if study_area is not None:
        study_area = _mapping(study_area, "study_area")
        boundary = study_area.get("boundary")
        if boundary is not None:
            boundary = _mapping(boundary, "study_area.boundary")
            feature_filter = boundary.get("feature_filter")
            if feature_filter is not None and not _mapping(
                feature_filter, "study_area.boundary.feature_filter"
            ):
                raise PolicyError(
                    "study_area.boundary.feature_filter must select at least one property"
                )

    maximum = _positive_int(max_extraction_seconds, "max_extraction_seconds")
    timeout = (
        DEFAULT_WORKER_TIMEOUT_SECONDS
        if worker_timeout_seconds is None
        else _positive_int(worker_timeout_seconds, "worker_timeout_seconds")
    )
    if timeout > maximum:
        raise PolicyError(
            f"worker_timeout_seconds ({timeout}) must not exceed "
            f"max_extraction_seconds ({maximum})"
        )

    try:
        policy = ExtractionPolicy(
            policy_id=str(policy_id),
            network_type=str(network_type),
            simplify=simplify,
            retain_all=retain_all,
            truncate_by_edge=truncate_by_edge,
            preserve_access_tags=access_tags,
            custom_filter=None,
        )
    except ManifestError as exc:  # pragma: no cover - guarded above
        raise PolicyError(f"invalid extraction policy: {exc}") from exc

    return PipelineSettings(
        policy=policy,
        max_extraction_seconds=maximum,
        worker_timeout_seconds=timeout,
        output_directory=_relative_container(output_directory, "output_directory"),
        reports_directory=_relative_container(reports_directory, "reports_directory"),
        retain_control_nodes=retain_control_nodes,
        preserve_source_identifiers=preserve_identifiers,
    )


__all__ = [
    "DEFAULT_MAX_EXTRACTION_SECONDS",
    "DEFAULT_WORKER_TIMEOUT_SECONDS",
    "FORBIDDEN_INFERENCES",
    "POLICY_ID",
    "PipelineSettings",
    "PolicyError",
    "REQUIRED_ACCESS_TAGS",
    "REQUIRED_CONTROL_NODE_TAGS",
    "SUPPORTED_NETWORK_TYPE",
    "load_pipeline_settings",
    "validate_access_tags",
]
