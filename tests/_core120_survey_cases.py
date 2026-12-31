"""Run in the dedicated GDAL process started by test_core120_survey.py."""
import json
from pathlib import Path
import re
import sys

import numpy as np
import pytest
import shapely as shp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_survey as audit

SITE = dict(west=100, north=200, render_spacing_m=0.5)


def test_hole_and_duplicate_are_excluded_from_areas():
    mask = np.ones((8, 8), dtype=bool)
    mask[2:4, 2:4] = False
    whole = shp.box(99, 195, 105, 201)
    part = shp.box(100.5, 197, 102.5, 199.5)
    result = audit.survey(SITE, mask, [whole, whole], [part])
    assert result["stats"] == dict(valid_m2=15, osm_m2=15, microsoft_m2=4,
                                   intersection_m2=4, union_m2=15, iou=0.266667)
    assert result["osm_path"] == ""  # A fully enclosing footprint has no visible edges.
    assert "5.00,6.00" in result["microsoft_path"]


def test_paths_break_at_mask_gap_and_never_close_along_it():
    mask = np.ones((6, 6), dtype=bool)
    mask[:, 2:4] = False
    strip = shp.box(99, 198, 104, 199)
    result = audit.survey(SITE, mask, [strip], [])
    runs = result["osm_path"].split("M")[1:]
    assert len(runs) == 4
    for run in runs:
        (x, y), (u, v) = [tuple(map(float, p.split(","))) for p in run.split()]
        assert {x, u} in ({0, 2}, {4, 6})
        assert y == v and y in (2, 4)
    assert result["stats"]["osm_m2"] == 2
    assert result["stats"]["iou"] == 0


def test_shift_can_enter_from_outside_image_and_does_not_change_display():
    mask = np.ones((6, 6), dtype=bool)
    a, b = shp.box(100, 198, 101, 199), shp.box(99, 198, 100, 199)
    r = audit.survey(SITE, mask, [a], [b])
    assert r["stats"]["microsoft_m2"] == 0
    assert r["sensitivity"][0]["by_direction"]["east"] == 0.5
    assert r["sensitivity"][1]["by_direction"] == dict(north=0, east=1, south=0, west=0)
    assert "2.00,2.00" in r["osm_path"] and "2.00,2.00" not in r["microsoft_path"]
    south = shp.box(100, 197, 101, 198)
    r = audit.survey(SITE, mask, [a], [south])
    assert r["sensitivity"][1]["by_direction"]["north"] == 1


def test_empty_union_and_fractional_displacements():
    mask = np.ones((4, 4), dtype=bool)
    r = audit.survey(SITE, mask, [], [])
    assert r["stats"]["iou"] is None
    assert all(row["min_iou"] is None and row["max_iou"] is None for row in r["sensitivity"])
    with pytest.raises(ValueError, match="whole pixels"):
        audit.survey(dict(SITE, render_spacing_m=0.3), mask, [], [])


def test_published_stats_match_grid_and_sources():
    table = json.loads(audit.SUMMARY.read_text(encoding="utf8"))
    assert table["epsg"] == audit.CRS
    assert set(table["sites"]) == {"dallu", "chakupat"}
    for key, (_, digest) in audit.FILES.items():
        assert table["inputs"][f"ms-{key}.geojsonl.gz"] == digest
    for item in table["sites"].values():
        assert not any(k.endswith("_path") for k in item)
        a = item["stats"]
        assert 0 < a["intersection_m2"] <= a["union_m2"] <= a["valid_m2"]
        assert a["osm_m2"] + a["microsoft_m2"] == pytest.approx(a["union_m2"] + a["intersection_m2"])
        assert a["iou"] == round(a["intersection_m2"]/a["union_m2"], 6)
        assert [s["shift_m"] for s in item["sensitivity"]] == list(audit.SHIFTS)
        for s in item["sensitivity"]:
            directions = s["by_direction"]
            assert directions.keys() == audit.DIRECTIONS.keys()
            assert 0 <= s["min_iou"] == min(directions.values())
            assert max(directions.values()) == s["max_iou"] <= 1


@pytest.mark.skipif(not (audit.OUT/"survey.json").exists(), reason="Local aerial overlays absent")
def test_local_paths_match_summary_and_png_bounds():
    data = json.loads((audit.OUT/"survey.json").read_text(encoding="utf8"))
    for name, item in data["sites"].items():
        assert item["render_sha256"] == audit.sha(audit.OUT/f"{name}.png")
        for layer in ("osm_path", "microsoft_path"):
            d = item.pop(layer)
            assert re.fullmatch(r"(M-?\d+\.\d+,-?\d+\.\d+( -?\d+\.\d+,-?\d+\.\d+)+)+", d)
            for point in d.replace("M", " ").split():
                x, y = map(float, point.split(","))
                assert 0 <= x <= item["width"] and 0 <= y <= item["height"]
    assert data == json.loads(audit.SUMMARY.read_text(encoding="utf8"))
