#!/usr/bin/env python3
"""M13R: Real OSM buildings extractor for Kathmandu Valley AOI (category B derived data).

Assembles building=* areas (closed ways and multipolygon relations) from the
Geofabrik Nepal .osm.pbf with libosmium (traffic_twin.buildings), clips them to
the pinned boundary, accounts for every dropped object, and writes GeoParquet
plus a manifest with PBF/boundary hashes and the PBF header timestamp.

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


def _pbf_header(pbf_path: Path) -> dict[str, Any]:
    """Provenance read from the PBF itself (never hard-coded)."""
    import osmium

    reader = osmium.io.Reader(str(pbf_path), osmium.osm.osm_entity_bits.NOTHING)
    try:
        header = reader.header()
        return {
            "osmosis_replication_timestamp": header.get("osmosis_replication_timestamp") or None,
            "osmosis_replication_sequence_number": header.get("osmosis_replication_sequence_number") or None,
            "generator": header.get("generator") or None,
        }
    finally:
        reader.close()


def _manifest_matches(manifest_path: Path, boundary_sha: str, pbf_sha: str) -> bool:
    """True only if an existing real bake used exactly this boundary and PBF."""
    if not manifest_path.is_file():
        return False
    try:
        previous = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        previous.get("source") == "osm"
        and previous.get("boundary_sha256") == boundary_sha
        and previous.get("pbf_sha256") == pbf_sha
        and previous.get("extractor") == EXTRACTOR_ID
    )


EXTRACTOR_ID = "traffic_twin.buildings.extract_buildings/v1 (libosmium areas, S4)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Pinned study boundary GeoJSON (EPSG:4326)")
    parser.add_argument("--pbf", required=True, help="Path to the Geofabrik Nepal OSM PBF")
    parser.add_argument("--output-dir", required=True, help="Output directory for buildings")
    parser.add_argument("--allow-synthetic", action="store_true",
                        help="Allow a labelled synthetic fallback when the PBF is missing (off by default)")
    parser.add_argument("--force", action="store_true", help="Re-extract even if a matching bake exists")
    args = parser.parse_args(argv)

    boundary_path = Path(args.boundary)
    pbf_path = Path(args.pbf)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "buildings_manifest.json"

    gdf_boundary = gpd.read_file(boundary_path)
    if gdf_boundary.crs is None:
        gdf_boundary.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf_boundary.to_crs(epsg=4326).geometry.union_all()
    boundary_sha = _sha256_file(boundary_path)
    print(f"Boundary: {boundary_path} (sha256 {boundary_sha})")

    if not pbf_path.is_file():
        if not args.allow_synthetic:
            raise RuntimeError(f"PBF not found at {pbf_path} and --allow-synthetic not set")
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        buildings_gdf = _create_synthetic_buildings(boundary_geom, transform(project, boundary_geom))
        parquet_path = output_dir / "buildings_synthetic.parquet"
        buildings_gdf.to_parquet(parquet_path, compression="zstd")
        manifest = {
            "stage": "bake_buildings_real", "source": "synthetic-placeholder",
            "note": "SYNTHETIC buildings - PBF missing; --allow-synthetic was set. Not observed data.",
            "boundary": boundary_path.as_posix(), "boundary_sha256": boundary_sha,
            "outputs": {"parquet": {"path": parquet_path.as_posix(), "sha256": _sha256_file(parquet_path),
                                    "size_bytes": parquet_path.stat().st_size}},
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        (output_dir / "buildings_synthetic_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"SYNTHETIC buildings written: {parquet_path}")
        return 0

    pbf_sha = _sha256_file(pbf_path)
    print(f"PBF: {pbf_path} ({pbf_path.stat().st_size / 1e6:.1f} MB, sha256 {pbf_sha})")
    if not args.force and _manifest_matches(manifest_path, boundary_sha, pbf_sha):
        print(f"Up to date: {manifest_path} matches boundary, PBF and extractor; use --force to rebuild.")
        return 0

    from traffic_twin.buildings import KEPT_TAGS, extract_buildings  # noqa: E402  (after PROJ isolation)

    started = datetime.now(timezone.utc)
    records, extraction = extract_buildings(pbf_path, boundary_geom, progress=lambda msg: print(msg, flush=True))
    stats_dict = extraction.as_dict()
    print(f"Extraction: {json.dumps(stats_dict)}")
    if not records:
        raise RuntimeError("No buildings intersect the boundary; refusing to write an empty real bake")

    buildings_gdf = gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326").to_crs(epsg=32645)
    for key in KEPT_TAGS:  # stable schema even when no kept building carries a tag
        column = key.replace(":", "_")
        if column not in buildings_gdf.columns:
            buildings_gdf[column] = None
    buildings_gdf, coverage = _add_height_attributes(buildings_gdf)
    buildings_gdf = buildings_gdf.sort_values(["osm_type", "osm_id"], kind="stable").reset_index(drop=True)

    parquet_path = output_dir / "buildings.parquet"
    buildings_gdf.to_parquet(parquet_path, compression="zstd")

    area = buildings_gdf["area_m2"]
    manifest = {
        "stage": "bake_buildings_real",
        "source": "osm",
        "data_kind": "observed (OpenStreetMap contributors; ODbL)",
        "extractor": EXTRACTOR_ID,
        "note": "OSM building areas (closed ways + multipolygon relations) clipped to the pinned boundary",
        "pbf": pbf_path.as_posix(),
        "pbf_sha256": pbf_sha,
        "pbf_size_bytes": pbf_path.stat().st_size,
        "pbf_header": _pbf_header(pbf_path),
        "boundary": boundary_path.as_posix(),
        "boundary_sha256": boundary_sha,
        "output_crs": "EPSG:32645",
        "outputs": {
            "parquet": {
                "path": parquet_path.as_posix(),
                "sha256": _sha256_file(parquet_path),
                "size_bytes": parquet_path.stat().st_size,
            },
        },
        "extraction": stats_dict,
        "stats": {
            "count": int(len(buildings_gdf)),
            "from_ways": int((buildings_gdf["osm_type"] == "way").sum()),
            "from_relations": int((buildings_gdf["osm_type"] == "relation").sum()),
            "footprint_m2_sum": float(area.sum()),
            "footprint_m2_mean": float(area.mean()),
            "footprint_m2_median": float(area.median()),
            "footprint_m2_p95": float(area.quantile(0.95)),
            "building_types_top20": buildings_gdf["building"].value_counts().head(20).to_dict(),
            "height_coverage": coverage,
        },
        "heights_note": "Only height_source == 'osm_height' is observed; levels_x3/class_default/global_default are estimates.",
        "git_revision": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Buildings: {len(buildings_gdf)} -> {parquet_path}")
    print(f"Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
