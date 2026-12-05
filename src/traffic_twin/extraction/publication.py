"""Atomic output publication and recovery.

Publication must never destroy a previous valid output, and an interrupted run
must never be able to delete a directory it did not create. The guarantees are:

1. All work happens in a sibling staging directory on the same volume, so the
   final step is a single rename rather than a cross-device copy.
2. The staging directory carries a run-ID marker; removal verifies it first.
3. The target is required to be absent before publication. Overwriting is a
   separate, explicit decision that this module refuses to make.
4. A failure or timeout discards only the staging directory this run owns.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from traffic_twin.extraction.nodeindex import (
    INDEX_MARKER_NAME as RUN_MARKER_NAME,
    NodeIndexError,
    remove_owned_directory,
    validate_run_id,
    verify_owned_directory,
)


class PublicationError(ValueError):
    """Raised when an output cannot be staged or published safely."""


def staging_path(output_dir: str | Path, run_id: str) -> Path:
    """Return the sibling staging path for an output directory.

    The path is a *sibling* so staging and publication share a volume; a
    temporary directory elsewhere would turn publication into a cross-device
    copy that cannot be atomic.
    """
    validate_run_id(run_id)
    target = Path(output_dir)
    return target.parent / f".{target.name}.staging-{run_id}"


@dataclass(frozen=True)
class StagingArea:
    """A run-owned staging directory that can be published or discarded."""

    target: Path
    staging: Path
    run_id: str

    def __post_init__(self) -> None:
        if self.staging.parent.resolve() != self.target.parent.resolve():
            raise PublicationError(
                "staging directory must be a sibling of the output directory "
                "so publication stays on one volume"
            )
        if self.staging.name == self.target.name:
            raise PublicationError("staging and target paths must differ")

    @classmethod
    def create(
        cls,
        output_dir: str | Path,
        run_id: str,
        *,
        overwrite: bool = False,
    ) -> StagingArea:
        """Create a marked staging directory beside an absent target.

        Raises:
            PublicationError: the target already exists and ``overwrite`` is
                not set, or the staging path already exists.
        """
        target = Path(output_dir).absolute()
        if not overwrite and (target.exists() or target.is_symlink()):
            raise PublicationError(
                f"output directory already exists; refusing to overwrite: {target}"
            )
        staging = staging_path(target, run_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            staging.mkdir()
        except FileExistsError as exc:
            raise PublicationError(
                f"extraction staging directory already exists: {staging}"
            ) from exc
        try:
            (staging / RUN_MARKER_NAME).write_text(run_id, encoding="ascii")
        except OSError as exc:
            try:
                staging.rmdir()
            except OSError:
                pass
            raise PublicationError(
                f"could not mark staging directory at {staging}: {exc}"
            ) from exc
        return cls(target=target, staging=staging, run_id=run_id)

    def verify(self) -> None:
        """Assert the staging directory is still owned by this run."""
        try:
            verify_owned_directory(self.staging, self.run_id, "staging directory")
        except NodeIndexError as exc:
            raise PublicationError(str(exc)) from exc

    def publish(self) -> Path:
        """Atomically rename staging to the target and return the target."""
        self.verify()
        if not self.staging.is_dir():
            raise PublicationError(f"staging directory is missing: {self.staging}")
        if self.target.exists() or self.target.is_symlink():
            raise PublicationError(
                f"refusing to replace an existing output directory: {self.target}"
            )
        try:
            os.replace(self.staging, self.target)
        except OSError as exc:
            raise PublicationError(
                f"could not publish {self.staging} to {self.target}: {exc}"
            ) from exc
        return self.target

    def discard(self) -> None:
        """Remove only this run's staging directory."""
        try:
            remove_owned_directory(self.staging, self.run_id, "staging directory")
        except NodeIndexError as exc:
            raise PublicationError(str(exc)) from exc


def require_output_file(path: str | Path, label: str) -> Path:
    """Assert a produced artifact exists and is non-empty."""
    candidate = Path(path)
    if not candidate.is_file() or candidate.stat().st_size == 0:
        raise PublicationError(f"{label} output is missing or empty: {candidate.name}")
    return candidate


__all__ = [
    "PublicationError",
    "RUN_MARKER_NAME",
    "StagingArea",
    "require_output_file",
    "staging_path",
]
