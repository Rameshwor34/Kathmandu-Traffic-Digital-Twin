"""Regression tests for .gitignore coverage of audit defects.

These tests assert that pytest temporary directories, project data
directories, and Unity build folders are ignored by git, while the
tracked data registry remains visible. They run `git check-ignore`
against the repository root so they stay coupled to the real ignore
rules rather than duplicating them.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _ignored(relative_path: str) -> bool:
    """Return True if git ignores the given repository-relative path.

    Uses --no-index so paths that do not yet exist on disk are still
    evaluated against the ignore rules. Directory patterns end with '/',
    so a trailing slash is preserved so git treats the query as a
    directory rather than a file.
    """
    abs_path = str(REPO_ROOT / relative_path)
    if relative_path.endswith("/") and not abs_path.endswith("/"):
        abs_path += "/"
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", abs_path],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    return result.returncode == 0


def _not_ignored(relative_path: str) -> bool:
    abs_path = str(REPO_ROOT / relative_path)
    result = subprocess.run(
        ["git", "check-ignore", "--quiet", "--no-index", abs_path],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    return result.returncode != 0


@pytest.mark.parametrize(
    "path",
    [
        ".pytest-tmp-abc123/",
        ".pytest-tmp-phase1-def456/",
        ".pytest-tmp-5-2-47ad/",
        "data/source/osm/kathmandu-metropolitan-pilot/",
        "data/generated/sumo/pilot.net.xml",
        "data/cache/tile-index/",
        "unity/F8Twin/Library/",
        "unity/F8Twin/Temp/",
        "unity/F8Twin/Logs/",
        "unity/F8Twin/obj/",
        "unity/F8Twin/Builds/",
        "unity/F8Twin/UserSettings/",
        "assets-local/stage/nepal-latest.osm.pbf",
        "assets-local/stage/dem.tif",
        "assets-local/stage/dem.tiff",
    ],
)
def test_gitignore_ignores_audit_defect_paths(path: str) -> None:
    assert _ignored(path), f"expected {path!r} to be git-ignored"


def test_gitignore_does_not_ignore_data_registry() -> None:
    assert _not_ignored("data/registry.yaml"), "data/registry.yaml must remain tracked"
