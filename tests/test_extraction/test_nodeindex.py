"""Tests for node-index planning and run-owned scratch directories."""

from __future__ import annotations

import os

import pytest

from traffic_twin.extraction.nodeindex import (
    INDEX_MARKER_NAME,
    INDEX_STORE_NAME,
    MEMORY_MAP_TYPE,
    NodeIndexError,
    create_index_scratch_dir,
    ensure_store_absent,
    index_map_type,
    plan_index,
    remove_owned_directory,
    validate_run_id,
    verify_owned_directory,
)

RUN_ID = "abc123"


# -- run identifiers ---------------------------------------------------------


def test_run_id_accepts_alphanumeric_ascii() -> None:
    assert validate_run_id("a1B2") == "a1B2"


@pytest.mark.parametrize("value", ["", "abc-123", "abc 123", "ünicode", "a/b"])
def test_run_id_rejects_unsafe_values(value) -> None:
    with pytest.raises(NodeIndexError, match="invalid"):
        validate_run_id(value)


def test_run_id_rejects_non_strings() -> None:
    with pytest.raises(NodeIndexError, match="invalid"):
        validate_run_id(123)  # type: ignore[arg-type]


# -- map types ---------------------------------------------------------------


def test_memory_map_type_is_selected_without_a_path() -> None:
    assert index_map_type(None) == MEMORY_MAP_TYPE


def test_disk_map_type_embeds_the_store_path(tmp_path) -> None:
    assert index_map_type(tmp_path / "store").startswith("sparse_file_array,")


def test_plan_selects_memory_when_no_scratch_directory_is_given() -> None:
    plan = plan_index(RUN_ID)
    assert plan.kind == "memory"
    assert plan.store_path is None
    assert plan.is_disk_backed is False
    assert plan.as_dict()["map_type"] == MEMORY_MAP_TYPE


def test_plan_selects_disk_and_names_the_store(tmp_path) -> None:
    plan = plan_index(RUN_ID, scratch_dir=tmp_path)
    assert plan.kind == "disk"
    assert plan.store_path == tmp_path / INDEX_STORE_NAME
    assert plan.is_disk_backed is True
    assert plan.as_dict()["store_name"] == INDEX_STORE_NAME


# -- scratch directory creation ---------------------------------------------


def test_scratch_directory_is_marked_with_its_run_id(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    assert scratch.is_dir()
    assert (scratch / INDEX_MARKER_NAME).read_text(encoding="ascii") == RUN_ID
    verify_owned_directory(scratch, RUN_ID, "OSM index scratch directory")


def test_scratch_directory_name_embeds_the_run_id(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    assert RUN_ID in scratch.name


def test_invalid_run_id_is_rejected_before_creating_anything(tmp_path) -> None:
    with pytest.raises(NodeIndexError, match="internal extraction run ID is invalid"):
        create_index_scratch_dir("bad-id", parent=tmp_path)
    assert list(tmp_path.iterdir()) == []


# -- ownership verification -------------------------------------------------


def test_directory_without_a_marker_is_refused(tmp_path) -> None:
    with pytest.raises(NodeIndexError, match="run marker is missing or invalid"):
        verify_owned_directory(tmp_path, RUN_ID, "scratch")


def test_marker_from_another_run_is_refused(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    with pytest.raises(NodeIndexError, match="belongs to another run"):
        verify_owned_directory(scratch, "other1", "scratch")


def test_malformed_marker_is_refused(tmp_path) -> None:
    directory = tmp_path / "dir"
    directory.mkdir()
    (directory / INDEX_MARKER_NAME).write_text("not valid!", encoding="ascii")
    with pytest.raises(NodeIndexError, match="run marker is malformed"):
        verify_owned_directory(directory, RUN_ID, "scratch")


def test_malformed_expected_run_id_is_refused(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    with pytest.raises(NodeIndexError, match="expected run ID is malformed"):
        verify_owned_directory(scratch, "bad-id", "scratch")


def test_file_instead_of_directory_is_refused(tmp_path) -> None:
    candidate = tmp_path / "file"
    candidate.write_text("x", encoding="utf-8")
    with pytest.raises(NodeIndexError, match="not a directory owned by this run"):
        verify_owned_directory(candidate, RUN_ID, "scratch")


def test_symlinked_directory_is_refused(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    link = tmp_path / "link"
    try:
        os.symlink(scratch, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this host")
    with pytest.raises(NodeIndexError, match="not a directory owned by this run"):
        verify_owned_directory(link, RUN_ID, "scratch")


# -- removal -----------------------------------------------------------------


def test_owned_directory_is_removed(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    remove_owned_directory(scratch, RUN_ID, "scratch")
    assert not scratch.exists()


def test_removing_a_missing_directory_is_a_no_op(tmp_path) -> None:
    remove_owned_directory(tmp_path / "absent", RUN_ID, "scratch")


def test_unowned_directory_is_never_removed(tmp_path) -> None:
    precious = tmp_path / "precious"
    precious.mkdir()
    (precious / "data.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(NodeIndexError, match="run marker is missing"):
        remove_owned_directory(precious, RUN_ID, "scratch")
    assert (precious / "data.txt").read_text(encoding="utf-8") == "keep"


def test_directory_owned_by_another_run_is_never_removed(tmp_path) -> None:
    scratch = create_index_scratch_dir(RUN_ID, parent=tmp_path)
    with pytest.raises(NodeIndexError, match="belongs to another run"):
        remove_owned_directory(scratch, "other1", "scratch")
    assert scratch.exists()


# -- store safety ------------------------------------------------------------


def test_absent_store_is_accepted(tmp_path) -> None:
    ensure_store_absent(tmp_path / INDEX_STORE_NAME)


def test_existing_store_is_refused(tmp_path) -> None:
    store = tmp_path / INDEX_STORE_NAME
    store.write_bytes(b"\x00" * 8)
    with pytest.raises(NodeIndexError, match="already exists"):
        ensure_store_absent(store)
