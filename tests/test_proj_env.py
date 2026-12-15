"""Unit tests for traffic_twin.proj_env (process-local PROJ isolation)."""

from __future__ import annotations

import os
from pathlib import Path

from traffic_twin.proj_env import isolate_proj_environment


def test_foreign_proj_paths_are_removed(tmp_path):
    venv = tmp_path / "venv"
    foreign = tmp_path / "PostgreSQL" / "18" / "share" / "contrib" / "postgis" / "proj"
    env = {"PROJ_LIB": str(foreign), "PROJ_DATA": str(foreign), "OTHER": "kept"}

    removed = isolate_proj_environment(env, prefix=venv, verbose=False)

    assert removed == {"PROJ_LIB": str(foreign), "PROJ_DATA": str(foreign)}
    assert env == {"OTHER": "kept"}


def test_foreign_gdal_data_is_removed_too(tmp_path):
    venv = tmp_path / "venv"
    foreign = tmp_path / "PostgreSQL" / "18" / "gdal-data"
    inside = venv / "Lib" / "site-packages" / "rasterio" / "gdal_data"
    env = {"GDAL_DATA": str(foreign)}
    assert isolate_proj_environment(env, prefix=venv, verbose=False) == {"GDAL_DATA": str(foreign)}
    env = {"GDAL_DATA": str(inside)}
    assert isolate_proj_environment(env, prefix=venv, verbose=False) == {}


def test_paths_inside_the_environment_are_kept(tmp_path):
    venv = tmp_path / "venv"
    inside = venv / "Lib" / "site-packages" / "rasterio" / "proj_data"
    env = {"PROJ_DATA": str(inside)}

    assert isolate_proj_environment(env, prefix=venv, verbose=False) == {}
    assert env == {"PROJ_DATA": str(inside)}


def test_mixed_path_list_counts_as_foreign(tmp_path):
    venv = tmp_path / "venv"
    value = os.pathsep.join([str(venv / "share" / "proj"), str(tmp_path / "elsewhere")])
    env = {"PROJ_LIB": value}

    assert isolate_proj_environment(env, prefix=venv, verbose=False) == {"PROJ_LIB": value}
    assert "PROJ_LIB" not in env


def test_unset_variables_are_untouched(tmp_path):
    env: dict[str, str] = {}
    assert isolate_proj_environment(env, prefix=tmp_path, verbose=False) == {}
    assert env == {}


def test_lookalike_prefix_is_not_treated_as_inside(tmp_path):
    venv = tmp_path / "venv"
    sibling = Path(str(venv) + "-other") / "proj"
    env = {"PROJ_DATA": str(sibling)}

    assert isolate_proj_environment(env, prefix=venv, verbose=False) == {"PROJ_DATA": str(sibling)}


def test_session_environment_has_no_foreign_proj_after_conftest():
    import sys

    for name in ("PROJ_LIB", "PROJ_DATA", "GDAL_DATA"):
        value = os.environ.get(name)
        if value is not None:
            assert all(
                Path(sys.prefix).resolve() in Path(part).resolve().parents
                for part in value.split(os.pathsep)
                if part.strip()
            )
