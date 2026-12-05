"""Tests for municipal boundary validation and metric preparation."""

from __future__ import annotations

import copy
import json

import pytest
from shapely.geometry import Polygon, mapping

from traffic_twin.extraction.boundary import (
    BoundaryError,
    BoundaryValidation,
    load_boundary_geojson,
    parse_geometry,
    prepare_boundary,
    select_feature,
    validate_boundary,
)

FEATURE_FILTER = {"DISTRICT": "KATHMANDU", "GaPa_NaPa": "Kathmandu"}
KATHMANDU_ORIGIN = (85.324, 27.717)


def _square(origin=KATHMANDU_ORIGIN, size=0.01) -> Polygon:
    x, y = origin
    return Polygon([(x, y), (x + size, y), (x + size, y + size), (x, y + size)])


def _feature(geometry, name="Kathmandu", district="KATHMANDU") -> dict:
    return {
        "type": "Feature",
        "properties": {"DISTRICT": district, "GaPa_NaPa": name},
        "geometry": mapping(geometry),
    }


def _document(*features) -> dict:
    return {"type": "FeatureCollection", "features": list(features)}


@pytest.fixture()
def boundary_file(tmp_path):
    path = tmp_path / "bagmati.geojson"
    path.write_text(json.dumps(_document(_feature(_square()))), encoding="utf-8")
    return path


# -- document loading and selection -----------------------------------------


def test_load_reads_a_feature_collection(boundary_file) -> None:
    document = load_boundary_geojson(boundary_file)
    assert len(document["features"]) == 1


def test_missing_boundary_file_is_reported(tmp_path) -> None:
    with pytest.raises(BoundaryError, match="not found"):
        load_boundary_geojson(tmp_path / "absent.geojson")


def test_empty_boundary_file_is_rejected(tmp_path) -> None:
    empty = tmp_path / "empty.geojson"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(BoundaryError, match="is empty"):
        load_boundary_geojson(empty)


def test_malformed_json_is_rejected(tmp_path) -> None:
    broken = tmp_path / "broken.geojson"
    broken.write_text("{nope", encoding="utf-8")
    with pytest.raises(BoundaryError, match="invalid boundary GeoJSON"):
        load_boundary_geojson(broken)


def test_document_without_features_is_rejected(tmp_path) -> None:
    empty = tmp_path / "none.geojson"
    empty.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")
    with pytest.raises(BoundaryError, match="contains no features"):
        load_boundary_geojson(empty)


def test_selection_requires_exactly_one_match() -> None:
    document = _document(_feature(_square()))
    assert select_feature(document, FEATURE_FILTER)["properties"]["GaPa_NaPa"] == "Kathmandu"

    duplicate = _document(_feature(_square()), _feature(_square()))
    with pytest.raises(BoundaryError, match="found 2"):
        select_feature(duplicate, FEATURE_FILTER)

    with pytest.raises(BoundaryError, match="found 0"):
        select_feature(document, {"DISTRICT": "LALITPUR"})


def test_empty_filter_is_rejected() -> None:
    with pytest.raises(BoundaryError, match="non-empty feature filter"):
        select_feature(_document(_feature(_square())), {})


def test_geometry_must_be_present_and_areal() -> None:
    with pytest.raises(BoundaryError, match="no geometry object"):
        parse_geometry({"properties": {}})

    from shapely.geometry import LineString

    with pytest.raises(BoundaryError, match="must be polygonal"):
        parse_geometry({"geometry": mapping(LineString([(85.3, 27.7), (85.4, 27.8)]))})

    with pytest.raises(BoundaryError, match="is empty"):
        from shapely.geometry import GeometryCollection

        parse_geometry({"geometry": mapping(GeometryCollection())})


# -- CRS handling ------------------------------------------------------------


def test_missing_source_crs_is_an_error_not_an_assumption() -> None:
    with pytest.raises(BoundaryError, match="source CRS must be a non-empty string"):
        validate_boundary(_square(), source_crs="", metric_crs="EPSG:32645")


def test_invalid_crs_is_reported() -> None:
    with pytest.raises(BoundaryError, match="is not a valid CRS"):
        validate_boundary(_square(), source_crs="EPSG:9999999", metric_crs="EPSG:32645")


def test_metric_crs_must_be_projected() -> None:
    with pytest.raises(BoundaryError, match="must be projected"):
        validate_boundary(_square(), source_crs="EPSG:4326", metric_crs="EPSG:4326")


# -- geometry validity -------------------------------------------------------


def test_valid_boundary_is_measured_in_metric_units() -> None:
    validation = validate_boundary(
        _square(), source_crs="EPSG:4326", metric_crs="EPSG:32645"
    )
    # 0.01° x 0.01° near Kathmandu is approximately 1.1 km².
    assert 1.0 < validation.area_km2 < 1.25
    assert validation.source_crs == "EPSG:4326"
    assert validation.metric_crs.startswith("EPSG:32645")
    assert validation.repairs == ()
    assert validation.was_repaired is False


def test_invalid_geometry_is_rejected_by_default() -> None:
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1)])
    assert bowtie.is_valid is False
    with pytest.raises(BoundaryError, match="boundary geometry is invalid"):
        validate_boundary(
            bowtie, source_crs="EPSG:4326", metric_crs="EPSG:32645"
        )


def test_permitted_repair_is_recorded_not_silent() -> None:
    bowtie = Polygon([(85.32, 27.71), (85.33, 27.72), (85.33, 27.71), (85.32, 27.72)])
    validation = validate_boundary(
        bowtie,
        source_crs="EPSG:4326",
        metric_crs="EPSG:32645",
        repair_policy="make_valid",
    )
    assert validation.was_repaired is True
    assert len(validation.repairs) == 1
    assert "make_valid" in validation.repairs[0]
    assert validation.area_km2 > 0
    assert validation.area_km2_before_repair is not None


def test_unknown_repair_policy_is_rejected() -> None:
    with pytest.raises(BoundaryError, match="repair_policy must be one of"):
        validate_boundary(
            _square(), source_crs="EPSG:4326", metric_crs="EPSG:32645", repair_policy="auto"
        )


def test_non_geometry_input_is_rejected() -> None:
    with pytest.raises(BoundaryError, match="must be a shapely geometry"):
        validate_boundary("polygon", source_crs="EPSG:4326", metric_crs="EPSG:32645")


def test_geographic_bounds_must_be_plausible() -> None:
    far_away = Polygon([(200, 27), (201, 27), (201, 28), (200, 28)])
    with pytest.raises(BoundaryError, match="longitude out of range"):
        validate_boundary(
            far_away, source_crs="EPSG:4326", metric_crs="EPSG:32645"
        )


# -- declared area cross-check ----------------------------------------------


def test_declared_area_cross_check_passes_within_tolerance() -> None:
    validation = validate_boundary(
        _square(),
        source_crs="EPSG:4326",
        metric_crs="EPSG:32645",
        expected_area_km2=1.1,
        area_tolerance_km2=0.2,
    )
    assert 1.0 < validation.area_km2 < 1.25


def test_declared_area_mismatch_is_reported() -> None:
    with pytest.raises(BoundaryError, match="differs from the declared"):
        validate_boundary(
            _square(),
            source_crs="EPSG:4326",
            metric_crs="EPSG:32645",
            expected_area_km2=49.475,
        )


def test_negative_tolerance_is_rejected() -> None:
    with pytest.raises(BoundaryError, match="non-negative number"):
        validate_boundary(
            _square(),
            source_crs="EPSG:4326",
            metric_crs="EPSG:32645",
            expected_area_km2=1.1,
            area_tolerance_km2=-1,
        )


# -- preparation end to end -------------------------------------------------


def test_prepare_returns_geometry_and_validation(boundary_file) -> None:
    geometry, validation = prepare_boundary(
        boundary_file,
        feature_filter=FEATURE_FILTER,
        expected_area_km2=1.1,
        area_tolerance_km2=0.2,
    )
    assert isinstance(geometry, Polygon)
    assert isinstance(validation, BoundaryValidation)
    assert validation.feature_properties["GaPa_NaPa"] == "Kathmandu"


def test_prepare_requires_a_filter_for_multi_feature_files(tmp_path) -> None:
    path = tmp_path / "multi.geojson"
    path.write_text(
        json.dumps(_document(_feature(_square()), _feature(_square(), name="Other"))),
        encoding="utf-8",
    )
    with pytest.raises(BoundaryError, match="feature filter is required"):
        prepare_boundary(path)


def test_source_file_is_never_modified(boundary_file) -> None:
    before = boundary_file.read_bytes()
    prepare_boundary(boundary_file, feature_filter=FEATURE_FILTER)
    assert boundary_file.read_bytes() == before


def test_validation_dict_is_json_serializable(boundary_file) -> None:
    _, validation = prepare_boundary(boundary_file, feature_filter=FEATURE_FILTER)
    payload = json.loads(json.dumps(validation.as_dict()))
    assert payload["geometry_type"] == "Polygon"
    assert payload["repairs"] == []
    assert len(payload["bounds"]) == 4


def test_validation_rejects_impossible_state() -> None:
    with pytest.raises(BoundaryError, match="finite and positive"):
        BoundaryValidation(
            geometry_type="Polygon",
            source_crs="EPSG:4326",
            metric_crs="EPSG:32645",
            area_km2=0.0,
            bounds=(0, 0, 1, 1),
        )
    with pytest.raises(BoundaryError, match="inverted"):
        BoundaryValidation(
            geometry_type="Polygon",
            source_crs="EPSG:4326",
            metric_crs="EPSG:32645",
            area_km2=1.0,
            bounds=(2, 0, 1, 1),
        )
