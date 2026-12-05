"""Complete way-geometry assembly and boundary membership.

The governing rule is conservative: a way whose geometry could not be fully
resolved is **incomplete**, not *outside the study area*. Concluding "outside"
from a partial geometry would silently delete real roads, so incomplete
geometry is counted, diagnosed, and treated as a hard failure by the caller.

Membership itself is decided in two steps, in this order:

1. An endpoint inside the boundary → inside.
2. Otherwise, the geometry intersects the boundary → inside.

A geometry that is merely *near* the boundary is not inside it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from shapely.errors import GEOSException
from shapely.geometry import LineString, Point
from shapely.geometry.base import BaseGeometry

SKIP_INCOMPLETE_LOCATIONS = "incomplete_locations"
SKIP_INVALID_GEOMETRY = "invalid_geometry"

MEMBERSHIP_INSIDE = "inside"
MEMBERSHIP_CROSSING = "crossing"
MEMBERSHIP_OUTSIDE = "outside"

#: Diagnostics that make incomplete geometry a blocking failure rather than a
#: warning. A partial way must never be reclassified as out-of-boundary.
BLOCKING_DIAGNOSTIC_KEYS = (
    "missing_node_reference_count",
    "ways_affected_by_missing_locations",
    "ways_skipped_missing_locations",
    "invalid_node_coordinate_count",
    "ways_affected_by_invalid_coordinates",
    "invalid_geometry_count",
    "ways_skipped_invalid_geometry",
)


class GeometryError(ValueError):
    """Raised when way geometry is internally inconsistent."""


def coordinates_are_valid(lon: float, lat: float) -> bool:
    """True when a coordinate pair is finite and inside the WGS84 domain."""
    return (
        math.isfinite(lon)
        and math.isfinite(lat)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
    )


@dataclass(frozen=True)
class WayGeometry:
    """Result of resolving one OSM way's node references to coordinates."""

    points: tuple[tuple[float, float], ...]
    refs: tuple[int, ...]
    reference_count: int
    missing_location_count: int
    invalid_coordinate_count: int
    skip_reason: str | None
    line: LineString | None

    def __post_init__(self) -> None:
        if self.reference_count < 0:
            raise GeometryError("reference_count must not be negative")
        if self.missing_location_count < 0 or self.invalid_coordinate_count < 0:
            raise GeometryError("diagnostic counts must not be negative")
        if self.missing_location_count + self.invalid_coordinate_count > self.reference_count:
            raise GeometryError(
                "missing and invalid reference counts cannot exceed the total "
                "reference count"
            )
        if len(self.points) > self.resolved_count:
            raise GeometryError(
                "emitted coordinates cannot exceed the resolved reference count"
            )
        if self.skip_reason is None and len(self.points) != self.resolved_count:
            raise GeometryError(
                "a complete way geometry must emit every resolved coordinate"
            )
        if self.skip_reason == SKIP_INCOMPLETE_LOCATIONS and (self.points or self.refs):
            raise GeometryError(
                "an incomplete way must not emit a partial geometry; "
                "a shortened line could be judged outside the study area"
            )
        if self.skip_reason is None and self.line is None:
            raise GeometryError("a complete way geometry must carry a line")
        if self.skip_reason is not None and self.line is not None:
            raise GeometryError("a skipped way must not carry a line")
        if self.skip_reason not in (None, SKIP_INCOMPLETE_LOCATIONS, SKIP_INVALID_GEOMETRY):
            raise GeometryError(f"unexpected skip reason: {self.skip_reason!r}")

    @property
    def resolved_count(self) -> int:
        """References whose node location resolved to a valid coordinate.

        This is deliberately independent of ``len(points)``: once a way is
        known to be incomplete its coordinates are discarded, but the resolved
        count still describes how much of the way was resolvable.
        """
        return (
            self.reference_count
            - self.missing_location_count
            - self.invalid_coordinate_count
        )

    @property
    def is_complete(self) -> bool:
        return self.skip_reason is None

    @property
    def has_missing_locations(self) -> bool:
        return self.missing_location_count > 0

    @property
    def has_invalid_coordinates(self) -> bool:
        return self.invalid_coordinate_count > 0

    def as_tuple(self) -> tuple[Any, ...]:
        """Legacy positional form used by the extraction launcher."""
        return (
            list(self.points),
            list(self.refs),
            self.reference_count,
            self.missing_location_count,
            self.invalid_coordinate_count,
            self.skip_reason,
            self.line,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "reference_count": self.reference_count,
            "resolved_reference_count": self.resolved_count,
            "missing_reference_count": self.missing_location_count,
            "invalid_coordinate_reference_count": self.invalid_coordinate_count,
            "skip_reason": self.skip_reason,
        }


def inspect_way_geometry(way: Any) -> WayGeometry:
    """Resolve an OSM way's node locations into a validated line.

    ``way`` is a pyosmium way whose node references carry resolved locations
    (``way.nodes[i].location`` and ``.ref``).

    A way with any missing or invalid coordinate is reported as incomplete and
    never partially assembled: a shortened line could fall entirely outside the
    boundary and be wrongly discarded.
    """
    points: list[tuple[float, float]] = []
    refs: list[int] = []
    missing_count = 0
    invalid_count = 0
    reference_count = 0

    for ref in way.nodes:
        reference_count += 1
        location = ref.location
        if not location.valid():
            missing_count += 1
            continue
        lon, lat = location.lon, location.lat
        if not coordinates_are_valid(lon, lat):
            invalid_count += 1
            continue
        points.append((lon, lat))
        refs.append(ref.ref)

    if missing_count or invalid_count:
        return WayGeometry(
            points=(),
            refs=(),
            reference_count=reference_count,
            missing_location_count=missing_count,
            invalid_coordinate_count=invalid_count,
            skip_reason=SKIP_INCOMPLETE_LOCATIONS,
            line=None,
        )

    if len(points) < 2:
        return WayGeometry(
            points=tuple(points),
            refs=tuple(refs),
            reference_count=reference_count,
            missing_location_count=0,
            invalid_coordinate_count=0,
            skip_reason=SKIP_INVALID_GEOMETRY,
            line=None,
        )

    try:
        line = LineString(points)
    except (TypeError, ValueError, GEOSException):
        return WayGeometry(
            points=tuple(points),
            refs=tuple(refs),
            reference_count=reference_count,
            missing_location_count=0,
            invalid_coordinate_count=0,
            skip_reason=SKIP_INVALID_GEOMETRY,
            line=None,
        )

    if line.is_empty or not line.is_valid or line.length == 0:
        return WayGeometry(
            points=tuple(points),
            refs=tuple(refs),
            reference_count=reference_count,
            missing_location_count=0,
            invalid_coordinate_count=0,
            skip_reason=SKIP_INVALID_GEOMETRY,
            line=None,
        )

    return WayGeometry(
        points=tuple(points),
        refs=tuple(refs),
        reference_count=reference_count,
        missing_location_count=0,
        invalid_coordinate_count=0,
        skip_reason=None,
        line=line,
    )


def way_membership(geometry: WayGeometry, boundary: BaseGeometry) -> str:
    """Classify a *complete* way as inside, crossing, or outside the boundary."""
    if not geometry.is_complete or geometry.line is None:
        raise GeometryError(
            "boundary membership requires a complete way geometry; "
            "an incomplete way is unknown, not outside"
        )
    if geometry.line.is_empty:
        raise GeometryError("boundary membership requires a non-empty geometry")

    if boundary.covers(Point(geometry.points[0])) or boundary.covers(
        Point(geometry.points[-1])
    ):
        return MEMBERSHIP_INSIDE
    if boundary.intersects(geometry.line):
        return MEMBERSHIP_CROSSING
    return MEMBERSHIP_OUTSIDE


def assert_complete_geometry(diagnostics: dict[str, Any]) -> None:
    """Raise when any blocking geometry diagnostic is non-zero."""
    offending = {
        key: diagnostics.get(key, 0)
        for key in BLOCKING_DIAGNOSTIC_KEYS
        if diagnostics.get(key, 0)
    }
    if offending:
        raise GeometryError(
            "OSM way geometry is incomplete; authoritative extraction "
            f"aborted: {offending}"
        )


@dataclass
class GeometryDiagnostics:
    """Accumulates per-way findings without collapsing distinct causes."""

    missing_reference_count: int = 0
    ways_affected_by_missing_locations: int = 0
    ways_skipped_missing_locations: int = 0
    invalid_coordinate_count: int = 0
    ways_affected_by_invalid_coordinates: int = 0
    invalid_geometry_count: int = 0
    ways_skipped_invalid_geometry: int = 0
    ways_without_indexed_locations: int = 0
    incomplete_way_count: int = 0
    detail_limit: int = 20
    incomplete_way_details: list[dict[str, int]] = None  # type: ignore[assignment]
    invalid_geometry_way_ids: list[int] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.incomplete_way_details is None:
            self.incomplete_way_details = []
        if self.invalid_geometry_way_ids is None:
            self.invalid_geometry_way_ids = []

    def record_incomplete(self, way_id: int, geometry: WayGeometry) -> None:
        self.incomplete_way_count += 1
        if geometry.resolved_count == 0:
            self.ways_without_indexed_locations += 1
        if geometry.missing_location_count:
            self.missing_reference_count += geometry.missing_location_count
            self.ways_affected_by_missing_locations += 1
            self.ways_skipped_missing_locations += 1
        if geometry.invalid_coordinate_count:
            self.invalid_coordinate_count += geometry.invalid_coordinate_count
            self.ways_affected_by_invalid_coordinates += 1
        if len(self.incomplete_way_details) < self.detail_limit:
            self.incomplete_way_details.append({"way_id": way_id, **geometry.as_dict()})

    def record_invalid(self, way_id: int) -> None:
        self.invalid_geometry_count += 1
        self.ways_skipped_invalid_geometry += 1
        if len(self.invalid_geometry_way_ids) < self.detail_limit:
            self.invalid_geometry_way_ids.append(way_id)

    @property
    def is_blocking(self) -> bool:
        """True when the accumulated findings must abort publication.

        The blocking keys are *report* names (they carry the ``node_`` prefix),
        so the check is made against the serialized diagnostics rather than the
        internal attribute names.
        """
        payload = self.as_dict()
        return any(payload.get(key, 0) for key in BLOCKING_DIAGNOSTIC_KEYS)

    def as_dict(self) -> dict[str, Any]:
        return {
            "missing_node_reference_count": self.missing_reference_count,
            "ways_affected_by_missing_locations": self.ways_affected_by_missing_locations,
            "ways_skipped_missing_locations": self.ways_skipped_missing_locations,
            "invalid_node_coordinate_count": self.invalid_coordinate_count,
            "ways_affected_by_invalid_coordinates": self.ways_affected_by_invalid_coordinates,
            "invalid_geometry_count": self.invalid_geometry_count,
            "ways_skipped_invalid_geometry": self.ways_skipped_invalid_geometry,
            "ways_without_indexed_locations": self.ways_without_indexed_locations,
            "incomplete_way_count": self.incomplete_way_count,
            "incomplete_way_details": list(self.incomplete_way_details),
            "incomplete_way_details_truncated": (
                self.incomplete_way_count > len(self.incomplete_way_details)
            ),
            "invalid_geometry_way_ids": list(self.invalid_geometry_way_ids),
            "invalid_geometry_way_ids_truncated": (
                self.invalid_geometry_count > len(self.invalid_geometry_way_ids)
            ),
        }


def finite_segment_count(line: LineString | None) -> int:
    """Count finite coordinate pairs, used to reject degenerate geometry."""
    if line is None:
        return 0
    return sum(
        1
        for x, y in line.coords
        if math.isfinite(x) and math.isfinite(y)
    )


__all__ = [
    "BLOCKING_DIAGNOSTIC_KEYS",
    "GeometryDiagnostics",
    "GeometryError",
    "MEMBERSHIP_CROSSING",
    "MEMBERSHIP_INSIDE",
    "MEMBERSHIP_OUTSIDE",
    "SKIP_INCOMPLETE_LOCATIONS",
    "SKIP_INVALID_GEOMETRY",
    "WayGeometry",
    "assert_complete_geometry",
    "coordinates_are_valid",
    "finite_segment_count",
    "inspect_way_geometry",
    "way_membership",
]
