"""Checks of the illustrative palace builder and the files the website's squares read."""

import json
import struct
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
shapely = pytest.importorskip("shapely")
if not hasattr(shapely, "constrained_delaunay_triangles"):
    pytest.skip("needs shapely 2.1", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import core120_palaces as palaces

COURT = shapely.Polygon([(0, 0), (24, 0), (24, 20), (0, 20)], [[(8, 7), (16, 7), (16, 13), (8, 13)]])


def areas(faces):
    return sum(np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2 * abs(n[1]) for t, n in faces)


def test_roof_covers_the_plan_and_leaves_the_courtyard_open():
    shell = palaces.Shell((0, 0))
    peak = palaces.pent(shell, COURT, 9.0, over=1.0, slope=0.6)
    plan = COURT.buffer(1.0, join_style="mitre")
    assert areas(shell.faces["tile"]) == pytest.approx(plan.area, rel=0.01)
    assert all(n[1] > 0 for _, n in shell.faces["tile"])
    points = np.concatenate([t for t, _ in shell.faces["tile"]])
    assert not any(shapely.Point(x, z).within(shapely.box(9.1, 8.1, 14.9, 11.9)) for x, _, z in points)
    assert points[:, 1].min() == pytest.approx(9.0 - 0.6)
    assert 9.0 < peak <= 9.0 + 0.6 * 4.6


def test_walls_face_outwards_and_into_courtyards():
    shell = palaces.Shell((0, 0))
    palaces.extrude(shell, "brick", COURT, 0, 9, False)
    for t, n in shell.faces["brick"]:
        x, _, z = t.mean(axis=0) + n * 0.1
        assert not COURT.contains(shapely.Point(x, z))


def test_build_writes_a_shell_and_keeps_windows_off_shared_walls(tmp_path, monkeypatch):
    monkeypatch.setattr(palaces, "PALACES", {1: ("Test court", "brick", 3, 9.0)})
    monkeypatch.setattr(palaces, "TOWERS", {})
    ring = [list(p) for p in COURT.exterior.coords]
    inner = [list(p) for p in COURT.interiors[0].coords]
    neighbour = [[24, 0], [34, 0], [34, 20], [24, 20], [24, 0]]
    done = palaces.build({"items": [{"id": 1, "outer": ring, "inner": [inner]}], "others": [neighbour]}, tmp_path)
    data = (tmp_path / "palace1.kmd").read_bytes()
    assert data[:4] == b"KMD1" and struct.unpack_from("<2I", data, 4) == (1, len(palaces.TILES))
    item = json.loads(json.dumps(done))["items"][0]
    assert len(item["rings"]) == 2
    kinds = {p["k"] for p in item["parts"]}
    assert {"pwin", "pdoor", "pstrut"} <= kinds
    assert not [p for p in item["parts"] if p["x"] > 23.9 and 1 < p["z"] < 19]
    # A part's model faces -z, so the turn must bring that direction to the outward normal.
    south = next(p for p in item["parts"] if p["z"] == 0)
    assert south["yaw"] == pytest.approx(0, abs=0.1)


def test_viewer_places_are_offered_with_their_files_named_alike():
    page = (ROOT / "viewer/street/street.mjs").read_text(encoding="utf8")
    assert "`${key}.kts.gz`" in page and "art/${name}.webp" in page
    for key in ("basantapur", "patan", "boudha", "tridevi"):
        assert f"  {key}: {{" in page
