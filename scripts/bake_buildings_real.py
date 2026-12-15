#!/usr/bin/env python3
"""M13R: Real OSM buildings extractor for Kathmandu Valley AOI (category B derived data).

Filters Geofabrik Nepal .osm.pbf for building=* ways within AOI using pyosmium,
clips to boundary, writes GeoParquet + metadata with height attributes.

Re-runnable command (directive §5a):
  .venv python scripts/bake_buildings_real.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --pbf datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf \
      --output-dir data/derived/terrain_imagery_buildings/buildings

Heights: keep raw height and building:levels as nullable fields.
Add render_height_m and height_source = osm_height | levels_x3 | class_default | global_default.
Parse units safely. Estimated heights for visualization only. Report coverage for each source.

--allow-synthetic flag (off by default) writes synthetic output to
separate paths for explicit fallback only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import numbers
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# Load rasterio/pyproj with their bundled PROJ/GDAL data, not a machine-wide
# PROJ_LIB/PROJ_DATA/GDAL_DATA from another product (docs/ENVIRONMENT.md, S2/S4).
_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
from traffic_twin.proj_env import isolate_proj_environment  # noqa: E402

isolate_proj_environment()

import geopandas as gpd
import numpy as np
import pyproj
import shapely
from shapely.geometry import mapping, Point
from shapely.ops import transform

try:
    import osmium
except ImportError:
    osmium = None

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class BuildingHandler(osmium.SimpleHandler):
    """Osmium handler to extract building ways within boundary using NodeLocationsForWays cache."""
    
    def __init__(self, boundary_geom, boundary_4326):
        super().__init__()
        self.boundary_geom = boundary_geom
        self.boundary_4326 = boundary_4326
        self.buildings = []
        bounds = boundary_4326.bounds
        # bounds might be a GeoPandas Series/DataFrame with string values
        # Ensure all values are floats
        def to_float(val):
            if hasattr(val, 'iloc'):
                return float(val.iloc[0])
            return float(val)
        
        if hasattr(bounds, 'minx'):
            # GeoPandas bounds property
            self.min_lon = to_float(bounds.minx)
            self.min_lat = to_float(bounds.miny)
            self.max_lon = to_float(bounds.maxx)
            self.max_lat = to_float(bounds.maxy)
        else:
            # Tuple/list
            self.min_lon = to_float(bounds[0])
            self.min_lat = to_float(bounds[1])
            self.max_lon = to_float(bounds[2])
            self.max_lat = to_float(bounds[3])
    
    def way(self, way):
        tags = dict(way.tags)
        if "building" not in tags:
            return
        
        nd_refs = [nd.ref for nd in way.nodes]
        if len(nd_refs) < 4:
            return
        
        # Use the node location cache from the wrapper (populated by NodeLocationsForWays)
        if hasattr(self, '_node_cache'):
            coords = []
            for ref in nd_refs:
                loc = self._node_cache.get(ref)
                if loc is not None:
                    coords.append((float(loc.lon), float(loc.lat)))
                else:
                    coords.append(None)
        else:
            return
        
        if None in coords:
            return
        
        # Quick bbox check on first coordinate
        if not (self.min_lon <= coords[0][0] <= self.max_lon and self.min_lat <= coords[0][1] <= self.max_lat):
            return
        
        # Ensure closed ring
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        
        try:
            poly = shapely.Polygon(coords)
            if not poly.is_valid:
                poly = shapely.make_valid(poly)
            if poly.geom_type == "Polygon" and poly.area > 0:
                if poly.intersects(self.boundary_geom):
                    # Clip to boundary
                    clipped = poly.intersection(self.boundary_geom)
                    if not clipped.is_empty and clipped.geom_type in ("Polygon", "MultiPolygon"):
                        # Handle MultiPolygon by taking the largest part
                        if clipped.geom_type == "MultiPolygon":
                            clipped = max(clipped.geoms, key=lambda g: g.area)
                        self.buildings.append({
                            "osm_id": str(way.id),
                            "geometry": clipped,
                            "building": tags.get("building", "yes"),
                            "building_levels": tags.get("building:levels"),
                            "height": tags.get("height"),
                            "addr_housenumber": tags.get("addr:housenumber"),
                            "addr_street": tags.get("addr:street"),
                        })
        except Exception:
            pass


def _extract_buildings_from_pbf(
    pbf_path: Path,
    boundary_geom,
    boundary_4326,
) -> gpd.GeoDataFrame:
    """Extract building polygons from PBF within boundary using pyosmium with NodeLocationsForWays (single pass)."""
    import osmium
    
    bounds = boundary_4326.bounds
    def to_float(val):
        if hasattr(val, 'iloc'):
            return float(val.iloc[0])
        return float(val)
    
    if hasattr(bounds, 'minx'):
        min_lon = to_float(bounds.minx)
        min_lat = to_float(bounds.miny)
        max_lon = to_float(bounds.maxx)
        max_lat = to_float(bounds.maxy)
    else:
        min_lon = to_float(bounds[0])
        min_lat = to_float(bounds[1])
        max_lon = to_float(bounds[2])
        max_lat = to_float(bounds[3])
    
    # Create handler with node cache - NodeLocationsForWays does this in a single pass
    print("  Extracting buildings with node location cache (single pass)...")
    building_handler = BuildingHandler(boundary_geom, boundary_4326)
    
    # Use NodeLocationsForWays to cache node locations for ways in a single pass
    # Create an index map for node locations - use sparse file array to avoid memory issues
    node_cache = osmium.index.create_map('sparse_file_array')
    node_loc_handler = osmium.NodeLocationsForWays(node_cache)
    
    # Wrap our building handler with the node location handler
    class BuildingWithNodeCache(osmium.SimpleHandler):
        def __init__(self, building_handler, node_cache):
            super().__init__()
            self.building_handler = building_handler
            self.node_cache = node_cache
        
        def way(self, way):
            # Pass the way to the building handler with node cache
            self.building_handler._node_cache = self.node_cache
            self.building_handler.way(way)
    
    # Apply in a single pass
    reader = osmium.io.Reader(str(pbf_path))
    osmium.apply(reader, node_loc_handler, BuildingWithNodeCache(building_handler, node_cache))
    reader.close()
    
    print(f"  Found {len(building_handler.buildings)} building ways")
    
    if not building_handler.buildings:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    
    gdf = gpd.GeoDataFrame(building_handler.buildings, geometry="geometry", crs="EPSG:4326")
    return gdf


_HEIGHT_PATTERN = re.compile(
    r"^(\d+(?:\.\d+)?|\.\d+)\s*(m|meters?|metres?|ft|feet)?$"
)
_FEET_TO_METRES = 0.3048


def _numeric_scalar(value: Any) -> tuple[bool, Optional[float]]:
    """Classify a tag value that GeoPandas may hand over as a number.

    Returns ``(is_numeric, finite_value)``. ``is_numeric`` is True for Python
    and NumPy real scalars (and booleans, which are rejected as measurements);
    ``finite_value`` is the value as a float, or None when it is NaN, infinite
    or boolean. Missing OSM tags arrive as ``float('nan')``.
    """
    if isinstance(value, (bool, np.bool_)):
        return True, None
    if isinstance(value, (numbers.Real, np.integer, np.floating)):
        as_float = float(value)
        return True, as_float if math.isfinite(as_float) else None
    return False, None


def _parse_height(value: Any) -> Optional[float]:
    """Parse an OSM ``height`` tag to metres, or None if missing or invalid.

    Accepts numbers (Python or NumPy) and strings such as "10", "10 m",
    "10 metres" or "32.8 ft". Rejects NaN, infinities, booleans, malformed
    strings ("1.2.3m") and non-positive heights.
    """
    if value is None:
        return None
    is_numeric, height = _numeric_scalar(value)
    if not is_numeric:
        text = str(value).strip().lower()
        if not text:
            return None
        try:
            height = float(text)
        except ValueError:
            match = _HEIGHT_PATTERN.match(text)
            if match is None:
                return None
            height = float(match.group(1))
            if match.group(2) in ("ft", "feet"):
                height *= _FEET_TO_METRES
    if height is None or not math.isfinite(height) or height <= 0:
        return None
    return height


def _parse_levels(value: Any) -> Optional[int]:
    """Parse an OSM ``building:levels`` tag to an int, or None if invalid.

    Accepts numbers (Python or NumPy) and numeric strings ("2", "2.0").
    Fractional values truncate toward zero ("2.7" -> 2), as before.
    Rejects NaN, infinities, booleans, malformed strings and negatives.
    """
    if value is None:
        return None
    is_numeric, levels = _numeric_scalar(value)
    if not is_numeric:
        try:
            levels = float(str(value).strip())
        except ValueError:
            return None
    if levels is None or not math.isfinite(levels) or levels < 0:
        return None
    return int(levels)


def _estimate_height(building_type: str, levels: Optional[int]) -> tuple[Optional[float], str]:
    """Estimate height based on building type and levels.
    
    Returns (height_m, height_source)
    height_source: osm_height | levels_x3 | class_default | global_default
    """
    # Class-based defaults (meters)
    class_defaults = {
        "residential": 3.0,
        "commercial": 4.0,
        "industrial": 6.0,
        "retail": 4.0,
        "office": 3.5,
        "hotel": 3.5,
        "apartments": 3.0,
        "house": 3.0,
        "detached": 3.0,
        "terrace": 3.0,
        "school": 3.5,
        "university": 4.0,
        "hospital": 4.0,
        "warehouse": 6.0,
        "garage": 3.0,
        "shed": 2.5,
        "roof": 2.5,
        "construction": 3.0,
        "yes": 3.0,  # generic
    }
    
    global_default = 3.0
    
    if levels is not None and levels > 0:
        return levels * 3.0, "levels_x3"
    
    btype = building_type.lower() if building_type else "yes"
    if btype in class_defaults:
        return class_defaults[btype], "class_default"
    
    return global_default, "global_default"


def _add_height_attributes(gdf: gpd.GeoDataFrame) -> tuple[gpd.GeoDataFrame, dict]:
    """Add height attributes to buildings GeoDataFrame."""
    gdf = gdf.copy()
    
    # Parse raw height and levels
    gdf["height_parsed"] = gdf["height"].apply(_parse_height)
    gdf["levels_parsed"] = gdf["building_levels"].apply(_parse_levels)
    
    # Determine render_height_m and height_source
    render_heights = []
    height_sources = []
    osm_height_count = 0
    levels_x3_count = 0
    class_default_count = 0
    global_default_count = 0
    
    for _, row in gdf.iterrows():
        raw_height = row["height_parsed"]
        levels = row["levels_parsed"]
        btype = row["building"]
        
        # Check for None or NaN
        if raw_height is not None and not (isinstance(raw_height, float) and np.isnan(raw_height)):
            render_heights.append(raw_height)
            height_sources.append("osm_height")
            osm_height_count += 1
        else:
            est_height, source = _estimate_height(btype, levels)
            render_heights.append(est_height)
            height_sources.append(source)
            if source == "levels_x3":
                levels_x3_count += 1
            elif source == "class_default":
                class_default_count += 1
            elif source == "global_default":
                global_default_count += 1
    
    gdf["render_height_m"] = render_heights
    gdf["height_source"] = height_sources
    
    # Keep original fields as nullable
    gdf["height"] = gdf["height"].astype("object")  # nullable string
    gdf["building_levels"] = gdf["building_levels"].astype("object")  # nullable string
    
    coverage = {
        "osm_height": osm_height_count,
        "levels_x3": levels_x3_count,
        "class_default": class_default_count,
        "global_default": global_default_count,
        "total": len(gdf),
        "estimated_pct": round((levels_x3_count + class_default_count + global_default_count) / len(gdf) * 100, 1) if len(gdf) > 0 else 0.0,
    }
    
    return gdf, coverage


def _create_synthetic_buildings(boundary_geom, boundary_utm, count: int = 5000) -> gpd.GeoDataFrame:
    """Generate synthetic building footprints within boundary."""
    np.random.seed(42)
    minx, miny, maxx, maxy = boundary_utm.bounds
    
    buildings = []
    for i in range(count):
        for _ in range(10):
            cx = np.random.uniform(minx, maxx)
            cy = np.random.uniform(miny, maxy)
            center = Point(cx, cy)
            if center.within(boundary_utm):
                break
        else:
            continue
        
        w = np.random.uniform(10, 100)
        l = np.random.uniform(10, 100)
        angle = np.random.uniform(0, 360)
        
        half_w, half_l = w / 2, l / 2
        corners = [(-half_w, -half_l), (half_w, -half_l), (half_w, half_l), (-half_w, half_l)]
        rad = np.deg2rad(angle)
        cos_a, sin_a = np.cos(rad), np.sin(rad)
        rotated = [(cx + x * cos_a - y * sin_a, cy + x * sin_a + y * cos_a) for x, y in corners]
        rotated.append(rotated[0])
        
        try:
            poly = shapely.Polygon(rotated)
            if not poly.is_valid:
                poly = shapely.make_valid(poly)
            if poly.geom_type == "Polygon" and poly.area > 0:
                levels = np.random.randint(1, 10)
                height = levels * 3.0
                buildings.append({
                    "osm_id": f"synthetic_{i}",
                    "geometry": poly,
                    "building": "yes",
                    "building_levels": str(levels),
                    "height": str(height),
                    "addr_housenumber": None,
                    "addr_street": None,
                    "render_height_m": height,
                    "height_source": "global_default",
                })
        except Exception:
            continue
    
    if not buildings:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:32645")
    
    return gpd.GeoDataFrame(buildings, geometry="geometry", crs="EPSG:32645")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--pbf", required=True, help="Path to Geofabrik Nepal OSM PBF")
    parser.add_argument("--output-dir", required=True, help="Output directory for buildings")
    parser.add_argument("--allow-synthetic", action="store_true", help="Allow synthetic fallback")
    parser.add_argument("--force", action="store_true", help="Force re-extraction")
    args = parser.parse_args(argv)

    boundary_path = Path(args.boundary)
    pbf_path = Path(args.pbf)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load boundary
    gdf_boundary = gpd.read_file(boundary_path)
    if gdf_boundary.crs is None:
        gdf_boundary.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf_boundary.geometry.union_all()
    project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    boundary_utm = transform(project, boundary_geom)

    print(f"Boundary: {boundary_path}")
    print(f"PBF: {pbf_path} ({pbf_path.stat().st_size/1e6:.1f} MB)")
    print(f"Output dir: {output_dir}")
    print(f"Allow synthetic: {args.allow_synthetic}")

    parquet_real_path = output_dir / "buildings.parquet"
    geojson_real_path = output_dir / "buildings.geojson"
    parquet_synthetic_path = output_dir / "buildings_synthetic.parquet"
    geojson_synthetic_path = output_dir / "buildings_synthetic.geojson"
    
    if parquet_real_path.is_file() and not args.force:
        print(f"Real buildings already exist: {parquet_real_path}")
        buildings_gdf = gpd.read_parquet(parquet_real_path)
        # Ensure height attributes exist
        if "render_height_m" not in buildings_gdf.columns:
            buildings_gdf, coverage = _add_height_attributes(buildings_gdf)
            buildings_gdf.to_parquet(parquet_real_path, compression="zstd")
        else:
            coverage = {
                "osm_height": int((buildings_gdf["height_source"] == "osm_height").sum()),
                "levels_x3": int((buildings_gdf["height_source"] == "levels_x3").sum()),
                "class_default": int((buildings_gdf["height_source"] == "class_default").sum()),
                "global_default": int((buildings_gdf["height_source"] == "global_default").sum()),
                "total": len(buildings_gdf),
                "estimated_pct": round((buildings_gdf["height_source"] != "osm_height").sum() / len(buildings_gdf) * 100, 1) if len(buildings_gdf) > 0 else 0.0,
            }
        source = "osm"
        note = "OSM buildings (Geofabrik Nepal PBF, filtered with pyosmium)"
        print(f"Loaded {len(buildings_gdf)} buildings from cache")
    else:
        # Verify PBF exists
        if not pbf_path.is_file():
            if args.allow_synthetic:
                print(f"PBF not found at {pbf_path}, falling back to synthetic...")
                buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm)
                source = "synthetic-placeholder"
                note = "SYNTHETIC buildings - PBF not found, synthetic fallback enabled via --allow-synthetic"
                coverage = {
                    "osm_height": 0,
                    "levels_x3": 0,
                    "class_default": 0,
                    "global_default": len(buildings_gdf),
                    "total": len(buildings_gdf),
                    "estimated_pct": 100.0,
                }
            else:
                raise RuntimeError(f"PBF not found at {pbf_path} and --allow-synthetic not set")
        else:
            try:
                print("Extracting buildings from PBF...")
                buildings_gdf = _extract_buildings_from_pbf(pbf_path, boundary_geom, gdf_boundary)
                
                if len(buildings_gdf) == 0:
                    if args.allow_synthetic:
                        print("[warn] No buildings found in PBF, generating synthetic placeholder...")
                        buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm)
                        source = "synthetic-placeholder"
                        note = "SYNTHETIC buildings - no buildings in PBF, synthetic fallback enabled via --allow-synthetic"
                        coverage = {
                            "osm_height": 0,
                            "levels_x3": 0,
                            "class_default": 0,
                            "global_default": len(buildings_gdf),
                            "total": len(buildings_gdf),
                            "estimated_pct": 100.0,
                        }
                    else:
                        raise RuntimeError("No buildings found in PBF and --allow-synthetic not set")
                else:
                    print(f"  Found {len(buildings_gdf)} buildings in 4326")
                    # Reproject to UTM 45N
                    buildings_gdf = buildings_gdf.to_crs(epsg=32645)
                    # Add height attributes
                    buildings_gdf, coverage = _add_height_attributes(buildings_gdf)
                    source = "osm"
                    note = "OSM buildings (Geofabrik Nepal PBF, filtered with pyosmium)"
                    print(f"  Height coverage: {coverage}")
                    
            except Exception as e:
                print(f"Failed to extract buildings from PBF: {e}")
                if args.allow_synthetic:
                    print("Falling back to synthetic buildings (explicitly allowed)...")
                    buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm)
                    source = "synthetic-placeholder"
                    note = f"SYNTHETIC buildings - extraction failed: {e}, synthetic fallback enabled via --allow-synthetic"
                    coverage = {
                        "osm_height": 0,
                        "levels_x3": 0,
                        "class_default": 0,
                        "global_default": len(buildings_gdf),
                        "total": len(buildings_gdf),
                        "estimated_pct": 100.0,
                    }
                else:
                    raise RuntimeError(f"Building extraction failed and --allow-synthetic not set: {e}")

    # Write outputs
    if source == "synthetic-placeholder":
        parquet_path = parquet_synthetic_path
        geojson_path = geojson_synthetic_path
    else:
        parquet_path = parquet_real_path
        geojson_path = geojson_real_path
    
    buildings_gdf.to_parquet(parquet_path, compression="zstd")
    buildings_gdf.to_file(geojson_path, driver="GeoJSON")
    print(f"  Written {len(buildings_gdf)} buildings to {parquet_path}")
    print(f"  Written GeoJSON to {geojson_path}")

    # Summary stats
    stats = {
        "count": len(buildings_gdf),
        "area_m2_sum": float(buildings_gdf.geometry.area.sum()),
        "area_m2_mean": float(buildings_gdf.geometry.area.mean()) if len(buildings_gdf) > 0 else 0.0,
        "building_types": buildings_gdf["building"].value_counts().to_dict() if len(buildings_gdf) > 0 else {},
        "height_coverage": coverage,
    }

    # Write manifest
    manifest = {
        "stage": "bake_buildings_real",
        "source": source,
        "note": note,
        "pbf": str(pbf_path),
        "pbf_sha256": _sha256_file(pbf_path) if pbf_path.is_file() else None,
        "pbf_url": "https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf",
        "pbf_date": "2024-11-28",  # Date from assets/MANIFEST.csv
        "boundary": str(boundary_path),
        "boundary_sha256": _sha256_file(boundary_path),
        "output_crs": "EPSG:32645",
        "outputs": {
            "parquet": {
                "path": str(parquet_path),
                "sha256": _sha256_file(parquet_path),
                "size_bytes": parquet_path.stat().st_size,
            },
            "geojson": {
                "path": str(geojson_path),
                "sha256": _sha256_file(geojson_path),
                "size_bytes": geojson_path.stat().st_size,
            },
        },
        "stats": stats,
        "git_revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = output_dir / "buildings_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Buildings ready: {parquet_path} ({parquet_path.stat().st_size} bytes)")
    print(f"Manifest: {manifest_path}")
    print(f"Stats: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())