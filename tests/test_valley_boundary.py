"""S3: the pinned Kathmandu Valley study boundary.

Checks that the tracked GeoJSON, network.yaml, assets/MANIFEST.csv and the
extraction script all describe the same 117.948 km2 five-municipality AOI, and
that areas are measured in EPSG:32645 (the old deg**2 * 111.32**2 estimate gave
~133.7 km2). Tests that need the external bagmati.geojson are marked
``requires_external_data`` and skip when it is absent.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import pytest

pytest.importorskip("shapely")
pytest.importorskip("pyproj")

from shapely.geometry import Polygon, box  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from traffic_twin.config import load_config  # noqa: E402
from traffic_twin.extraction.dryrun import manifest_row_for_path  # noqa: E402
from traffic_twin.valley_boundary import (  # noqa: E402
    AOI_ID,
    AREA_TOLERANCE_KM2,
    EXPECTED_AREA_KM2,
    PINNED_RELATIVE_PATH,
    SOURCE_RELATIVE_PATH,
    SOURCE_SHA256,
    VALLEY_FEATURES,
    ValleyBoundaryError,
    area_km2_epsg32645,
    build_feature_collection,
    dumps_geojson,
    load_pinned,
    select_valley_union,
    sha256_file,
)

PINNED = ROOT / PINNED_RELATIVE_PATH
SOURCE = ROOT / SOURCE_RELATIVE_PATH
SOURCE_AVAILABLE = SOURCE.is_file() and sha256_file(SOURCE) == SOURCE_SHA256
needs_source = pytest.mark.requires_external_data
skip_without_source = pytest.mark.skipif(
    not SOURCE_AVAILABLE, reason=f"{SOURCE_RELATIVE_PATH} absent or not the pinned version"
)


def _config_boundary() -> dict:
    return load_config(ROOT / "configs" / "network" / "network.yaml")["study_area"]["boundary"]


# --- the tracked file and the places that pin it ----------------------------

def test_pinned_file_matches_config_pin():
    boundary = _config_boundary()
    assert boundary["path"] == PINNED_RELATIVE_PATH
    assert sha256_file(PINNED) == boundary["sha256"]
    assert boundary["area_km2_epsg32645"] == EXPECTED_AREA_KM2
    assert boundary["feature_filter"] == {"aoi_id": AOI_ID}
    assert boundary["source_sha256"] == SOURCE_SHA256


def test_config_study_area_is_the_valley():
    study_area = load_config(ROOT / "configs" / "network" / "network.yaml")["study_area"]
    assert study_area["aoi_id"] == AOI_ID
    assert study_area["boundary_status"] == "valley_pinned_s3"


def test_pinned_file_is_registered_in_asset_manifest():
    with (ROOT / "assets" / "MANIFEST.csv").open(encoding="utf-8", newline="") as handle:
        rows = {row["asset_id"]: row for row in csv.DictReader(handle)}
    asset_id, row = manifest_row_for_path(rows, PINNED_RELATIVE_PATH)
    assert asset_id == "valley_boundary_geojson"
    assert None not in row, "row has unquoted extra columns"
    assert row["sha256"] == sha256_file(PINNED)
    assert int(row["size_bytes"]) == PINNED.stat().st_size


def test_pinned_geometry_and_properties():
    geometry, properties = load_pinned(PINNED)
    area = area_km2_epsg32645(geometry)
    assert abs(area - EXPECTED_AREA_KM2) <= AREA_TOLERANCE_KM2
    assert properties["area_km2_epsg32645"] == round(area, 3)
    assert properties["source_sha256"] == SOURCE_SHA256
    assert properties["license"] == "CC BY 4.0"
    assert properties["municipalities"] == [f"{d}/{u}" for d, u in VALLEY_FEATURES]
    minx, miny, maxx, maxy = geometry.bounds
    assert 85.1 < minx < maxx < 85.6 and 27.5 < miny < maxy < 27.9


def test_pinned_file_is_canonical_serialisation():
    geometry, _ = load_pinned(PINNED)
    text = PINNED.read_text(encoding="utf-8")
    assert text == dumps_geojson(build_feature_collection(geometry, source_sha256=SOURCE_SHA256))


def test_degree_area_formula_would_overstate_by_about_one_over_cos_latitude():
    geometry, _ = load_pinned(PINNED)
    degree_estimate = geometry.area * 111.32 * 111.32
    ratio = degree_estimate / area_km2_epsg32645(geometry)
    expected = 1.0 / math.cos(math.radians(geometry.centroid.y))
    assert degree_estimate == pytest.approx(133.72, abs=0.05)
    assert ratio == pytest.approx(expected, rel=0.01)


# --- against the external source ---------------------------------------------

@needs_source
@skip_without_source
def test_pinned_file_equals_fresh_union_of_source():
    document = json.loads(SOURCE.read_text(encoding="utf-8"))
    union = select_valley_union(document)
    pinned, _ = load_pinned(PINNED)
    assert area_km2_epsg32645(pinned.symmetric_difference(union)) * 1e6 < 1.0


@needs_source
@skip_without_source
def test_extraction_script_selects_the_same_polygon():
    pytest.importorskip("osmnx")
    import scripts.extract_osm_pilot as pilot

    document = json.loads(SOURCE.read_text(encoding="utf-8"))
    selected = pilot._select_valley_polygon(document)
    pinned, _ = load_pinned(PINNED)
    assert area_km2_epsg32645(pinned.symmetric_difference(selected)) * 1e6 < 1.0
    assert tuple(pilot.VALLEY_FEATURES) == VALLEY_FEATURES


# --- unit behaviour on synthetic fixtures ------------------------------------

def _feature(district: str, unit: str, geometry: Polygon) -> dict:
    return {
        "type": "Feature",
        "properties": {"DISTRICT": district, "GaPa_NaPa": unit},
        "geometry": json.loads(json.dumps(geometry.__geo_interface__)),
    }


def _five_squares(offset: float = 0.0) -> list[dict]:
    return [
        # 0.125-degree steps are exact in binary, so neighbours share edges exactly.
        _feature(district, unit, box(85.0 + i * 0.125 + offset, 27.5, 85.125 + i * 0.125 + offset, 27.625))
        for i, (district, unit) in enumerate(VALLEY_FEATURES)
    ]


def test_union_of_adjacent_units_is_one_polygon():
    union = select_valley_union({"features": _five_squares()})
    assert union.geom_type == "Polygon"
    assert union.bounds == pytest.approx((85.0, 27.5, 85.625, 27.625))


def test_same_name_in_other_district_is_ignored():
    features = _five_squares()
    features.append(_feature("NUWAKOT", "Kathmandu", box(84.0, 28.0, 84.1, 28.1)))
    union = select_valley_union({"features": features})
    assert union.bounds[0] >= 85.0


def test_missing_unit_is_rejected():
    with pytest.raises(ValleyBoundaryError, match="missing"):
        select_valley_union({"features": _five_squares()[:4]})


def test_duplicate_unit_is_rejected():
    features = _five_squares()
    features.append(features[0])
    with pytest.raises(ValleyBoundaryError, match="duplicate"):
        select_valley_union({"features": features})


def test_area_of_one_square_kilometre_in_utm():
    from pyproj import Transformer

    to_lonlat = Transformer.from_crs("EPSG:32645", "EPSG:4326", always_xy=True)
    x0, y0 = 330_000.0, 3_062_000.0
    ring = [to_lonlat.transform(x, y) for x, y in
            [(x0, y0), (x0 + 1000, y0), (x0 + 1000, y0 + 1000), (x0, y0 + 1000), (x0, y0)]]
    assert area_km2_epsg32645(Polygon(ring)) == pytest.approx(1.0, rel=1e-6)


def test_manifest_lookup_prefers_matching_path_and_normalises_separators():
    manifest = {
        "bagmati_boundary_geojson": {"relative_path": "datasets/external/boundaries/bagmati.geojson"},
        "valley_boundary_geojson": {"relative_path": "configs\\boundaries\\kathmandu_valley_5mun.geojson"},
    }
    assert manifest_row_for_path(manifest, "./configs/boundaries/kathmandu_valley_5mun.geojson")[0] == (
        "valley_boundary_geojson"
    )
    assert manifest_row_for_path(manifest, "unregistered.geojson")[0] == "bagmati_boundary_geojson"
    assert manifest_row_for_path({}, "x.geojson") == (None, None)


# --- preflight dataset metadata ------------------------------------------------

def test_preflight_reads_the_valley_dataset_metadata():
    yaml = pytest.importorskip("yaml")
    from traffic_twin.osm.preflight import DEFAULT_DATASET_METADATA, _dataset_metadata_path

    config = load_config(ROOT / "configs" / "network" / "network.yaml")
    path = _dataset_metadata_path(config, ROOT)
    assert path == ROOT / "datasets" / "metadata" / "kathmandu-valley-5mun.yaml"
    assert _dataset_metadata_path({"study_area": {}}, ROOT) == ROOT / DEFAULT_DATASET_METADATA

    metadata = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert metadata["source"]["sha256"] == sha256_file(PINNED)
    assert metadata["source"]["bytes"] == PINNED.stat().st_size
    assert metadata["source"]["upstream_sha256"] == SOURCE_SHA256
    assert metadata["geometry"]["area_km2"] == EXPECTED_AREA_KM2
    assert metadata["dataset"]["represents_full_kathmandu_valley"] is False
    assert metadata["cross_check"]["openstreetmap_relation_id"] is None
    assert sum(metadata["geometry"]["components_km2"].values()) == pytest.approx(EXPECTED_AREA_KM2, abs=0.01)


def test_preflight_metadata_path_cannot_escape_project():
    from traffic_twin.config import ConfigError
    from traffic_twin.osm.preflight import _dataset_metadata_path

    with pytest.raises(ConfigError):
        _dataset_metadata_path({"study_area": {"metadata_path": "../outside.yaml"}}, ROOT)
