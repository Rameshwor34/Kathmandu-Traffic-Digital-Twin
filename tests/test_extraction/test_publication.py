"""Tests for atomic output publication and run ownership."""

from __future__ import annotations

import pytest

from traffic_twin.extraction.publication import (
    RUN_MARKER_NAME,
    PublicationError,
    StagingArea,
    require_output_file,
    staging_path,
)

RUN_ID = "run42"


def test_staging_path_is_a_sibling_of_the_target(tmp_path) -> None:
    target = tmp_path / "out" / "pilot"
    staging = staging_path(target, RUN_ID)
    assert staging.parent == target.parent
    assert staging.name.startswith(f".{target.name}.staging-")


def test_staging_path_rejects_an_invalid_run_id(tmp_path) -> None:
    with pytest.raises(Exception, match="invalid"):
        staging_path(tmp_path / "out", "bad-id")


def test_create_marks_the_staging_directory(tmp_path) -> None:
    area = StagingArea.create(tmp_path / "pilot", RUN_ID)
    assert area.staging.is_dir()
    assert (area.staging / RUN_MARKER_NAME).read_text(encoding="ascii") == RUN_ID
    assert not area.target.exists()


def test_create_refuses_an_existing_target(tmp_path) -> None:
    target = tmp_path / "pilot"
    target.mkdir()
    with pytest.raises(PublicationError, match="refusing to overwrite"):
        StagingArea.create(target, RUN_ID)


def test_create_does_not_clobber_an_existing_staging_directory(tmp_path) -> None:
    StagingArea.create(tmp_path / "pilot", RUN_ID)
    with pytest.raises(PublicationError, match="already exists"):
        StagingArea.create(tmp_path / "pilot", RUN_ID)


def test_publish_moves_the_staged_content(tmp_path) -> None:
    area = StagingArea.create(tmp_path / "pilot", RUN_ID)
    (area.staging / "graph.graphml").write_text("<graphml/>", encoding="utf-8")
    published = area.publish()
    assert published == area.target
    assert (published / "graph.graphml").read_text(encoding="utf-8") == "<graphml/>"
    assert not area.staging.exists()


def test_publish_never_replaces_an_existing_target(tmp_path) -> None:
    target = tmp_path / "pilot"
    area = StagingArea.create(target, RUN_ID)
    (area.staging / "new.txt").write_text("new", encoding="utf-8")
    target.mkdir()
    (target / "old.txt").write_text("old", encoding="utf-8")
    with pytest.raises(PublicationError, match="refusing to replace"):
        area.publish()
    assert (target / "old.txt").read_text(encoding="utf-8") == "old"


def test_discard_removes_only_the_staging_directory(tmp_path) -> None:
    area = StagingArea.create(tmp_path / "pilot", RUN_ID)
    area.discard()
    assert not area.staging.exists()
    assert not area.target.exists()


def test_verify_detects_a_replaced_marker(tmp_path) -> None:
    area = StagingArea.create(tmp_path / "pilot", RUN_ID)
    (area.staging / RUN_MARKER_NAME).write_text("intruder", encoding="ascii")
    with pytest.raises(PublicationError, match="belongs to another run"):
        area.verify()


def test_verify_detects_a_deleted_staging_directory(tmp_path) -> None:
    import shutil

    area = StagingArea.create(tmp_path / "pilot", RUN_ID)
    shutil.rmtree(area.staging)
    with pytest.raises(PublicationError, match="not a directory owned by this run"):
        area.verify()


def test_non_sibling_staging_is_rejected(tmp_path) -> None:
    with pytest.raises(PublicationError, match="must be a sibling"):
        StagingArea(
            target=tmp_path / "a" / "pilot",
            staging=tmp_path / "b" / "pilot",
            run_id=RUN_ID,
        )


def test_identical_staging_and_target_are_rejected(tmp_path) -> None:
    with pytest.raises(PublicationError, match="must differ"):
        StagingArea(
            target=tmp_path / "pilot",
            staging=tmp_path / "pilot",
            run_id=RUN_ID,
        )


def test_require_output_file_accepts_a_non_empty_file(tmp_path) -> None:
    path = tmp_path / "graph.graphml"
    path.write_text("<graphml/>", encoding="utf-8")
    assert require_output_file(path, "GraphML") == path


def test_require_output_file_rejects_empty_and_missing_files(tmp_path) -> None:
    empty = tmp_path / "empty.graphml"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(PublicationError, match="missing or empty"):
        require_output_file(empty, "GraphML")
    with pytest.raises(PublicationError, match="missing or empty"):
        require_output_file(tmp_path / "absent.graphml", "GraphML")
