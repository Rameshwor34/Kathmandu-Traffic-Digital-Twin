"""Source-data integrity and provenance verification.

This module answers one question precisely: *is this the file we think it is?*
It never parses OSM data, never reads geometry, and never claims that a hashed
file was successfully consumed. Those are separate, later measurements.

Three checksum outcomes are kept distinct on purpose:

* ``verified``  — a pin was declared and the observed digest matches it.
* ``unpinned``  — no pin was declared; only the observed digest is known.
* a raised :class:`ChecksumMismatch` — a pin was declared and did not match.

Collapsing the last two into "unpinned" would let a corrupted download proceed
as if nothing were configured, so a mismatch is always an error.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MD5 = re.compile(r"^[0-9a-f]{32}$")
_CHUNK = 1024 * 1024

CHECKSUM_VERIFIED = "verified"
CHECKSUM_UNPINNED = "unpinned"


class ProvenanceError(ValueError):
    """Raised when a source file cannot be identified or trusted."""


class ChecksumMismatch(ProvenanceError):
    """Raised when an observed digest contradicts a declared pin."""

    def __init__(
        self,
        *,
        label: str,
        algorithm: str,
        expected: str,
        observed: str,
    ) -> None:
        self.label = label
        self.algorithm = algorithm
        self.expected = expected
        self.observed = observed
        super().__init__(
            f"{label} {algorithm} mismatch (expected {expected}, got {observed})"
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "algorithm": self.algorithm,
            "expected": self.expected,
            "observed": self.observed,
        }


@dataclass(frozen=True)
class FileIdentity:
    """Durable identity of one file on disk."""

    size_bytes: int
    sha256: str
    md5: str | None = None

    def __post_init__(self) -> None:
        if self.size_bytes <= 0:
            raise ProvenanceError("a source file must not be empty")
        if not _SHA256.match(self.sha256):
            raise ProvenanceError("sha256 must be a lowercase 64-character hex digest")
        if self.md5 is not None and not _MD5.match(self.md5):
            raise ProvenanceError("md5 must be a lowercase 32-character hex digest")

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
        }
        if self.md5 is not None:
            payload["md5"] = self.md5
        return payload


@dataclass(frozen=True)
class SourceVerification:
    """Result of checking one source file against its declared pins."""

    label: str
    identity: FileIdentity
    checksum_status: str
    declared_md5: str | None = None
    declared_sha256: str | None = None
    source_url: str | None = None

    def __post_init__(self) -> None:
        if self.checksum_status not in (CHECKSUM_VERIFIED, CHECKSUM_UNPINNED):
            raise ProvenanceError(
                f"checksum_status must be {CHECKSUM_VERIFIED!r} or "
                f"{CHECKSUM_UNPINNED!r}, got {self.checksum_status!r}"
            )
        pinned = self.declared_md5 is not None or self.declared_sha256 is not None
        if self.checksum_status == CHECKSUM_VERIFIED and not pinned:
            raise ProvenanceError(
                "a verified source must record at least one declared digest"
            )
        if self.checksum_status == CHECKSUM_UNPINNED and pinned:
            raise ProvenanceError(
                "an unpinned source must not record a declared digest"
            )

    @property
    def is_pinned(self) -> bool:
        return self.checksum_status == CHECKSUM_VERIFIED

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "label": self.label,
            "checksum_status": self.checksum_status,
            **self.identity.as_dict(),
        }
        if self.declared_md5 is not None:
            payload["declared_md5"] = self.declared_md5
        if self.declared_sha256 is not None:
            payload["declared_sha256"] = self.declared_sha256
        if self.source_url is not None:
            payload["source_url"] = self.source_url
        return payload


def _normalize_pin(value: str | None, pattern: re.Pattern[str], label: str) -> str | None:
    """Normalize a declared digest, rejecting malformed pins explicitly.

    A malformed pin is an operator error, not an unpinned source: silently
    treating it as absent would disable verification without telling anyone.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ProvenanceError(f"declared {label} must be a string or None")
    normalized = value.strip().lower()
    if not normalized:
        return None
    if not pattern.match(normalized):
        raise ProvenanceError(
            f"declared {label} is malformed: expected a hex digest, got {value!r}"
        )
    return normalized


def identify_file(
    path: str | Path,
    *,
    compute_md5: bool = False,
    label: str = "source",
) -> FileIdentity:
    """Measure a file's byte size and digests.

    Directories, symlinks and empty files are rejected. A symlink is rejected
    rather than followed because the resolved target could change between two
    runs of the same pinned pipeline.
    """
    candidate = Path(path)
    if candidate.is_symlink():
        raise ProvenanceError(f"{label} must not be a symlink: {candidate}")
    if not candidate.exists():
        raise ProvenanceError(f"{label} not found: {candidate}")
    if not candidate.is_file():
        raise ProvenanceError(f"{label} is not a regular file: {candidate}")
    try:
        size = candidate.stat().st_size
    except OSError as exc:
        raise ProvenanceError(f"cannot stat {label} at {candidate}: {exc}") from exc
    if size == 0:
        raise ProvenanceError(f"{label} is empty (0 bytes): {candidate}")

    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False) if compute_md5 else None
    try:
        with candidate.open("rb") as stream:
            for chunk in iter(lambda: stream.read(_CHUNK), b""):
                sha256.update(chunk)
                if md5 is not None:
                    md5.update(chunk)
    except OSError as exc:
        raise ProvenanceError(f"cannot read {label} at {candidate}: {exc}") from exc

    return FileIdentity(
        size_bytes=size,
        sha256=sha256.hexdigest(),
        md5=None if md5 is None else md5.hexdigest(),
    )


def verify_source(
    path: str | Path,
    *,
    expected_md5: str | None = None,
    expected_sha256: str | None = None,
    label: str = "source",
    source_url: str | None = None,
) -> SourceVerification:
    """Identify a source file and check it against any declared pins.

    Raises:
        ProvenanceError: the file is missing, empty, a symlink, unreadable, or a
            declared pin is malformed.
        ChecksumMismatch: a declared pin does not match the observed digest.
    """
    declared_md5 = _normalize_pin(expected_md5, _MD5, "MD5 pin")
    declared_sha256 = _normalize_pin(expected_sha256, _SHA256, "SHA-256 pin")

    identity = identify_file(
        path,
        compute_md5=declared_md5 is not None,
        label=label,
    )

    if declared_md5 is not None and identity.md5 != declared_md5:
        raise ChecksumMismatch(
            label=label,
            algorithm="MD5",
            expected=declared_md5,
            observed=identity.md5 or "not computed",
        )
    if declared_sha256 is not None and identity.sha256 != declared_sha256:
        raise ChecksumMismatch(
            label=label,
            algorithm="SHA-256",
            expected=declared_sha256,
            observed=identity.sha256,
        )

    pinned = declared_md5 is not None or declared_sha256 is not None
    return SourceVerification(
        label=label,
        identity=identity,
        checksum_status=CHECKSUM_VERIFIED if pinned else CHECKSUM_UNPINNED,
        declared_md5=declared_md5,
        declared_sha256=declared_sha256,
        source_url=source_url,
    )


@dataclass(frozen=True)
class SourceIntegrityGuard:
    """Snapshot a source identity and re-assert it has not changed.

    Source datasets must never be modified in place. The guard makes that
    requirement checkable at the end of a run instead of assumed.
    """

    label: str
    path: Path
    expected: FileIdentity

    @classmethod
    def capture(
        cls,
        path: str | Path,
        *,
        label: str = "source",
        compute_md5: bool = True,
    ) -> SourceIntegrityGuard:
        candidate = Path(path)
        return cls(
            label=label,
            path=candidate,
            expected=identify_file(candidate, compute_md5=compute_md5, label=label),
        )

    def verify_unchanged(self) -> None:
        """Raise if the file's identity changed since capture."""
        observed = identify_file(
            self.path,
            compute_md5=self.expected.md5 is not None,
            label=self.label,
        )
        if observed.size_bytes != self.expected.size_bytes:
            raise ProvenanceError(
                f"{self.label} size changed during the run: "
                f"{self.expected.size_bytes} -> {observed.size_bytes} bytes"
            )
        if observed.sha256 != self.expected.sha256:
            raise ProvenanceError(
                f"{self.label} content changed during the run: "
                f"{self.expected.sha256} -> {observed.sha256}"
            )


def fingerprint_bytes(payload: bytes, *, label: str = "content") -> str:
    """SHA-256 of in-memory content, used for configuration fingerprints."""
    if not isinstance(payload, (bytes, bytearray)):
        raise ProvenanceError(f"{label} must be bytes")
    if len(payload) == 0:
        raise ProvenanceError(f"{label} must not be empty")
    return hashlib.sha256(bytes(payload)).hexdigest()


def fingerprint_file(path: str | Path, *, label: str = "file") -> str:
    """SHA-256 of a file's bytes, without asserting any declared pin."""
    return identify_file(path, label=label).sha256


def _file_mode(path: Path) -> int | None:
    try:
        return path.stat().st_mode & 0o777
    except OSError:
        return None


def is_within(path: str | Path, root: str | Path) -> bool:
    """True when ``path`` resolves inside ``root``.

    Uses real path containment, so ``a/../../b`` is judged by its destination.
    """
    try:
        Path(os.path.realpath(path)).relative_to(os.path.realpath(root))
    except (ValueError, OSError):
        return False
    return True


__all__ = [
    "CHECKSUM_UNPINNED",
    "CHECKSUM_VERIFIED",
    "ChecksumMismatch",
    "FileIdentity",
    "ProvenanceError",
    "SourceIntegrityGuard",
    "SourceVerification",
    "fingerprint_bytes",
    "fingerprint_file",
    "identify_file",
    "is_within",
    "verify_source",
]
