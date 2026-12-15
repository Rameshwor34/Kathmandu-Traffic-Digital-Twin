"""OSM building footprints for the pinned study area, with full drop accounting (S4).

Replaces the M13R way-only extractor, which ignored multipolygon relations,
tested only the first vertex against the bounding box, kept only the largest
part of a clipped building and swallowed every error with ``except: pass``.

Method
------
* pyosmium ``FileProcessor`` with node locations and the libosmium area
  assembler: closed ways and ``type=multipolygon`` relations tagged
  ``building=*`` become areas (polygons with holes).
* ``building=no`` is excluded. ``building:part`` is a different key and is
  not counted as a building.
* An area is kept if it intersects the boundary; it is clipped to it and all
  polygon parts are kept (MultiPolygon allowed). Invalid geometry is repaired
  with ``shapely.make_valid``; anything that still is not polygonal, or has
  zero area, is dropped and counted.
* Every building-tagged object is accounted for in ``stats``. The invariant
  ``areas_assembled == kept + Σ dropped_*`` is checked and the result is
  returned only if it holds.

Areas are measured in EPSG:32645. Nothing here invents or estimates data.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import osmium
import shapely
from pyproj import Transformer
from shapely.geometry.base import BaseGeometry
from shapely.prepared import prep

METRIC_CRS = "EPSG:32645"
# A building whose first outer-ring vertex lies more than this many degrees
# outside the boundary's bounding box cannot intersect it (no building is
# ~1 km across), so it is rejected before any geometry is built.
QUICK_REJECT_MARGIN_DEG = 0.01
PROGRESS_EVERY = 500_000
_TO_METRIC = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True)

KEPT_TAGS = ("building", "building:levels", "height", "min_height", "building:min_level",
             "roof:shape", "name", "amenity", "addr:street", "addr:housenumber")


@dataclass
class ExtractionStats:
    building_ways_seen: int = 0
    building_ways_closed: int = 0
    building_relations_seen: int = 0
    excluded_building_no: int = 0
    areas_assembled: int = 0
    areas_from_ways: int = 0
    areas_from_relations: int = 0
    dropped_outside_bbox: int = 0
    dropped_outside_boundary: int = 0
    dropped_geometry_error: int = 0
    dropped_not_polygonal: int = 0
    dropped_zero_area: int = 0
    repaired_invalid: int = 0
    clipped_at_boundary: int = 0
    kept: int = 0
    kept_multipolygon: int = 0
    geometry_errors: Counter = field(default_factory=Counter)

    def dropped_total(self) -> int:
        return (self.dropped_outside_bbox + self.dropped_outside_boundary
                + self.dropped_geometry_error + self.dropped_not_polygonal
                + self.dropped_zero_area)

    def check(self) -> None:
        """Every assembled, non-excluded area is either kept or dropped once."""
        considered = self.areas_assembled - self.excluded_building_no
        if considered != self.kept + self.dropped_total():
            raise AssertionError(
                f"building accounting mismatch: {considered} considered != "
                f"{self.kept} kept + {self.dropped_total()} dropped"
            )

    def as_dict(self) -> dict[str, Any]:
        data = {k: v for k, v in self.__dict__.items() if k != "geometry_errors"}
        data["dropped_total"] = self.dropped_total()
        # Closed building ways that libosmium could not assemble (e.g. self-
        # intersecting rings); reported, not silently absorbed.
        data["closed_ways_not_assembled"] = self.building_ways_closed - self.areas_from_ways
        data["geometry_errors"] = dict(self.geometry_errors.most_common(10))
        return data


def _polygonal(geometry: BaseGeometry) -> BaseGeometry | None:
    """Polygon/MultiPolygon part of a geometry (e.g. from make_valid), else None."""
    if geometry.is_empty:
        return None
    if geometry.geom_type in ("Polygon", "MultiPolygon"):
        return geometry
    if geometry.geom_type == "GeometryCollection":
        parts = [g for g in geometry.geoms if g.geom_type in ("Polygon", "MultiPolygon")]
        if parts:
            return shapely.union_all(parts)
    return None


def area_m2(geometry: BaseGeometry) -> float:
    return shapely.transform(geometry, _TO_METRIC.transform, interleaved=False).area


def _first_vertex(area: Any) -> tuple[float, float] | None:
    for ring in area.outer_rings():
        for node in ring:
            if node.location.valid():
                return node.location.lon, node.location.lat
            return None
    return None


def extract_buildings(source: Path | str, boundary: BaseGeometry,
                      progress: Any = None) -> tuple[list[dict[str, Any]], ExtractionStats]:
    """Extract building footprints (EPSG:4326) intersecting ``boundary`` (EPSG:4326).

    ``source`` may be any format libosmium reads (.osm.pbf, .osm, .osm.bz2).
    Returns (records, stats); each record has ``geometry`` (clipped, lon/lat),
    ``osm_type`` ('way' or 'relation'), ``osm_id``, ``area_m2``,
    ``clipped`` and the KEPT_TAGS that are present.
    """
    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("boundary must be a valid, non-empty geometry")
    stats = ExtractionStats()
    prepared = prep(boundary)
    minx, miny, maxx, maxy = boundary.bounds
    wkb = osmium.geom.WKBFactory()
    records: list[dict[str, Any]] = []
    qx0, qy0 = minx - QUICK_REJECT_MARGIN_DEG, miny - QUICK_REJECT_MARGIN_DEG
    qx1, qy1 = maxx + QUICK_REJECT_MARGIN_DEG, maxy + QUICK_REJECT_MARGIN_DEG
    seen = 0

    processor = (
        osmium.FileProcessor(str(source))
        .with_locations()
        .with_areas(osmium.filter.KeyFilter("building"))
        .with_filter(osmium.filter.KeyFilter("building"))
    )
    for obj in processor:
        seen += 1
        if progress is not None and seen % PROGRESS_EVERY == 0:
            progress(f"  ... {seen:,} building objects read, {stats.kept:,} kept so far")
        if obj.is_way():
            stats.building_ways_seen += 1
            if obj.is_closed():
                stats.building_ways_closed += 1
            continue
        if obj.is_relation():
            stats.building_relations_seen += 1
            continue
        if not obj.is_area():
            continue

        stats.areas_assembled += 1
        from_way = obj.from_way()
        if from_way:
            stats.areas_from_ways += 1
        else:
            stats.areas_from_relations += 1
        tags = {tag.k: tag.v for tag in obj.tags}
        if tags.get("building") == "no":
            stats.excluded_building_no += 1
            continue

        vertex = _first_vertex(obj)
        if vertex is not None and not (qx0 <= vertex[0] <= qx1 and qy0 <= vertex[1] <= qy1):
            stats.dropped_outside_bbox += 1
            continue

        try:
            geometry = shapely.from_wkb(wkb.create_multipolygon(obj))
        except Exception as exc:  # libosmium/GEOS errors are recorded, never hidden
            stats.dropped_geometry_error += 1
            stats.geometry_errors[type(exc).__name__] += 1
            continue

        gx0, gy0, gx1, gy1 = geometry.bounds
        if gx1 < minx or gx0 > maxx or gy1 < miny or gy0 > maxy:
            stats.dropped_outside_bbox += 1
            continue
        if not geometry.is_valid:
            stats.repaired_invalid += 1
            geometry = _polygonal(shapely.make_valid(geometry))
            if geometry is None:
                stats.dropped_not_polygonal += 1
                continue
        if not prepared.intersects(geometry):
            stats.dropped_outside_boundary += 1
            continue

        clipped = False
        if not prepared.contains(geometry):
            geometry = _polygonal(shapely.intersection(geometry, boundary))
            clipped = True
            if geometry is None:
                stats.dropped_not_polygonal += 1
                continue
        if geometry.geom_type == "MultiPolygon" and len(geometry.geoms) == 1:
            geometry = geometry.geoms[0]

        footprint = area_m2(geometry)
        if footprint <= 0.0:
            stats.dropped_zero_area += 1
            continue

        stats.kept += 1
        stats.clipped_at_boundary += int(clipped)
        stats.kept_multipolygon += int(geometry.geom_type == "MultiPolygon")
        record = {
            "geometry": geometry,
            "osm_type": "way" if from_way else "relation",
            "osm_id": int(obj.orig_id()),
            "area_m2": footprint,
            "clipped": clipped,
        }
        for key in KEPT_TAGS:
            if key in tags:
                record[key.replace(":", "_")] = tags[key]
        records.append(record)

    stats.check()
    return records, stats


__all__ = ["ExtractionStats", "KEPT_TAGS", "METRIC_CRS", "QUICK_REJECT_MARGIN_DEG", "area_m2", "extract_buildings"]
