"""Tests for source identity, checksum pins and immutability guards."""

from __future__ import annotations

import hashlib
import os

import pytest

from traffic_twin.extraction.provenance import (
    CHECKSUM_UNPINNED,
    CHECKSUM_VERIFIED,
    ChecksumMismatch,
    FileIdentity,
    ProvenanceError,
    SourceIntegrityGuard,
    SourceVerification,
    fingerprint_bytes,
    fingerprint_file,
    identify_file,
    is_within,
    verify_source,
)

PAYLOAD = b"synthetic osm payload" * 64
DIGEST = hashlib.sha256(PAYLOAD).hexdigest()
MD5 = hashlib.md5(PAYLOAD, usedforsecurity=False).hexdigest()


@pytest.fixture()
def source_file(tmp_path):
    path = tmp_path / "nepal-latest.osm.pbf"
    path.write_bytes(PAYLOAD)
    return path


# -- identification -----------------------------------------------------------


def test_identify_file_measures_size_and_digests(source_file) -> None:
    identity = identify_file(source_file, compute_md5=True)
    assert identity.size_bytes == len(PAYLOAD)
    assert identity.sha256 == DIGEST
    assert identity.md5 == MD5


def test_md5_is_not_computed_unless_requested(source_file) -> None:
    assert identify_file(source_file).md5 is None


def test_missing_file_is_reported_with_its_path(tmp_path) -> None:
    with pytest.raises(ProvenanceError, match="not found"):
        identify_file(tmp_path / "absent.pbf")


def test_empty_file_is_rejected(tmp_path) -> None:
    empty = tmp_path / "empty.pbf"
    empty.write_bytes(b"")
    with pytest.raises(ProvenanceError, match="empty \\(0 bytes\\)"):
        identify_file(empty)


def test_directory_is_rejected(tmp_path) -> None:
    with pytest.raises(ProvenanceError, match="not a regular file"):
        identify_file(tmp_path)


def test_symlink_is_rejected_rather_than_followed(tmp_path, source_file) -> None:
    link = tmp_path / "link.pbf"
    try:
        os.symlink(source_file, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this host")
    with pytest.raises(ProvenanceError, match="must not be a symlink"):
        identify_file(link)


# -- pin verification ---------------------------------------------------------


def test_matching_pins_are_verified(source_file) -> None:
    result = verify_source(
        source_file,
        expected_sha256=DIGEST,
        expected_md5=MD5,
        label="snapshot PBF",
        source_url="https://example.invalid/nepal-latest.osm.pbf",
    )
    assert result.checksum_status == CHECKSUM_VERIFIED
    assert result.is_pinned is True
    assert result.declared_md5 == MD5
    assert result.declared_sha256 == DIGEST
    assert result.source_url.startswith("https://")


def test_without_pins_the_source_is_unpinned_not_verified(source_file) -> None:
    result = verify_source(source_file, label="snapshot PBF")
    assert result.checksum_status == CHECKSUM_UNPINNED
    assert result.is_pinned is False
    assert result.declared_md5 is None
    assert result.declared_sha256 is None


def test_md5_mismatch_names_expected_and_observed(source_file) -> None:
    wrong = "0" * 32
    with pytest.raises(ChecksumMismatch) as captured:
        verify_source(source_file, expected_md5=wrong, label="snapshot PBF")
    message = str(captured.value)
    assert "snapshot PBF MD5 mismatch" in message
    assert wrong in message
    assert MD5 in message
    assert captured.value.as_dict()["algorithm"] == "MD5"


def test_sha256_mismatch_is_detected(source_file) -> None:
    with pytest.raises(ChecksumMismatch, match="SHA-256 mismatch"):
        verify_source(source_file, expected_sha256="0" * 64, label="snapshot PBF")


def test_matched_md5_but_mismatched_sha256_still_fails(source_file) -> None:
    """A stale MD5 pin must not excuse a changed SHA-256 pin."""
    with pytest.raises(ChecksumMismatch, match="SHA-256 mismatch"):
        verify_source(source_file, expected_md5=MD5, expected_sha256="1" * 64)


def test_malformed_pin_is_an_error_not_an_unpinned_source(source_file) -> None:
    with pytest.raises(ProvenanceError, match="malformed"):
        verify_source(source_file, expected_md5="not-a-digest")


def test_blank_pin_is_treated_as_absent(source_file) -> None:
    result = verify_source(source_file, expected_md5="   ")
    assert result.checksum_status == CHECKSUM_UNPINNED


def test_pins_are_case_insensitive_and_trimmed(source_file) -> None:
    result = verify_source(source_file, expected_md5=f"  {MD5.upper()}  ")
    assert result.checksum_status == CHECKSUM_VERIFIED


def test_verification_dict_never_claims_a_status_it_lacks(source_file) -> None:
    payload = verify_source(source_file, expected_sha256=DIGEST).as_dict()
    assert payload["checksum_status"] == CHECKSUM_VERIFIED
    assert payload["declared_sha256"] == DIGEST
    assert "declared_md5" not in payload


# -- value-object invariants --------------------------------------------------


def test_file_identity_rejects_empty_and_malformed_values() -> None:
    with pytest.raises(ProvenanceError, match="must not be empty"):
        FileIdentity(size_bytes=0, sha256=DIGEST)
    with pytest.raises(ProvenanceError, match="64-character hex"):
        FileIdentity(size_bytes=1, sha256="XYZ")
    with pytest.raises(ProvenanceError, match="32-character hex"):
        FileIdentity(size_bytes=1, sha256=DIGEST, md5="short")


def test_verified_status_requires_a_declared_pin() -> None:
    with pytest.raises(ProvenanceError, match="at least one declared digest"):
        SourceVerification(
            label="pbf",
            identity=FileIdentity(size_bytes=1, sha256=DIGEST),
            checksum_status=CHECKSUM_VERIFIED,
        )


def test_unpinned_status_must_not_carry_a_pin() -> None:
    with pytest.raises(ProvenanceError, match="must not record a declared digest"):
        SourceVerification(
            label="pbf",
            identity=FileIdentity(size_bytes=1, sha256=DIGEST),
            checksum_status=CHECKSUM_UNPINNED,
            declared_sha256=DIGEST,
        )


# -- immutability guard ------------------------------------------------------


def test_guard_accepts_an_unchanged_source(source_file) -> None:
    guard = SourceIntegrityGuard.capture(source_file, label="snapshot PBF")
    guard.verify_unchanged()


def test_guard_detects_content_change_at_equal_size(source_file) -> None:
    """A same-length rewrite must still be caught by the digest check."""
    guard = SourceIntegrityGuard.capture(source_file, label="snapshot PBF")
    source_file.write_bytes(b"X" * len(PAYLOAD))
    with pytest.raises(ProvenanceError, match="content changed during the run"):
        guard.verify_unchanged()


def test_guard_detects_truncation_as_a_size_change(source_file) -> None:
    guard = SourceIntegrityGuard.capture(source_file, label="snapshot PBF")
    source_file.write_bytes(b"x")
    with pytest.raises(ProvenanceError, match="size changed during the run"):
        guard.verify_unchanged()


def test_guard_detects_deletion(source_file) -> None:
    guard = SourceIntegrityGuard.capture(source_file, label="snapshot PBF")
    source_file.unlink()
    with pytest.raises(ProvenanceError, match="not found"):
        guard.verify_unchanged()


# -- fingerprints and containment -------------------------------------------


def test_fingerprint_file_equals_direct_sha256(source_file) -> None:
    assert fingerprint_file(source_file) == DIGEST


def test_fingerprint_bytes_rejects_empty_content() -> None:
    with pytest.raises(ProvenanceError, match="must not be empty"):
        fingerprint_bytes(b"")


def test_fingerprint_bytes_rejects_text() -> None:
    with pytest.raises(ProvenanceError, match="must be bytes"):
        fingerprint_bytes("text")  # type: ignore[arg-type]


def test_fingerprint_bytes_is_stable() -> None:
    assert fingerprint_bytes(PAYLOAD) == DIGEST == fingerprint_bytes(PAYLOAD)


def test_is_within_uses_resolved_containment(tmp_path) -> None:
    inside = tmp_path / "a" / "b.txt"
    inside.parent.mkdir()
    inside.write_text("x", encoding="utf-8")
    assert is_within(inside, tmp_path) is True
    assert is_within(tmp_path / "a" / ".." / ".." / "escape", tmp_path) is False
