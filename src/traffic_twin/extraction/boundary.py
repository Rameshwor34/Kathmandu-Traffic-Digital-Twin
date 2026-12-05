"""Municipal boundary selection, CRS handling and metric validation.

The boundary is the study area's *definition*: every later spatial decision is
judged against it, so it is validated before any OSM data is touched.

Design rules:

* The source boundary file is never modified. Geometry repair, when permitted,
  produces a new in-memory geometry and records exactly what was applied.
* A missing CRS is an error, not an invitation to assume EPSG:4326. Assuming a
  CRS silently relocates the study area.
* Area is always computed in a projected metric CRS. Degrees are not metres.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from shapely import transform as shapely_transform
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry

REPAIR_FORBID = "forbid"
REPAIR_MAKE_VALID = "make_valid"
REPAIR_POLICIES = (REPAIR_FORBID, REPAIR_MAKE_VALID)

METRE_UNITS = frozenset({"metre", "meter", "metres", "meters", "m"})


class BoundaryError(ValueError):
    """Raised when a municipal boundary cannot be validated."""


@dataclass(frozen=True)
class BoundaryValidation:
    """Validated boundary facts. All geometry-derived values are measured."""

    geometry_type: str
    source_crs: str
    metric_crs: str
    area_km2: float
    bounds: tuple[float, float, float, float]
    repairs: tuple[str, ...] = ()
    area_km2_before_repair: float | None = None
    feature_properties: Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.area_km2) or self.area_km2 <= 0:
            raise BoundaryError("validated boundary area must be finite and positive")
        if len(self.bounds) != 4 or not all(math.isfinite(v) for v in self.bounds):
            raise BoundaryError("boundary bounds must be four finite numbers")
        if self.bounds[0] > self.bounds[2] or self.bounds[1] > self.bounds[3]:
            raise BoundaryError("boundary bounds are inverted")
        if self.area_km2_before_repair is not None and self.repairs and (
            self.area_km2_before_repair == self.area_km2
        ):
            raise BoundaryError(
                "a recorded repair must be reflected in the measured area change"
            )

    @property
    def was_repaired(self) -> bool:
        return bool(self.repairs)

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "geometry_type": self.geometry_type,
            "source_crs": self.source_crs,
            "metric_crs": self.metric_crs,
            "area_km2": self.area_km2,
            "bounds": list(self.bounds),
            "repairs": list(self.repairs),
        }
        if self.area_km2_before_repair is not None:
            payload["area_km2_before_repair"] = self.area_km2_before_repair
        if self.feature_properties is not None:
            payload["feature_properties"] = dict(self.feature_properties)
        return payload


def load_boundary_geojson(path: str | Path) -> dict[str, Any]:
    """Read a boundary GeoJSON document without modifying it."""
    source = Path(path)
    if not source.is_file():
        raise BoundaryError(f"boundary file not found: {source}")
    try:
        raw = source.read_bytes()
    except OSError as exc:
        raise BoundaryError(f"cannot read boundary file {source}: {exc}") from exc
    if not raw:
        raise BoundaryError(f"boundary file is empty: {source}")
    try:
        document = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BoundaryError(f"invalid boundary GeoJSON at {source}: {exc}") from exc
    if not isinstance(document, dict):
        raise BoundaryError("boundary GeoJSON root must be an object")
    features = document.get("features")
    if not isinstance(features, list) or not features:
        raise BoundaryError("boundary GeoJSON contains no features")
    return document


def select_feature(
    document: Mapping[str, Any],
    feature_filter: Mapping[str, Any],
    *,
    label: str = "municipality",
) -> Mapping[str, Any]:
    """Select exactly one feature matching every declared property value.

    Ambiguity is an error: two matching municipalities would make the study
    area depend on GeoJSON ordering.
    """
    if not isinstance(feature_filter, Mapping) or not feature_filter:
        raise BoundaryError("a non-empty feature filter is required")
    features = document.get("features")
    if not isinstance(features, Sequence) or isinstance(features, (str, bytes)):
        raise BoundaryError("boundary GeoJSON features must be a list")

    matches = []
    for feature in features:
        if not isinstance(feature, Mapping):
            raise BoundaryError("every boundary feature must be an object")
        properties = feature.get("properties") or {}
        if not isinstance(properties, Mapping):
            raise BoundaryError("every boundary feature properties must be an object")
        if all(properties.get(key) == value for key, value in feature_filter.items()):
            matches.append(feature)

    if len(matches) != 1:
        raise BoundaryError(
            f"expected exactly one {label} feature for {dict(feature_filter)}, "
            f"found {len(matches)}"
        )
    return matches[0]


def parse_geometry(feature: Mapping[str, Any]) -> BaseGeometry:
    """Parse a feature's geometry, rejecting absent or non-areal shapes."""
    geometry = feature.get("geometry")
    if not isinstance(geometry, Mapping):
        raise BoundaryError("boundary feature has no geometry object")
    try:
        parsed = shape(geometry)
    except (TypeError, ValueError, KeyError, GEOSException) as exc:
        raise BoundaryError(f"invalid boundary geometry: {exc}") from exc
    if parsed.is_empty:
        raise BoundaryError("boundary geometry is empty")
    if not isinstance(parsed, (Polygon, MultiPolygon)):
        raise BoundaryError(
            f"boundary geometry must be polygonal, got {parsed.geom_type}"
        )
    return parsed


def _crs(definition: Any, *, label: str):
    if not isinstance(definition, str) or not definition.strip():
        raise BoundaryError(f"{label} CRS must be a non-empty string")
    try:
        from pyproj import CRS
        from pyproj.exceptions import CRSError
    except ImportError as exc:  # pragma: no cover - pyproj is a hard dependency
        raise BoundaryError(f"pyproj is required to validate CRS values: {exc}") from exc
    try:
        return CRS.from_user_input(definition)
    except (CRSError, TypeError, ValueError) as exc:
        raise BoundaryError(f"{label} CRS {definition!r} is not a valid CRS: {exc}") from exc


def _metric_area_km2(
    geometry: BaseGeometry,
    source_crs: str,
    metric_crs: str,
) -> float:
    from pyproj import Transformer

    transformer = Transformer.from_crs(source_crs, metric_crs, always_xy=True)
    try:
        projected = shapely_transform(geometry, transformer.transform, interleaved=False)
    except (GEOSException, ValueError) as exc:
        raise BoundaryError(f"could not project boundary geometry: {exc}") from exc
    if projected.is_empty:
        raise BoundaryError("projected boundary geometry is empty")
    area = projected.area / 1_000_000
    if not math.isfinite(area) or area <= 0:
        raise BoundaryError("projected boundary area must be finite and positive")
    return area


def validate_boundary(
    geometry: BaseGeometry,
    *,
    source_crs: str,
    metric_crs: str,
    expected_area_km2: float | None = None,
    area_tolerance_km2: float | None = None,
    repair_policy: str = REPAIR_FORBID,
    feature_properties: Mapping[str, Any] | None = None,
) -> BoundaryValidation:
    """Validate a boundary geometry in its declared CRS.

    Args:
        geometry: Parsed boundary geometry, unmodified by this function.
        source_crs: CRS the geometry coordinates are expressed in.
        metric_crs: Projected CRS used for the metric area computation.
        expected_area_km2: Optional declared area to cross-check.
        area_tolerance_km2: Absolute tolerance for the area cross-check.
        repair_policy: ``forbid`` (default) rejects invalid geometry;
            ``make_valid`` records an explicit repair instead.

    Raises:
        BoundaryError: any structural, CRS, geometry or area inconsistency.
    """
    if repair_policy not in REPAIR_POLICIES:
        raise BoundaryError(
            f"repair_policy must be one of {', '.join(REPAIR_POLICIES)}"
        )
    if not isinstance(geometry, BaseGeometry):
        raise BoundaryError("geometry must be a shapely geometry")
    if geometry.is_empty:
        raise BoundaryError("boundary geometry is empty")
    if not isinstance(geometry, (Polygon, MultiPolygon)):
        raise BoundaryError(
            f"boundary geometry must be polygonal, got {geometry.geom_type}"
        )

    source = _crs(source_crs, label="source")
    metric = _crs(metric_crs, label="metric")
    if not metric.is_projected:
        raise BoundaryError(
            f"metric CRS {metric_crs!r} must be projected; area in degrees is not a measurement"
        )
    unit = None
    try:
        unit = metric.axis_info[0].unit_name.lower()
    except (AttributeError, IndexError):  # pragma: no cover - unusual CRS metadata
        unit = None
    if unit is not None and unit not in METRE_UNITS:
        raise BoundaryError(
            f"metric CRS {metric_crs!r} must use metre units, found {unit!r}"
        )

    repairs: list[str] = []
    area_before: float | None = None
    working = geometry

    if not working.is_valid:
        reason = _validity_reason(working)
        if repair_policy == REPAIR_FORBID:
            raise BoundaryError(
                f"boundary geometry is invalid ({reason}); "
                "enable make_valid only if the repair is intended and reported"
            )
        area_before = _metric_area_km2(working, source_crs, metric_crs)
        try:
            from shapely import make_valid

            repaired = make_valid(working)
        except (GEOSException, ValueError) as exc:
            raise BoundaryError(f"could not repair boundary geometry: {exc}") from exc
        if repaired.is_empty or not repaired.is_valid:
            raise BoundaryError(
                f"boundary repair did not produce a valid geometry ({reason})"
            )
        if not isinstance(repaired, (Polygon, MultiPolygon)):
            raise BoundaryError(
                f"boundary repair produced {repaired.geom_type}, which is not areal"
            )
        working = repaired
        repairs.append(f"make_valid applied to invalid geometry ({reason})")

    bounds = tuple(float(value) for value in working.bounds)
    if source.is_geographic:
        min_x, min_y, max_x, max_y = bounds
        if not (-180 <= min_x <= 180 and -180 <= max_x <= 180):
            raise BoundaryError(f"boundary longitude out of range: {bounds}")
        if not (-90 <= min_y <= 90 and -90 <= max_y <= 90):
            raise BoundaryError(f"boundary latitude out of range: {bounds}")

    area_km2 = _metric_area_km2(working, source_crs, metric_crs)

    if expected_area_km2 is not None:
        if not isinstance(expected_area_km2, (int, float)) or isinstance(
            expected_area_km2, bool
        ):
            raise BoundaryError("expected_area_km2 must be numeric")
        tolerance = 0.05 if area_tolerance_km2 is None else area_tolerance_km2
        if not isinstance(tolerance, (int, float)) or tolerance < 0:
            raise BoundaryError("area_tolerance_km2 must be a non-negative number")
        if abs(area_km2 - float(expected_area_km2)) > tolerance:
            raise BoundaryError(
                f"boundary area {area_km2:.6f} km² differs from the declared "
                f"{float(expected_area_km2):.6f} km² by more than {tolerance} km²"
            )

    return BoundaryValidation(
        geometry_type=working.geom_type,
        source_crs=source.to_string(),
        metric_crs=metric.to_string(),
        area_km2=area_km2,
        bounds=(bounds[0], bounds[1], bounds[2], bounds[3]),
        repairs=tuple(repairs),
        area_km2_before_repair=area_before,
        feature_properties=dict(feature_properties) if feature_properties else None,
    )


def _validity_reason(geometry: BaseGeometry) -> str:
    """Return a short, stable validity explanation without validating twice."""
    try:
        from shapely.validation import explain_validity

        return explain_validity(geometry)
    except (GEOSException, ValueError):  # pragma: no cover - defensive
        return "reason not available"


def prepare_boundary(
    path: str | Path,
    *,
    feature_filter: Mapping[str, Any] | None = None,
    source_crs: str = "EPSG:4326",
    metric_crs: str = "EPSG:32645",
    expected_area_km2: float | None = None,
    area_tolerance_km2: float | None = None,
    repair_policy: str = REPAIR_FORBID,
) -> tuple[BaseGeometry, BoundaryValidation]:
    """Load, select and validate the boundary in one call.

    The returned geometry is the validated shape; when a repair was permitted
    the repaired geometry is returned and the repair is recorded in the
    validation. The file on disk is never written.
    """
    document = load_boundary_geojson(path)
    if feature_filter is None:
        features = document.get("features") or []
        if len(features) != 1:
            raise BoundaryError(
                "a feature filter is required when the boundary file contains "
                f"{len(features)} features"
            )
        feature = features[0]
    else:
        feature = select_feature(document, feature_filter)

    parsed = parse_geometry(feature)
    validation = validate_boundary(
        parsed,
        source_crs=source_crs,
        metric_crs=metric_crs,
        expected_area_km2=expected_area_km2,
        area_tolerance_km2=area_tolerance_km2,
        repair_policy=repair_policy,
        feature_properties=feature.get("properties"),
    )
    if validation.was_repaired:
        from shapely import make_valid

        return make_valid(parsed), validation
    return parsed, validation


__all__ = [
    "BoundaryError",
    "BoundaryValidation",
    "REPAIR_FORBID",
    "REPAIR_MAKE_VALID",
    "load_boundary_geojson",
    "parse_geometry",
    "prepare_boundary",
    "select_feature",
    "validate_boundary",
]
