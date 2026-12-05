"""Versioned, validated extraction manifest contract.

The manifest is the authoritative record of *what* an extraction run consumed,
*how* it was configured, and *what* it produced. It deliberately separates:

* **declared** configuration values (what the operator asked for),
* **measured** values (what the run actually observed),
* **inferred** values (derived by assumption, never observable).

A downstream consumer must be able to tell those three apart without reading
the pipeline source. The schema is versioned and validation is strict: unknown
keys are rejected so that a schema change cannot be made silently.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

MANIFEST_SCHEMA_VERSION = 1
MANIFEST_TOOL_NAME = "traffic_twin.extraction"

METRIC_ORIGINS = frozenset({"measured", "declared", "inferred", "not_available"})
PUBLICATION_STATUSES = frozenset({"staged", "published", "failed"})
SOURCE_ROLES = ("pbf", "boundary")

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[0-9A-Za-z]{1,64}$")
# Absolute in POSIX ("/x") or Windows ("C:\\x", "\\\\server\\share") form.
# Manifest paths are portable identifiers, so both spellings are rejected on
# every platform: `Path(...).is_absolute()` alone is platform-dependent and
# would accept "/x" on Windows while rejecting it on POSIX.
_ABSOLUTE_PATH = re.compile(r"^(?:/|[A-Za-z]:|\\\\)")
_UTC_TIMESTAMP = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$"
)


class ManifestError(ValueError):
    """Raised when a manifest is structurally invalid or self-inconsistent."""


# ---------------------------------------------------------------------------
# primitive value objects
# ---------------------------------------------------------------------------


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ManifestError(f"{label} must be a mapping")
    return value


def _check_keys(
    payload: Mapping[str, Any],
    label: str,
    *,
    required: Iterable[str],
    optional: Iterable[str] = (),
) -> None:
    allowed = set(required) | set(optional)
    unknown = sorted(set(payload) - allowed)
    if unknown:
        raise ManifestError(f"{label} has unknown keys: {', '.join(unknown)}")
    missing = sorted(set(required) - set(payload))
    if missing:
        raise ManifestError(f"{label} is missing keys: {', '.join(missing)}")


def _require_hex64(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _HEX64.match(value):
        raise ManifestError(f"{label} must be a lowercase 64-character hex digest")
    return value


def _require_positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ManifestError(f"{label} must be a non-negative integer")
    return value


def _require_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{label} must be a non-empty string")
    return value


def _require_bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ManifestError(f"{label} must be a boolean")
    return value


def _require_choice(value: Any, label: str, choices: Iterable[str]) -> str:
    allowed = tuple(choices)
    if value not in allowed:
        raise ManifestError(f"{label} must be one of: {', '.join(allowed)}")
    return str(value)


def _require_utc_timestamp(value: Any, label: str) -> str:
    if not isinstance(value, str) or not _UTC_TIMESTAMP.match(value):
        raise ManifestError(f"{label} must be an ISO-8601 UTC timestamp ending in 'Z'")
    try:
        datetime.strptime(value.replace("Z", "+0000"), "%Y-%m-%dT%H:%M:%S.%f%z" if "." in value else "%Y-%m-%dT%H:%M:%S%z")
    except ValueError as exc:
        raise ManifestError(f"{label} is not a valid UTC timestamp: {value}") from exc
    return value


def utc_now() -> str:
    """Return a canonical UTC timestamp string used by manifests."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_json(payload: Any) -> str:
    """Serialize deterministically so equal payloads hash identically."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest_payload(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MetricValue:
    """A single reported value together with its epistemic origin."""

    value: float | int | str | None
    origin: str
    unit: str | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        _require_choice(self.origin, "metric origin", METRIC_ORIGINS)
        if self.origin == "not_available":
            if self.value is not None:
                raise ManifestError(
                    "a not_available metric must not carry a value; "
                    "reporting a number would imply it was observed"
                )
        elif self.value is None:
            raise ManifestError(f"{self.origin} metric must carry a value")
        if isinstance(self.value, bool):
            raise ManifestError("metric values must be numeric, textual, or absent")
        if isinstance(self.value, float) and self.value != self.value:
            raise ManifestError("metric values must not be NaN")

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"value": self.value, "origin": self.origin}
        if self.unit is not None:
            payload["unit"] = self.unit
        if self.note is not None:
            payload["note"] = self.note
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> MetricValue:
        payload = _require_mapping(payload, label)
        _check_keys(payload, label, required=("value", "origin"), optional=("unit", "note"))
        return cls(
            value=payload["value"],
            origin=payload["origin"],
            unit=payload.get("unit"),
            note=payload.get("note"),
        )


@dataclass(frozen=True)
class SourceFileIdentity:
    """Identity of one consumed source file.

    ``md5`` is optional because it may be recorded only for sources whose
    published checksum is MD5 (the Geofabrik PBF pin). ``sha256`` is always
    required: it is the durable identity used by later stages.
    """

    role: str
    name: str
    size_bytes: int
    sha256: str
    md5: str | None = None
    source_url: str | None = None
    checksum_status: str = "verified"

    def __post_init__(self) -> None:
        _require_choice(self.role, "source role", SOURCE_ROLES)
        _require_text(self.name, f"{self.role} source name")
        _require_positive_int(self.size_bytes, f"{self.role} source size_bytes")
        if self.size_bytes == 0:
            raise ManifestError(f"{self.role} source must not be zero bytes")
        _require_hex64(self.sha256, f"{self.role} source sha256")
        if self.md5 is not None and not re.match(r"^[0-9a-f]{32}$", self.md5):
            raise ManifestError(f"{self.role} source md5 must be a lowercase 32-character hex digest")
        _require_choice(
            self.checksum_status,
            f"{self.role} checksum_status",
            ("verified", "unpinned", "not_checked"),
        )

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "role": self.role,
            "name": self.name,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "checksum_status": self.checksum_status,
        }
        if self.md5 is not None:
            payload["md5"] = self.md5
        if self.source_url is not None:
            payload["source_url"] = self.source_url
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> SourceFileIdentity:
        payload = _require_mapping(payload, label)
        _check_keys(
            payload,
            label,
            required=("role", "name", "size_bytes", "sha256"),
            optional=("md5", "source_url", "checksum_status"),
        )
        return cls(
            role=payload["role"],
            name=payload["name"],
            size_bytes=payload["size_bytes"],
            sha256=payload["sha256"],
            md5=payload.get("md5"),
            source_url=payload.get("source_url"),
            checksum_status=payload.get("checksum_status", "verified"),
        )


@dataclass(frozen=True)
class ExtractionPolicy:
    """The declared road-selection policy, recorded verbatim."""

    policy_id: str
    network_type: str
    simplify: bool
    retain_all: bool
    truncate_by_edge: bool
    preserve_access_tags: tuple[str, ...]
    custom_filter: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.policy_id, "policy_id")
        _require_text(self.network_type, "network_type")
        for name in ("simplify", "retain_all", "truncate_by_edge"):
            _require_bool(getattr(self, name), name)
        if not isinstance(self.preserve_access_tags, tuple):
            raise ManifestError("preserve_access_tags must be a tuple of tag names")
        if not self.preserve_access_tags:
            raise ManifestError("preserve_access_tags must not be empty")
        for tag in self.preserve_access_tags:
            _require_text(tag, "preserve_access_tags entry")
        if len(set(self.preserve_access_tags)) != len(self.preserve_access_tags):
            raise ManifestError("preserve_access_tags must not contain duplicates")
        if self.custom_filter is not None and not isinstance(self.custom_filter, str):
            raise ManifestError("custom_filter must be a string or None")

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "network_type": self.network_type,
            "simplify": self.simplify,
            "retain_all": self.retain_all,
            "truncate_by_edge": self.truncate_by_edge,
            "preserve_access_tags": list(self.preserve_access_tags),
            "custom_filter": self.custom_filter,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> ExtractionPolicy:
        payload = _require_mapping(payload, label)
        _check_keys(
            payload,
            label,
            required=(
                "policy_id",
                "network_type",
                "simplify",
                "retain_all",
                "truncate_by_edge",
                "preserve_access_tags",
            ),
            optional=("custom_filter",),
        )
        tags = payload["preserve_access_tags"]
        if not isinstance(tags, list):
            raise ManifestError(f"{label}.preserve_access_tags must be a list")
        return cls(
            policy_id=payload["policy_id"],
            network_type=payload["network_type"],
            simplify=payload["simplify"],
            retain_all=payload["retain_all"],
            truncate_by_edge=payload["truncate_by_edge"],
            preserve_access_tags=tuple(tags),
            custom_filter=payload.get("custom_filter"),
        )


@dataclass(frozen=True)
class DerivedOutput:
    """One file produced by the run, with its durable content identity."""

    kind: str
    relative_path: str
    size_bytes: int
    sha256: str

    def __post_init__(self) -> None:
        _require_text(self.kind, "output kind")
        path = _require_text(self.relative_path, "output relative_path")
        if _ABSOLUTE_PATH.match(path) or Path(path).is_absolute():
            raise ManifestError(f"output path must be project-relative: {path}")
        if ".." in Path(path).parts:
            raise ManifestError(f"output path must not escape the project: {path}")
        if "\\" in path:
            raise ManifestError(f"output path must use forward slashes: {path}")
        _require_positive_int(self.size_bytes, "output size_bytes")
        _require_hex64(self.sha256, "output sha256")

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "relative_path": self.relative_path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> DerivedOutput:
        payload = _require_mapping(payload, label)
        _check_keys(
            payload,
            label,
            required=("kind", "relative_path", "size_bytes", "sha256"),
        )
        return cls(
            kind=payload["kind"],
            relative_path=payload["relative_path"],
            size_bytes=payload["size_bytes"],
            sha256=payload["sha256"],
        )


@dataclass(frozen=True)
class GraphDimensions:
    """Observed graph size. All values are measured after reload, not assumed."""

    node_count: int
    directed_edge_count: int
    weak_component_count: int
    largest_weak_component_nodes: int

    def __post_init__(self) -> None:
        for name in (
            "node_count",
            "directed_edge_count",
            "weak_component_count",
            "largest_weak_component_nodes",
        ):
            _require_positive_int(getattr(self, name), name)
        if self.largest_weak_component_nodes > self.node_count:
            raise ManifestError(
                "largest_weak_component_nodes cannot exceed node_count"
            )
        if self.node_count and self.weak_component_count == 0:
            raise ManifestError(
                "a graph with nodes must report at least one weak component"
            )

    def as_dict(self) -> dict[str, int]:
        return {
            "node_count": self.node_count,
            "directed_edge_count": self.directed_edge_count,
            "weak_component_count": self.weak_component_count,
            "largest_weak_component_nodes": self.largest_weak_component_nodes,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> GraphDimensions:
        payload = _require_mapping(payload, label)
        _check_keys(
            payload,
            label,
            required=(
                "node_count",
                "directed_edge_count",
                "weak_component_count",
                "largest_weak_component_nodes",
            ),
        )
        return cls(**{key: payload[key] for key in payload})


@dataclass(frozen=True)
class PublicationRecord:
    """How (and whether) the staged output became the published output."""

    status: str
    staging_relative_path: str | None = None
    completed_utc: str | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        _require_choice(self.status, "publication status", PUBLICATION_STATUSES)
        if self.staging_relative_path is not None:
            path = _require_text(self.staging_relative_path, "staging_relative_path")
            if (
                _ABSOLUTE_PATH.match(path)
                or Path(path).is_absolute()
                or ".." in Path(path).parts
            ):
                raise ManifestError("staging path must be project-relative and contained")
        if self.completed_utc is not None:
            _require_utc_timestamp(self.completed_utc, "publication completed_utc")
        if self.status == "published" and self.completed_utc is None:
            raise ManifestError("a published record must carry completed_utc")

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"status": self.status}
        if self.staging_relative_path is not None:
            payload["staging_relative_path"] = self.staging_relative_path
        if self.completed_utc is not None:
            payload["completed_utc"] = self.completed_utc
        if self.note is not None:
            payload["note"] = self.note
        return payload

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any], label: str) -> PublicationRecord:
        payload = _require_mapping(payload, label)
        _check_keys(
            payload,
            label,
            required=("status",),
            optional=("staging_relative_path", "completed_utc", "note"),
        )
        return cls(
            status=payload["status"],
            staging_relative_path=payload.get("staging_relative_path"),
            completed_utc=payload.get("completed_utc"),
            note=payload.get("note"),
        )


# ---------------------------------------------------------------------------
# the manifest itself
# ---------------------------------------------------------------------------

_TOP_LEVEL_REQUIRED = (
    "schema_version",
    "run_id",
    "created_utc",
    "generator",
    "git",
    "study_area",
    "sources",
    "config",
    "policy",
    "parameters",
    "outputs",
    "graph",
    "metrics",
    "publication",
)


@dataclass(frozen=True)
class ExtractionManifest:
    """Self-describing record of one reproducible extraction run."""

    run_id: str
    created_utc: str
    generator: Mapping[str, Any]
    git: Mapping[str, Any]
    study_area: Mapping[str, Any]
    sources: Mapping[str, SourceFileIdentity]
    config: Mapping[str, Any]
    policy: ExtractionPolicy
    parameters: Mapping[str, Any]
    outputs: tuple[DerivedOutput, ...]
    graph: GraphDimensions | None
    metrics: Mapping[str, MetricValue]
    publication: PublicationRecord
    schema_version: int = MANIFEST_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != MANIFEST_SCHEMA_VERSION:
            raise ManifestError(
                f"unsupported manifest schema_version {self.schema_version!r}; "
                f"this build understands {MANIFEST_SCHEMA_VERSION}"
            )
        if not isinstance(self.run_id, str) or not _RUN_ID.match(self.run_id):
            raise ManifestError("run_id must be 1-64 ASCII alphanumeric characters")
        _require_utc_timestamp(self.created_utc, "created_utc")
        _require_mapping(self.generator, "generator")
        _require_mapping(self.git, "git")
        _require_mapping(self.study_area, "study_area")
        _require_mapping(self.config, "config")
        _require_mapping(self.parameters, "parameters")
        _require_mapping(self.metrics, "metrics")

        if not isinstance(self.sources, Mapping):
            raise ManifestError("sources must be a mapping keyed by role")
        missing_sources = [role for role in SOURCE_ROLES if role not in self.sources]
        if missing_sources:
            raise ManifestError(
                "sources is missing required roles: " + ", ".join(missing_sources)
            )
        for role, identity in self.sources.items():
            if not isinstance(identity, SourceFileIdentity):
                raise ManifestError(f"sources[{role}] must be a SourceFileIdentity")
            if identity.role != role:
                raise ManifestError(
                    f"sources[{role}] declares role {identity.role!r}"
                )
        if not isinstance(self.policy, ExtractionPolicy):
            raise ManifestError("policy must be an ExtractionPolicy")
        if not isinstance(self.publication, PublicationRecord):
            raise ManifestError("publication must be a PublicationRecord")
        if self.graph is not None and not isinstance(self.graph, GraphDimensions):
            raise ManifestError("graph must be GraphDimensions or None")

        if not isinstance(self.outputs, tuple) or not all(
            isinstance(item, DerivedOutput) for item in self.outputs
        ):
            raise ManifestError("outputs must be a tuple of DerivedOutput")
        paths = [item.relative_path for item in self.outputs]
        if len(set(paths)) != len(paths):
            raise ManifestError("outputs must not repeat a relative path")

        for key, metric in self.metrics.items():
            if not isinstance(key, str) or not key:
                raise ManifestError("metric keys must be non-empty strings")
            if not isinstance(metric, MetricValue):
                raise ManifestError(f"metrics[{key}] must be a MetricValue")

        if self.publication.status == "published" and self.graph is None:
            raise ManifestError("a published extraction must record graph dimensions")

        _require_text(self.study_area.get("name"), "study_area.name")

    # -- serialization ----------------------------------------------------

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "created_utc": self.created_utc,
            "generator": dict(self.generator),
            "git": dict(self.git),
            "study_area": dict(self.study_area),
            "sources": {
                role: identity.as_dict()
                for role, identity in sorted(self.sources.items())
            },
            "config": dict(self.config),
            "policy": self.policy.as_dict(),
            "parameters": dict(self.parameters),
            "outputs": [item.as_dict() for item in self.outputs],
            "graph": None if self.graph is None else self.graph.as_dict(),
            "metrics": {
                key: metric.as_dict() for key, metric in sorted(self.metrics.items())
            },
            "publication": self.publication.as_dict(),
        }
        return payload

    def to_json(self) -> str:
        """Deterministic JSON text; two identical runs serialize identically."""
        return json.dumps(self.as_dict(), indent=2, sort_keys=True) + "\n"

    def fingerprint(self) -> str:
        """Content digest of the manifest, excluding volatile timestamps."""
        payload = self.as_dict()
        payload.pop("created_utc", None)
        publication = dict(payload["publication"])
        publication.pop("completed_utc", None)
        payload["publication"] = publication
        return digest_payload(payload)

    def write(self, path: str | Path) -> Path:
        """Write atomically so a crash cannot leave a truncated manifest."""
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(
            prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
        )
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
                stream.write(self.to_json())
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, destination)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        return destination

    # -- deserialization --------------------------------------------------

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> ExtractionManifest:
        data = _require_mapping(payload, "manifest")
        _check_keys(data, "manifest", required=_TOP_LEVEL_REQUIRED)

        version = data["schema_version"]
        if isinstance(version, bool) or version != MANIFEST_SCHEMA_VERSION:
            raise ManifestError(
                f"manifest schema_version must be {MANIFEST_SCHEMA_VERSION}, got {version!r}"
            )

        generator = _require_mapping(data["generator"], "generator")
        _check_keys(
            generator,
            "generator",
            required=("tool", "version", "python"),
            optional=("platform", "executable"),
        )

        git = _require_mapping(data["git"], "git")
        _check_keys(
            git,
            "git",
            required=("revision", "working_tree_dirty"),
            optional=("status",),
        )
        if git["revision"] is not None and not isinstance(git["revision"], str):
            raise ManifestError("git.revision must be a string or null")
        if not isinstance(git["working_tree_dirty"], bool) and git["working_tree_dirty"] is not None:
            raise ManifestError("git.working_tree_dirty must be a boolean or null")

        study_area = _require_mapping(data["study_area"], "study_area")
        _check_keys(
            study_area,
            "study_area",
            required=("name", "osm_relation_id", "crs_geographic", "crs_projected"),
            optional=("area_km2", "scope_note"),
        )
        _require_text(study_area["name"], "study_area.name")
        _require_positive_int(study_area["osm_relation_id"], "study_area.osm_relation_id")
        _require_text(study_area["crs_geographic"], "study_area.crs_geographic")
        _require_text(study_area["crs_projected"], "study_area.crs_projected")

        sources_payload = _require_mapping(data["sources"], "sources")
        _check_keys(sources_payload, "sources", required=SOURCE_ROLES)
        sources = {
            role: SourceFileIdentity.from_dict(sources_payload[role], f"sources.{role}")
            for role in SOURCE_ROLES
        }

        config = _require_mapping(data["config"], "config")
        _check_keys(
            config,
            "config",
            required=("path", "sha256", "policy_id"),
        )
        _require_text(config["path"], "config.path")
        _require_hex64(config["sha256"], "config.sha256")
        _require_text(config["policy_id"], "config.policy_id")

        parameters = _require_mapping(data["parameters"], "parameters")
        _check_keys(
            parameters,
            "parameters",
            required=("max_extraction_seconds",),
            optional=("worker_timeout_seconds", "node_index_map_type", "output_directory"),
        )
        _require_positive_int(
            parameters["max_extraction_seconds"], "parameters.max_extraction_seconds"
        )

        outputs_payload = data["outputs"]
        if not isinstance(outputs_payload, list):
            raise ManifestError("outputs must be a list")
        outputs = tuple(
            DerivedOutput.from_dict(item, f"outputs[{index}]")
            for index, item in enumerate(outputs_payload)
        )

        graph_payload = data["graph"]
        graph = (
            None
            if graph_payload is None
            else GraphDimensions.from_dict(graph_payload, "graph")
        )

        metrics_payload = _require_mapping(data["metrics"], "metrics")
        metrics = {
            key: MetricValue.from_dict(value, f"metrics.{key}")
            for key, value in metrics_payload.items()
        }

        return cls(
            run_id=data["run_id"],
            created_utc=data["created_utc"],
            generator=dict(generator),
            git=dict(git),
            study_area=dict(study_area),
            sources=sources,
            config=dict(config),
            policy=ExtractionPolicy.from_dict(data["policy"], "policy"),
            parameters=dict(parameters),
            outputs=outputs,
            graph=graph,
            metrics=metrics,
            publication=PublicationRecord.from_dict(data["publication"], "publication"),
            schema_version=version,
        )

    @classmethod
    def from_json(cls, text: str) -> ExtractionManifest:
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ManifestError(f"manifest is not valid JSON: {exc}") from exc
        return cls.from_dict(payload)

    @classmethod
    def read(cls, path: str | Path) -> ExtractionManifest:
        source = Path(path)
        try:
            return cls.from_json(source.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ManifestError(f"cannot read manifest at {source}: {exc}") from exc


def build_manifest(
    *,
    run_id: str,
    generator: Mapping[str, Any],
    git: Mapping[str, Any],
    study_area: Mapping[str, Any],
    sources: Mapping[str, SourceFileIdentity],
    config: Mapping[str, Any],
    policy: ExtractionPolicy,
    parameters: Mapping[str, Any],
    outputs: Iterable[DerivedOutput] = (),
    graph: GraphDimensions | None = None,
    metrics: Mapping[str, MetricValue] | None = None,
    publication: PublicationRecord | None = None,
    created_utc: str | None = None,
) -> ExtractionManifest:
    """Assemble a manifest, filling in the run timestamp when omitted."""
    return ExtractionManifest(
        run_id=run_id,
        created_utc=created_utc or utc_now(),
        generator=dict(generator),
        git=dict(git),
        study_area=dict(study_area),
        sources=dict(sources),
        config=dict(config),
        policy=policy,
        parameters=dict(parameters),
        outputs=tuple(outputs),
        graph=graph,
        metrics=dict(metrics or {}),
        publication=publication or PublicationRecord(status="staged"),
    )


__all__ = [
    "DerivedOutput",
    "ExtractionManifest",
    "ExtractionPolicy",
    "GraphDimensions",
    "MANIFEST_SCHEMA_VERSION",
    "MANIFEST_TOOL_NAME",
    "METRIC_ORIGINS",
    "ManifestError",
    "MetricValue",
    "PublicationRecord",
    "SourceFileIdentity",
    "build_manifest",
    "canonical_json",
    "digest_payload",
    "utc_now",
]
