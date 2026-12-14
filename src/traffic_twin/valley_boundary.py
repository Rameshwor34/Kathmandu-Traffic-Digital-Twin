"""Pinned Kathmandu Valley study boundary (S3).

The study area is the union of five local-level units from the Open Knowledge
Nepal ``bagmati.geojson`` (CC BY 4.0): Kathmandu, Kirtipur, Lalitpur,
Bhaktapur and Madhyapur Thimi. The union is written once to a small, tracked
GeoJSON (``configs/boundaries/kathmandu_valley_5mun.geojson``) whose SHA-256
is pinned in ``configs/network/network.yaml``.

Areas are always measured in EPSG:32645 (UTM 45N). The earlier
``degrees**2 * 111.32**2`` estimate ignored latitude and overstated the area
by about 1/cos(27.7 deg), giving ~133.7 km2 for a 117.948 km2 polygon.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

import shapely
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.geometry.base import BaseGeometry

AOI_ID = "valley"
NAME = (
    "Kathmandu Valley (five core municipalities: Kathmandu, Kirtipur, "
    "Lalitpur, Bhaktapur, Madhyapur Thimi)"
)

SOURCE_RELATIVE_PATH = "datasets/external/boundaries/bagmati.geojson"
SOURCE_URL = "https://localboundries.oknp.org/data/local-level/bagmati.geojson"
SOURCE_SHA256 = "f09aff92d41f0f0038136c30750722b054621a79e5519235699ee5add57c20ec"
SOURCE_LICENSE = "CC BY 4.0"
ATTRIBUTION = (
    "Contains data from Open Knowledge Nepal LocalBoundaries (CC BY 4.0); "
    "derived by union of five local-level features."
)

PINNED_RELATIVE_PATH = "configs/boundaries/kathmandu_valley_5mun.geojson"
GENERATOR = "scripts/create_valley_boundary.py"

# (DISTRICT, GaPa_NaPa) pairs. Matching on both fields avoids picking up a
# same-named unit in another district.
VALLEY_FEATURES: tuple[tuple[str, str], ...] = (
    ("KATHMANDU", "Kathmandu"),
    ("KATHMANDU", "Kirtipur"),
    ("LALITPUR", "Lalitpur"),
    ("BHAKTAPUR", "Bhaktapur"),
    ("BHAKTAPUR", "Madhyapur Thimi"),
)

METRIC_CRS = "EPSG:32645"
GEOGRAPHIC_CRS = "EPSG:4326"
EXPECTED_AREA_KM2 = 117.948
AREA_TOLERANCE_KM2 = 0.01

_TO_METRIC = Transformer.from_crs(GEOGRAPHIC_CRS, METRIC_CRS, always_xy=True)


class ValleyBoundaryError(ValueError):
    """Raised when the source document or the pinned boundary is invalid."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def area_km2_epsg32645(geometry: BaseGeometry) -> float:
    """Planar area in km2 after projecting lon/lat (EPSG:4326) to EPSG:32645."""
    projected = shapely.transform(geometry, _TO_METRIC.transform, interleaved=False)
    return projected.area / 1_000_000.0


def _as_polygonal(geometry: BaseGeometry, label: str) -> Polygon | MultiPolygon:
    if not isinstance(geometry, (Polygon, MultiPolygon)):
        raise ValleyBoundaryError(f"{label}: expected Polygon or MultiPolygon, got {geometry.geom_type}")
    if geometry.is_empty or not geometry.is_valid:
        raise ValleyBoundaryError(f"{label}: geometry is empty or invalid")
    return geometry


def select_valley_union(document: Mapping[str, Any]) -> Polygon | MultiPolygon:
    """Union of exactly the five VALLEY_FEATURES in a LocalBoundaries document."""
    features = document.get("features")
    if not isinstance(features, list):
        raise ValleyBoundaryError("source document has no feature list")

    matches: dict[tuple[str, str], BaseGeometry] = {}
    for feature in features:
        properties = feature.get("properties") or {}
        key = (properties.get("DISTRICT"), properties.get("GaPa_NaPa"))
        if key not in VALLEY_FEATURES:
            continue
        if key in matches:
            raise ValleyBoundaryError(f"duplicate valley feature: {key}")
        try:
            geometry = shape(feature["geometry"])
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValleyBoundaryError(f"unreadable geometry for {key}: {exc}") from exc
        matches[key] = _as_polygonal(geometry, f"feature {key}")

    missing = [key for key in VALLEY_FEATURES if key not in matches]
    if missing:
        raise ValleyBoundaryError(f"missing valley features: {missing}")

    union = shapely.union_all([matches[key] for key in VALLEY_FEATURES])
    return _as_polygonal(shapely.normalize(union), "valley union")


def build_feature_collection(union: BaseGeometry, *, source_sha256: str) -> dict[str, Any]:
    """GeoJSON (RFC 7946, lon/lat) FeatureCollection with one valley feature."""
    area = area_km2_epsg32645(union)
    properties = {
        "aoi_id": AOI_ID,
        "name": NAME,
        "municipalities": [f"{district}/{unit}" for district, unit in VALLEY_FEATURES],
        "area_km2_epsg32645": round(area, 3),
        "area_method": f"planar area after projecting {GEOGRAPHIC_CRS} to {METRIC_CRS}",
        "source_file": SOURCE_RELATIVE_PATH,
        "source_url": SOURCE_URL,
        "source_sha256": source_sha256,
        "license": SOURCE_LICENSE,
        "attribution": ATTRIBUTION,
        "generator": GENERATOR,
    }
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "properties": properties, "geometry": mapping(union)},
        ],
    }


def dumps_geojson(collection: Mapping[str, Any]) -> str:
    """Deterministic serialisation: sorted keys, compact separators, LF ending."""
    return json.dumps(collection, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"


def load_pinned(path: Path) -> tuple[Polygon | MultiPolygon, dict[str, Any]]:
    """Load the pinned single-feature boundary file and validate its shape."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    features = document.get("features") if isinstance(document, Mapping) else None
    if not isinstance(features, list) or len(features) != 1:
        raise ValleyBoundaryError("pinned boundary must contain exactly one feature")
    feature = features[0]
    properties = dict(feature.get("properties") or {})
    if properties.get("aoi_id") != AOI_ID:
        raise ValleyBoundaryError(f"pinned boundary aoi_id must be {AOI_ID!r}")
    geometry = _as_polygonal(shape(feature["geometry"]), "pinned boundary")
    return geometry, properties


__all__ = [
    "AOI_ID",
    "AREA_TOLERANCE_KM2",
    "ATTRIBUTION",
    "EXPECTED_AREA_KM2",
    "GENERATOR",
    "METRIC_CRS",
    "NAME",
    "PINNED_RELATIVE_PATH",
    "SOURCE_LICENSE",
    "SOURCE_RELATIVE_PATH",
    "SOURCE_SHA256",
    "SOURCE_URL",
    "VALLEY_FEATURES",
    "ValleyBoundaryError",
    "area_km2_epsg32645",
    "build_feature_collection",
    "dumps_geojson",
    "load_pinned",
    "select_valley_union",
    "sha256_file",
]
