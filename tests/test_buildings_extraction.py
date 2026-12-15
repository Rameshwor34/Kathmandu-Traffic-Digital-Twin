"""S4: OSM building extraction with full accounting (traffic_twin.buildings).

Uses a hand-written OSM XML fixture (tests/fixtures/osm/buildings_s4.osm,
synthetic geometry, not real OSM data). libosmium reads .osm XML the same way
as .osm.pbf, so the same code path is exercised as in the real bake.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

osmium = pytest.importorskip("osmium")
gpd = pytest.importorskip("geopandas")
from shapely.geometry import box  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from traffic_twin.buildings import extract_buildings  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "osm" / "buildings_s4.osm"
# L-shaped boundary: a 0.02-degree square minus its north-east quarter.
BOUNDARY = box(85.30, 27.70, 85.32, 27.72).difference(box(85.31, 27.71, 85.32, 27.72))
UNIT_SQUARE_M2 = 10928.6  # 0.001 x 0.001 degree at ~27.70 N in EPSG:32645


@pytest.fixture(scope="module")
def extracted():
    return extract_buildings(FIXTURE, BOUNDARY)


def test_kept_buildings_and_their_types(extracted):
    records, _ = extracted
    kept = {(r["osm_type"], r["osm_id"]) for r in records}
    assert kept == {("way", 101), ("way", 102), ("relation", 201)}


def test_every_object_is_accounted_for(extracted):
    _, stats = extracted
    data = stats.as_dict()
    assert data["building_ways_seen"] == 7          # 101-106 and 110; 109 is building:part only
    assert data["building_ways_closed"] == 6        # 106 is not closed
    assert data["building_relations_seen"] == 1
    assert data["areas_assembled"] == 7             # 6 closed ways + 1 relation
    assert data["excluded_building_no"] == 1        # 105
    assert data["dropped_outside_bbox"] == 1        # 104
    assert data["dropped_outside_boundary"] == 1    # 103, inside the bbox but in the cut-out quarter
    assert data["dropped_geometry_error"] == 1      # 110, self-intersecting ring
    assert data["kept"] == 3
    assert data["closed_ways_not_assembled"] == 0
    assert data["areas_assembled"] - data["excluded_building_no"] == data["kept"] + data["dropped_total"]


def test_crossing_building_is_clipped_not_dropped(extracted):
    records, stats = extracted
    crossing = next(r for r in records if r["osm_id"] == 102)
    assert crossing["clipped"] is True
    assert stats.clipped_at_boundary == 1
    assert crossing["area_m2"] == pytest.approx(UNIT_SQUARE_M2, rel=1e-3)  # half of a 2x1 footprint
    assert crossing["geometry"].bounds[2] == pytest.approx(85.32)


def test_multipolygon_relation_keeps_its_hole(extracted):
    records, _ = extracted
    school = next(r for r in records if r["osm_type"] == "relation")
    assert school["building"] == "school"
    assert school["name"] == "Fixture School"
    assert len(school["geometry"].interiors) == 1
    assert school["area_m2"] == pytest.approx(8 * UNIT_SQUARE_M2, rel=1e-3)  # 3x3 outer minus 1x1 hole


def test_tags_are_kept_with_safe_column_names(extracted):
    records, _ = extracted
    inside = next(r for r in records if r["osm_id"] == 101)
    assert inside["building_levels"] == "3"
    assert next(r for r in records if r["osm_id"] == 102)["height"] == "7 m"


def test_invalid_boundary_is_rejected():
    with pytest.raises(ValueError):
        extract_buildings(FIXTURE, box(0, 0, 0, 0))


# --- the bake script end to end -------------------------------------------------

@pytest.fixture()
def boundary_file(tmp_path):
    path = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame({"aoi_id": ["valley"]}, geometry=[BOUNDARY], crs="EPSG:4326").to_file(path, driver="GeoJSON")
    return path


def test_bake_writes_parquet_and_traceable_manifest(boundary_file, tmp_path):
    from scripts.bake_buildings_real import EXTRACTOR_ID, _sha256_file, main

    out = tmp_path / "out"
    assert main(["--boundary", str(boundary_file), "--pbf", str(FIXTURE), "--output-dir", str(out)]) == 0

    manifest = json.loads((out / "buildings_manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"] == "osm"
    assert manifest["extractor"] == EXTRACTOR_ID
    assert manifest["pbf_sha256"] == _sha256_file(FIXTURE)
    assert manifest["boundary_sha256"] == _sha256_file(boundary_file)
    assert "pbf_date" not in manifest                       # no hard-coded dates
    assert manifest["pbf_header"]["generator"] == "ktdt-s4-fixture"
    assert manifest["extraction"]["kept"] == manifest["stats"]["count"] == 3
    assert manifest["stats"]["from_relations"] == 1

    frame = gpd.read_parquet(out / "buildings.parquet")
    assert frame.crs.to_epsg() == 32645
    assert len(frame) == 3
    assert {"render_height_m", "height_source", "area_m2", "osm_type", "osm_id"} <= set(frame.columns)
    assert frame.loc[frame["osm_id"] == 102, "height_source"].item() == "osm_height"
    assert frame.loc[frame["osm_id"] == 101, "height_source"].item() == "levels_x3"


def test_bake_skips_only_when_inputs_match(boundary_file, tmp_path, capsys):
    from scripts.bake_buildings_real import main

    out = tmp_path / "out"
    args = ["--boundary", str(boundary_file), "--pbf", str(FIXTURE), "--output-dir", str(out)]
    assert main(args) == 0
    first = (out / "buildings_manifest.json").read_text(encoding="utf-8")

    capsys.readouterr()
    assert main(args) == 0
    assert "Up to date" in capsys.readouterr().out
    assert (out / "buildings_manifest.json").read_text(encoding="utf-8") == first

    other = tmp_path / "other.geojson"
    gpd.GeoDataFrame(geometry=[box(85.30, 27.70, 85.305, 27.705)], crs="EPSG:4326").to_file(other, driver="GeoJSON")
    assert main(["--boundary", str(other), "--pbf", str(FIXTURE), "--output-dir", str(out)]) == 0
    assert "Up to date" not in capsys.readouterr().out
    assert json.loads((out / "buildings_manifest.json").read_text(encoding="utf-8"))["stats"]["count"] == 1


def test_bake_refuses_missing_pbf_without_synthetic_flag(boundary_file, tmp_path):
    from scripts.bake_buildings_real import main

    with pytest.raises(RuntimeError, match="allow-synthetic"):
        main(["--boundary", str(boundary_file), "--pbf", str(tmp_path / "absent.pbf"),
              "--output-dir", str(tmp_path / "out")])
