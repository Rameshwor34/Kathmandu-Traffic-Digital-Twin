"""Tests for way-geometry assembly and boundary membership."""

from __future__ import annotations

import pytest
from shapely.geometry import LineString, Polygon

from traffic_twin.extraction.geometry import (
    MEMBERSHIP_CROSSING,
    MEMBERSHIP_INSIDE,
    MEMBERSHIP_OUTSIDE,
    SKIP_INCOMPLETE_LOCATIONS,
    SKIP_INVALID_GEOMETRY,
    GeometryDiagnostics,
    GeometryError,
    WayGeometry,
    assert_complete_geometry,
    coordinates_are_valid,
    finite_segment_count,
    inspect_way_geometry,
    way_membership,
)


class _Location:
    def __init__(self, lon: float, lat: float, *, valid: bool = True) -> None:
        self.lon = lon
        self.lat = lat
        self._valid = valid

    def valid(self) -> bool:
        return self._valid


class _Reference:
    def __init__(self, ref: int, location: _Location) -> None:
        self.ref = ref
        self.location = location


class _Way:
    def __init__(self, nodes) -> None:
        self.id = 1
        self.nodes = nodes


def _way(*locations) -> _Way:
    return _Way([_Reference(index + 1, loc) for index, loc in enumerate(locations)])


GOOD = (_Location(85.30, 27.70), _Location(85.31, 27.71), _Location(85.32, 27.72))
BOUNDARY = Polygon([(85.29, 27.69), (85.33, 27.69), (85.33, 27.73), (85.29, 27.73)])


# -- coordinate validation ---------------------------------------------------


@pytest.mark.parametrize(
    "lon,lat,expected",
    [
        (85.3, 27.7, True),
        (-180, -90, True),
        (180, 90, True),
        (181, 27.7, False),
        (85.3, 91, False),
        (float("nan"), 27.7, False),
        (85.3, float("inf"), False),
    ],
)
def test_coordinate_domain(lon, lat, expected) -> None:
    assert coordinates_are_valid(lon, lat) is expected


# -- geometry inspection -----------------------------------------------------


def test_complete_way_yields_a_line_and_refs() -> None:
    geometry = inspect_way_geometry(_way(*GOOD))
    assert geometry.is_complete is True
    assert geometry.skip_reason is None
    assert geometry.line is not None
    assert geometry.resolved_count == 3
    assert geometry.refs == (1, 2, 3)
    assert geometry.missing_location_count == 0


def test_missing_location_produces_no_partial_geometry() -> None:
    geometry = inspect_way_geometry(
        _way(GOOD[0], _Location(0, 0, valid=False), GOOD[2])
    )
    assert geometry.skip_reason == SKIP_INCOMPLETE_LOCATIONS
    assert geometry.line is None
    assert geometry.points == ()
    assert geometry.refs == ()
    assert geometry.missing_location_count == 1
    assert geometry.resolved_count == 2


def test_invalid_coordinate_is_counted_separately_from_missing() -> None:
    geometry = inspect_way_geometry(_way(GOOD[0], _Location(200, 27.7), GOOD[2]))
    assert geometry.skip_reason == SKIP_INCOMPLETE_LOCATIONS
    assert geometry.invalid_coordinate_count == 1
    assert geometry.missing_location_count == 0
    assert geometry.points == ()


def test_single_node_way_is_invalid_geometry() -> None:
    geometry = inspect_way_geometry(_way(GOOD[0]))
    assert geometry.skip_reason == SKIP_INVALID_GEOMETRY
    assert geometry.line is None
    assert geometry.reference_count == 1


def test_degenerate_repeated_point_is_invalid_geometry() -> None:
    geometry = inspect_way_geometry(_way(GOOD[0], GOOD[0]))
    assert geometry.skip_reason == SKIP_INVALID_GEOMETRY


def test_way_with_no_nodes_is_invalid_geometry() -> None:
    geometry = inspect_way_geometry(_way())
    assert geometry.skip_reason == SKIP_INVALID_GEOMETRY
    assert geometry.reference_count == 0


def test_as_tuple_matches_the_legacy_positional_contract() -> None:
    points, refs, count, missing, invalid, reason, line = inspect_way_geometry(
        _way(*GOOD)
    ).as_tuple()
    assert points == [(85.30, 27.70), (85.31, 27.71), (85.32, 27.72)]
    assert refs == [1, 2, 3]
    assert (count, missing, invalid, reason) == (3, 0, 0, None)
    assert isinstance(line, LineString)


def test_geometry_diagnostics_dict_is_report_ready() -> None:
    payload = inspect_way_geometry(
        _way(GOOD[0], _Location(0, 0, valid=False))
    ).as_dict()
    assert payload["resolved_reference_count"] == 1
    assert payload["missing_reference_count"] == 1
    assert payload["skip_reason"] == SKIP_INCOMPLETE_LOCATIONS


# -- value-object invariants -------------------------------------------------


def test_incomplete_geometry_may_not_carry_coordinates() -> None:
    with pytest.raises(GeometryError, match="must not emit a partial geometry"):
        WayGeometry(
            points=((85.3, 27.7),),
            refs=(1,),
            reference_count=2,
            missing_location_count=1,
            invalid_coordinate_count=0,
            skip_reason=SKIP_INCOMPLETE_LOCATIONS,
            line=None,
        )


def test_complete_geometry_must_emit_every_resolved_coordinate() -> None:
    with pytest.raises(GeometryError, match="must emit every resolved coordinate"):
        WayGeometry(
            points=((85.3, 27.7),),
            refs=(1,),
            reference_count=2,
            missing_location_count=0,
            invalid_coordinate_count=0,
            skip_reason=None,
            line=LineString([(85.3, 27.7), (85.31, 27.71)]),
        )


def test_impossible_counts_are_rejected() -> None:
    with pytest.raises(GeometryError, match="cannot exceed the total"):
        WayGeometry(
            points=(),
            refs=(),
            reference_count=1,
            missing_location_count=1,
            invalid_coordinate_count=1,
            skip_reason=SKIP_INCOMPLETE_LOCATIONS,
            line=None,
        )


# -- boundary membership -----------------------------------------------------


def test_endpoint_inside_the_boundary_is_inside() -> None:
    geometry = inspect_way_geometry(_way(*GOOD))
    assert way_membership(geometry, BOUNDARY) == MEMBERSHIP_INSIDE


def test_line_crossing_the_boundary_is_crossing() -> None:
    crossing = inspect_way_geometry(
        _way(_Location(85.20, 27.70), _Location(85.40, 27.70))
    )
    assert way_membership(crossing, BOUNDARY) == MEMBERSHIP_CROSSING


def test_distant_line_is_outside() -> None:
    far = inspect_way_geometry(
        _way(_Location(85.50, 27.90), _Location(85.51, 27.91))
    )
    assert way_membership(far, BOUNDARY) == MEMBERSHIP_OUTSIDE


def test_incomplete_geometry_has_no_membership_verdict() -> None:
    geometry = inspect_way_geometry(_way(GOOD[0], _Location(0, 0, valid=False)))
    with pytest.raises(GeometryError, match="requires a complete way geometry"):
        way_membership(geometry, BOUNDARY)


# -- blocking diagnostics ----------------------------------------------------


def test_zero_diagnostics_do_not_block() -> None:
    assert_complete_geometry({"missing_node_reference_count": 0})


def test_any_blocking_diagnostic_aborts() -> None:
    for key in (
        "missing_node_reference_count",
        "ways_affected_by_missing_locations",
        "ways_skipped_missing_locations",
        "invalid_node_coordinate_count",
        "ways_affected_by_invalid_coordinates",
        "invalid_geometry_count",
        "ways_skipped_invalid_geometry",
    ):
        with pytest.raises(GeometryError, match="incomplete"):
            assert_complete_geometry({key: 1})


def test_non_blocking_diagnostics_are_ignored() -> None:
    assert_complete_geometry({"incomplete_way_count": 3, "ways_without_indexed_locations": 2})


# -- aggregation -------------------------------------------------------------


def test_diagnostics_accumulate_distinct_causes() -> None:
    diagnostics = GeometryDiagnostics(detail_limit=2)
    diagnostics.record_incomplete(
        10, inspect_way_geometry(_way(GOOD[0], _Location(0, 0, valid=False)))
    )
    diagnostics.record_incomplete(
        11, inspect_way_geometry(_way(GOOD[0], _Location(200, 0)))
    )
    diagnostics.record_invalid(12)
    payload = diagnostics.as_dict()
    assert payload["incomplete_way_count"] == 2
    assert payload["missing_node_reference_count"] == 1
    assert payload["invalid_node_coordinate_count"] == 1
    assert payload["invalid_geometry_count"] == 1
    assert diagnostics.is_blocking is True


def test_detail_lists_are_bounded_and_report_truncation() -> None:
    diagnostics = GeometryDiagnostics(detail_limit=1)
    for way_id in (1, 2):
        diagnostics.record_invalid(way_id)
    payload = diagnostics.as_dict()
    assert payload["invalid_geometry_way_ids"] == [1]
    assert payload["invalid_geometry_way_ids_truncated"] is True


def test_finite_segment_count_ignores_nothing_for_a_valid_line() -> None:
    line = LineString([(0, 0), (1, 1)])
    assert finite_segment_count(line) == 2
    assert finite_segment_count(None) == 0
