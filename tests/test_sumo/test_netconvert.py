"""Tests for netconvert sample conversion (M4). Skips without SUMO."""

import os
from pathlib import Path

import pytest

from traffic_twin.sumo.netconvert import (
    clip_osm_xml,
    find_netconvert,
    parse_net_summary,
    run_netconvert,
    sumo_home,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"
NETCONVERT = find_netconvert()


@pytest.mark.requires_sumo
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_netconvert_fixture_lefthand(tmp_path):
    out = tmp_path / "mini.net.xml"
    result = run_netconvert(FIXTURE, out, lefthand=True)
    assert result["returncode"] == 0
    summary = parse_net_summary(out)
    assert summary["junctions"] >= 2
    assert summary["edges"] >= 1
    assert summary["connections"] >= 1
    assert summary["net_offset_xy"] is not None
    assert "utm" in (summary["proj_parameter"] or "").lower()
    assert summary["lefthand"] is True


@pytest.mark.requires_sumo
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_netconvert_lefthand_runs_and_differs_in_command(tmp_path):
    left = run_netconvert(FIXTURE, tmp_path / "l.net.xml", lefthand=True)
    right = run_netconvert(FIXTURE, tmp_path / "r.net.xml", lefthand=False)
    assert "--lefthand" in left["command"]
    assert "--lefthand" not in right["command"]
    assert parse_net_summary(tmp_path / "l.net.xml")["lefthand"] is True
    assert parse_net_summary(tmp_path / "r.net.xml")["lefthand"] is False


def test_clip_keeps_complete_ways(tmp_path):
    # Bbox covering nodes 1-2 only: way 101 (1-2) kept whole; way 102 (2-3-4)
    # touches node 2, so it is kept whole including nodes 3 and 4.
    out = tmp_path / "clip.osm.xml"
    counts = clip_osm_xml(FIXTURE, out, bbox=(85.309, 27.699, 85.3115, 27.7015))
    assert counts["ways_written"] == 2
    assert counts["nodes_written"] == 4
    text = out.read_text(encoding="utf-8")
    assert 'id="4"' in text  # complete-way clipping keeps node 4


def test_clip_empty_bbox(tmp_path):
    out = tmp_path / "clip.osm.xml"
    counts = clip_osm_xml(FIXTURE, out, bbox=(0.0, 0.0, 0.01, 0.01))
    assert counts == {"nodes_written": 0, "ways_written": 0}


@pytest.mark.requires_sumo
@pytest.mark.skipif(NETCONVERT is None, reason="netconvert not found (install eclipse-sumo into .venv)")
def test_locating_sumo_leaves_the_proj_environment_alone(tmp_path, monkeypatch):
    # "import sumo" sets PROJ_LIB/PROJ_DATA process-wide and breaks rasterio.
    for name in ("SUMO_HOME", "PROJ_LIB", "PROJ_DATA"):
        monkeypatch.delenv(name, raising=False)
    assert sumo_home() is not None
    run_netconvert(FIXTURE, tmp_path / "n.net.xml")
    assert "PROJ_LIB" not in os.environ and "PROJ_DATA" not in os.environ
