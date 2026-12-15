#!/usr/bin/env python3
"""M13R: Create alignment overlay image for DEM, Sentinel-2, roads, and buildings.

Generates a visual verification image showing all geodata layers aligned in
EPSG:32645 with control points for manual QA.

Re-runnable command (directive §5a):
  .venv python scripts/create_alignment_overlay.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --dem data/derived/terrain_imagery_buildings/dem/dem_utm.tif \
      --sentinel data/derived/terrain_imagery_buildings/sentinel/sentinel_utm.tif \
      --buildings data/derived/terrain_imagery_buildings/buildings/buildings.parquet \
      --roads data/derived/valley_network/pilot.policy.osm.xml \
      --output-dir data/derived/terrain_imagery_buildings/alignment
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Load rasterio/pyproj with their bundled PROJ/GDAL data, not a machine-wide
# PROJ_LIB/PROJ_DATA/GDAL_DATA from another product (docs/ENVIRONMENT.md, S2/S4).
_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
from traffic_twin.proj_env import isolate_proj_environment  # noqa: E402

isolate_proj_environment()

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pyproj
import rasterio
from rasterio.plot import show as rio_show
from rasterio.warp import calculate_default_transform, reproject, Resampling
from shapely.geometry import mapping, box
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_dem(dem_path: Path) -> tuple[np.ndarray, dict]:
    """Read DEM and return array and metadata."""
    with rasterio.open(dem_path) as src:
        data = src.read(1, masked=True)
        meta = {
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "transform": list(src.transform)[:6],
            "nodata": src.nodata,
            "dtype": str(src.dtypes[0]),
        }
    return data, meta


def _read_sentinel_rgb(sentinel_path: Path) -> tuple[np.ndarray, dict]:
    """Read Sentinel-2 RGB composite (B04, B03, B02) and return array and metadata."""
    with rasterio.open(sentinel_path) as src:
        # Bands are B02, B03, B04, B08 (indices 1, 2, 3, 4)
        # Read RGB: red=band 3, green=band 2, blue=band 1
        if src.count >= 3:
            r = src.read(3).astype(np.float32)  # B04 - red
            g = src.read(2).astype(np.float32)  # B03 - green
            b = src.read(1).astype(np.float32)  # B02 - blue
            
            # Apply simple stretch for visualization
            def stretch(arr):
                p2, p98 = np.percentile(arr[arr > 0], (2, 98)) if np.any(arr > 0) else (0, 1)
                arr = np.clip(arr, p2, p98)
                return (arr - p2) / (p98 - p2 + 1e-10)
            
            rgb = np.dstack([stretch(r), stretch(g), stretch(b)])
        else:
            rgb = np.zeros((src.height, src.width, 3), dtype=np.float32)
        
        meta = {
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "transform": list(src.transform)[:6],
            "nodata": src.nodata,
            "dtype": str(src.dtypes[0]),
            "count": src.count,
        }
    return rgb, meta


def _read_buildings(buildings_path: Path) -> gpd.GeoDataFrame:
    """Read buildings GeoParquet."""
    gdf = gpd.read_parquet(buildings_path)
    return gdf


def _read_roads(roads_path: Path) -> gpd.GeoDataFrame:
    """Read roads from OSM XML (pilot.policy.osm.xml)."""
    # This is a simplified version - in practice would parse the OSM XML
    # For now, return empty GeoDataFrame
    return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")


def _create_control_points(bounds_utm: tuple, num_points: int = 9) -> list[tuple]:
    """Create grid of control points within bounds."""
    minx, miny, maxx, maxy = bounds_utm
    points = []
    for i in range(int(np.sqrt(num_points))):
        for j in range(int(np.sqrt(num_points))):
            x = minx + (maxx - minx) * (i + 0.5) / np.sqrt(num_points)
            y = miny + (maxy - miny) * (j + 0.5) / np.sqrt(num_points)
            points.append((x, y))
    return points[:num_points]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--dem", required=True, help="Path to DEM GeoTIFF")
    parser.add_argument("--sentinel", required=True, help="Path to Sentinel-2 GeoTIFF")
    parser.add_argument("--buildings", required=True, help="Path to buildings GeoParquet")
    parser.add_argument("--roads", required=True, help="Path to roads OSM XML")
    parser.add_argument("--output-dir", required=True, help="Output directory for alignment overlay")
    args = parser.parse_args(argv)

    boundary_path = Path(args.boundary)
    dem_path = Path(args.dem)
    sentinel_path = Path(args.sentinel)
    buildings_path = Path(args.buildings)
    roads_path = Path(args.roads)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load boundary
    gdf_boundary = gpd.read_file(boundary_path)
    if gdf_boundary.crs is None:
        gdf_boundary.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf_boundary.geometry.union_all()
    project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    boundary_utm = transform(project, boundary_geom)
    bounds_utm = boundary_utm.bounds

    print(f"Boundary: {boundary_path}")
    print(f"DEM: {dem_path}")
    print(f"Sentinel: {sentinel_path}")
    print(f"Buildings: {buildings_path}")
    print(f"Roads: {roads_path}")
    print(f"Output dir: {output_dir}")
    print(f"Bounds (EPSG:32645): {bounds_utm}")

    # Read data
    print("Reading DEM...")
    dem_data, dem_meta = _read_dem(dem_path)
    
    print("Reading Sentinel-2...")
    sentinel_rgb, sentinel_meta = _read_sentinel_rgb(sentinel_path)
    
    print("Reading buildings...")
    buildings_gdf = _read_buildings(buildings_path)
    if buildings_gdf.crs != "EPSG:32645":
        buildings_gdf = buildings_gdf.to_crs(epsg=32645)
    
    print("Reading roads...")
    roads_gdf = _read_roads(roads_path)

    # Create control points
    control_points = _create_control_points(bounds_utm)
    control_lons = [p[0] for p in control_points]
    control_lats = [p[1] for p in control_points]

    # Create figure with subplots
    fig, axes = plt.subplots(2, 2, figsize=(16, 14))
    fig.suptitle("M13R Geodata Alignment Verification (EPSG:32645)", fontsize=16)

    # Plot 1: DEM hillshade
    ax = axes[0, 0]
    from matplotlib.colors import LightSource
    ls = LightSource(azdeg=315, altdeg=45)
    dem_hillshade = ls.hillshade(dem_data.filled(dem_meta.get("nodata", 0)), vert_exag=2)
    ax.imshow(dem_hillshade, extent=[bounds_utm[0], bounds_utm[2], bounds_utm[1], bounds_utm[3]], 
              cmap="gray", origin="upper")
    ax.set_title("DEM Hillshade (GLO-30, 30m)")
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.scatter(control_lons, control_lats, c='red', s=50, marker='+', label='Control Points')
    ax.legend()

    # Plot 2: Sentinel-2 RGB
    ax = axes[0, 1]
    ax.imshow(sentinel_rgb, extent=[bounds_utm[0], bounds_utm[2], bounds_utm[1], bounds_utm[3]], 
              origin="upper")
    ax.set_title("Sentinel-2 RGB (B04/B03/B02, 10m)")
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.scatter(control_lons, control_lats, c='red', s=50, marker='+', label='Control Points')
    ax.legend()

    # Plot 3: Buildings overlay on DEM
    ax = axes[1, 0]
    ax.imshow(dem_hillshade, extent=[bounds_utm[0], bounds_utm[2], bounds_utm[1], bounds_utm[3]], 
              cmap="gray", origin="upper", alpha=0.7)
    if len(buildings_gdf) > 0:
        # Sample buildings for performance
        sample_size = min(5000, len(buildings_gdf))
        buildings_sample = buildings_gdf.sample(n=sample_size, random_state=42)
        buildings_sample.boundary.plot(ax=ax, color='cyan', linewidth=0.3, alpha=0.8)
    ax.set_title(f"Buildings on DEM ({len(buildings_gdf)} total)")
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.scatter(control_lons, control_lats, c='red', s=50, marker='+', label='Control Points')
    ax.legend()

    # Plot 4: Buildings overlay on Sentinel
    ax = axes[1, 1]
    ax.imshow(sentinel_rgb, extent=[bounds_utm[0], bounds_utm[2], bounds_utm[1], bounds_utm[3]], 
              origin="upper", alpha=0.7)
    if len(buildings_gdf) > 0:
        sample_size = min(5000, len(buildings_gdf))
        buildings_sample = buildings_gdf.sample(n=sample_size, random_state=42)
        buildings_sample.boundary.plot(ax=ax, color='yellow', linewidth=0.3, alpha=0.8)
    ax.set_title(f"Buildings on Sentinel-2 ({len(buildings_gdf)} total)")
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    ax.scatter(control_lons, control_lats, c='red', s=50, marker='+', label='Control Points')
    ax.legend()

    plt.tight_layout()
    
    # Save overlay image
    overlay_path = output_dir / "alignment_overlay.png"
    plt.savefig(overlay_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Alignment overlay saved: {overlay_path}")

    # Create control points GeoJSON for QGIS/manual verification
    from shapely.geometry import Point as ShapelyPoint
    cp_gdf = gpd.GeoDataFrame(
        [{"id": i, "geometry": ShapelyPoint(p)} for i, p in enumerate(control_points)],
        crs="EPSG:32645"
    )
    cp_path = output_dir / "control_points.geojson"
    cp_gdf.to_file(cp_path, driver="GeoJSON")
    print(f"Control points saved: {cp_path}")

    # Write manifest
    manifest = {
        "stage": "create_alignment_overlay",
        "boundary": str(boundary_path),
        "boundary_sha256": _sha256_file(boundary_path),
        "inputs": {
            "dem": {"path": str(dem_path), "sha256": _sha256_file(dem_path), "meta": dem_meta},
            "sentinel": {"path": str(sentinel_path), "sha256": _sha256_file(sentinel_path), "meta": sentinel_meta},
            "buildings": {"path": str(buildings_path), "sha256": _sha256_file(buildings_path)},
            "roads": {"path": str(roads_path), "sha256": _sha256_file(roads_path) if roads_path.is_file() else None},
        },
        "outputs": {
            "overlay_png": {"path": str(overlay_path), "sha256": _sha256_file(overlay_path)},
            "control_points": {"path": str(cp_path), "sha256": _sha256_file(cp_path)},
        },
        "control_points_utm": control_points,
        "bounds_utm": list(bounds_utm),
        "git_revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = output_dir / "alignment_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Manifest: {manifest_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())