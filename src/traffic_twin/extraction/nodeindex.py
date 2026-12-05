"""Node-location index construction and worker lifecycle guarantees.

The extraction worker needs a node-location index that covers *every* node in
the source file, not only the nodes inside the study area: a way that leaves and
re-enters the boundary needs its intermediate coordinates to be recognised as
missing rather than silently dropped.

Two properties matter operationally:

* **Ownership.** Scratch and staging directories created by a run carry a run-ID
  marker. Cleanup refuses to touch a directory it cannot prove it owns, so an
  interrupted run can never delete an unrelated directory.
* **Bounded memory.** A disk-backed ``sparse_file_array`` index is used when a
  scratch directory is available; the in-memory ``sparse_mem_array`` variant
  exists only for direct callers and tests.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

INDEX_MARKER_NAME = ".traffic-twin-run-id"
INDEX_PREFIX = "traffic-twin-osm-index"
INDEX_STORE_NAME = "node-locations.store"

MEMORY_MAP_TYPE = "sparse_mem_array"

MapKind = Literal["memory", "disk"]


class NodeIndexError(ValueError):
    """Raised when a node index cannot be planned or safely cleaned up."""


def validate_run_id(run_id: str, *, label: str = "internal extraction run ID") -> str:
    """Reject run IDs that cannot be embedded safely in a path or marker."""
    if not isinstance(run_id, str) or not run_id:
        raise NodeIndexError(f"{label} is invalid")
    if not run_id.isascii() or not run_id.isalnum():
        raise NodeIndexError(f"{label} is invalid")
    return run_id


def index_map_type(index_path: str | Path | None) -> str:
    """Return the pyosmium map type for a memory- or disk-backed index."""
    if index_path is None:
        return MEMORY_MAP_TYPE
    return f"sparse_file_array,{Path(index_path)}"


def verify_owned_directory(directory: str | Path, run_id: str, label: str) -> None:
    """Assert that ``directory`` is a real directory marked with ``run_id``.

    Raises:
        NodeIndexError: the path is a symlink or not a directory, the run ID is
            malformed, the marker is missing/malformed, or the marker belongs to
            a different run.
    """
    candidate = Path(directory)
    if candidate.is_symlink() or not candidate.is_dir():
        raise NodeIndexError(
            f"refusing to remove or use {label} at {candidate}: "
            "not a directory owned by this run"
        )
    if not isinstance(run_id, str) or not run_id.isascii() or not run_id.isalnum():
        raise NodeIndexError(
            f"refusing to remove or use {label} at {candidate}: "
            "expected run ID is malformed"
        )

    marker_path = candidate / INDEX_MARKER_NAME
    if marker_path.is_symlink() or not marker_path.is_file():
        raise NodeIndexError(
            f"refusing to remove or use {label} at {candidate}: "
            "run marker is missing or invalid"
        )
    try:
        marker_run_id = marker_path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError) as exc:
        raise NodeIndexError(
            f"could not verify {label} ownership at {candidate}: {exc}"
        ) from exc
    if not marker_run_id.isascii() or not marker_run_id.isalnum():
        raise NodeIndexError(
            f"refusing to remove or use {label} at {candidate}: "
            "run marker is malformed"
        )
    if marker_run_id != run_id:
        raise NodeIndexError(
            f"refusing to remove or use {label} at {candidate}: run marker "
            "belongs to another run"
        )


def remove_owned_directory(directory: str | Path, run_id: str, label: str) -> None:
    """Remove an owned directory, doing nothing when it never existed."""
    candidate = Path(directory)
    if not candidate.exists() and not candidate.is_symlink():
        return
    verify_owned_directory(candidate, run_id, label)
    try:
        shutil.rmtree(candidate)
    except OSError as exc:
        raise NodeIndexError(
            f"could not remove owned {label} at {candidate}: {exc}"
        ) from exc


def create_index_scratch_dir(run_id: str, *, parent: str | Path | None = None) -> Path:
    """Create a marked scratch directory for a disk-backed node index."""
    try:
        validate_run_id(run_id)
    except NodeIndexError as exc:
        raise NodeIndexError("internal extraction run ID is invalid") from exc

    try:
        scratch_dir = Path(
            tempfile.mkdtemp(
                prefix=f"{INDEX_PREFIX}-{run_id}-",
                dir=None if parent is None else str(parent),
            )
        )
    except OSError as exc:
        raise NodeIndexError(
            f"could not create OSM index scratch directory: {exc}"
        ) from exc

    try:
        (scratch_dir / INDEX_MARKER_NAME).write_text(run_id, encoding="ascii")
    except OSError as exc:
        try:
            scratch_dir.rmdir()
        except OSError as cleanup_error:
            raise NodeIndexError(
                f"could not mark OSM index scratch directory at {scratch_dir}: "
                f"{exc}; empty directory cleanup failed: {cleanup_error}"
            ) from exc
        raise NodeIndexError(
            f"could not mark OSM index scratch directory at {scratch_dir}: {exc}"
        ) from exc
    return scratch_dir


@dataclass(frozen=True)
class NodeIndexPlan:
    """Where and how the worker will store node locations."""

    run_id: str
    kind: MapKind
    scratch_dir: Path | None
    store_path: Path | None

    @property
    def map_type(self) -> str:
        return index_map_type(self.store_path)

    @property
    def is_disk_backed(self) -> bool:
        return self.kind == "disk"

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "run_id": self.run_id,
            "kind": self.kind,
            "map_type": self.map_type.split(",")[0],
        }
        if self.store_path is not None:
            payload["store_name"] = self.store_path.name
        return payload


def plan_index(run_id: str, *, scratch_dir: str | Path | None = None) -> NodeIndexPlan:
    """Describe the index layout without creating anything.

    ``scratch_dir=None`` selects the in-memory map, which is only appropriate
    for direct callers that already hold the source in a single process.
    """
    validate_run_id(run_id)
    if scratch_dir is None:
        return NodeIndexPlan(run_id=run_id, kind="memory", scratch_dir=None, store_path=None)
    directory = Path(scratch_dir)
    return NodeIndexPlan(
        run_id=run_id,
        kind="disk",
        scratch_dir=directory,
        store_path=directory / INDEX_STORE_NAME,
    )


def ensure_store_absent(store_path: str | Path) -> None:
    """Refuse to reuse an existing sparse store, which would mix two runs."""
    candidate = Path(store_path)
    if candidate.exists():
        raise NodeIndexError(
            f"OSM node-location index file already exists: {candidate}"
        )


__all__ = [
    "INDEX_MARKER_NAME",
    "INDEX_PREFIX",
    "INDEX_STORE_NAME",
    "MEMORY_MAP_TYPE",
    "MapKind",
    "NodeIndexError",
    "NodeIndexPlan",
    "create_index_scratch_dir",
    "ensure_store_absent",
    "index_map_type",
    "plan_index",
    "remove_owned_directory",
    "validate_run_id",
    "verify_owned_directory",
]
