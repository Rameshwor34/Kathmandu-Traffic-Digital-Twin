#!/usr/bin/env python3
"""M13: DEM baker for Kathmandu Valley AOI (category B derived data).

Re-runnable command (directive §5a):
  .venv python scripts/bake_dem.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --output-dir data/derived/terrain_imagery_buildings/dem

Creates a synthetic DEM for the valley AOI (explicitly labeled SYNTHETIC).
For production, replace with real DEM download (SRTM/COPDEM/AWS Terrain Tiles).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
from rasterio.mask import mask
from rasterio.warp import calculate_default_transform, reproject, Resampling
from shapely.geometry import mapping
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


def _reproject_and_clip(
    src_path: Path,
    dst_path: Path,
    clip_geom,
    target_crs: str = "EPSG:32645",
) -> dict[str, Any]:
    """Reproject raster to target CRS and clip to geometry. Returns metadata."""
    with rasterio.open(src_path) as src:
        src_crs = src.crs
        transform, width, height = calculate_default_transform(
            src_crs, target_crs, src.width, src.height, *src.bounds
        )
        kwargs = src.meta.copy()
        kwargs.update(
            {
                "crs": target_crs,
                "transform": transform,
                "width": width,
                "height": height,
                "compress": "lzw",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
                "driver": "COG",
            }
        )
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(dst_path, "w", **kwargs) as dst:
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=rasterio.band(dst, i),
                    src_transform=src.transform,
                    src_crs=src_crs,
                    dst_transform=transform,
                    dst_crs=target_crs,
                    resampling=Resampling.bilinear,
                )
    # Clip to geometry
    with rasterio.open(dst_path) as src:
        out_image, out_transform = mask(
            src, [mapping(clip_geom)], crop=True, nodata=src.nodata or -32768
        )
        out_meta = src.meta.copy()
        out_meta.update(
            {
                "driver": "COG",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform,
                "compress": "lzw",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
            }
        )
    # Write clipped version to final path
    with rasterio.open(dst_path, "w", **out_meta) as dst:
        dst.write(out_image)
    with rasterio.open(dst_path) as src:
        return {
            "path": str(dst_path),
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "sha256": _sha256_file(dst_path),
            "size_bytes": dst_path.stat().st_size,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--output-dir", required=True, help="Output directory for DEM")
    parser.add_argument("--resolution", type=float, default=30.0, help="Resolution in meters")
    parser.add_argument("--force", action="store_true", help="Force re-generate")
    args = parser.parse_args(argv)

    boundary_path = Path(args.boundary)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load boundary
    gdf = gpd.read_file(boundary_path)
    if gdf.crs is None:
        gdf.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf.geometry.union_all()
    # Reproject to EPSG:32645 for clipping
    project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    boundary_utm = transform(project, boundary_geom)
    bounds_4326 = gdf.total_bounds  # minx, miny, maxx, maxy

    print(f"Valley boundary: {boundary_path}")
    print(f"Bounds (EPSG:4326): {bounds_4326}")
    print(f"Output dir: {output_dir}")
    print(f"Source: SYNTHETIC (placeholder for SRTM/COPDEM)")
    print(f"Resolution: {args.resolution}m")

    # Create synthetic DEM in UTM 45N (EPSG:32645)
    # Get bounds in UTM
    utm_bounds = boundary_utm.bounds
    minx, miny, maxx, maxy = utm_bounds
    width = int(np.ceil((maxx - minx) / args.resolution))
    height = int(np.ceil((maxy - miny) / args.resolution))
    
    # Create synthetic elevation: base 1300m + gentle hills
    np.random.seed(42)
    x = np.linspace(minx, maxx, width)
    y = np.linspace(miny, maxy, height)
    X, Y = np.meshgrid(x, y)
    # Base elevation ~1300m (Kathmandu valley floor)
    base_elev = 1300.0
    # Add synthetic hills
    hills = 200 * np.sin((X - minx) / 5000) * np.cos((Y - miny) / 5000)
    # Add some noise
    noise = 50 * np.random.randn(height, width)
    elevation = base_elev + hills + noise
    elevation = np.maximum(elevation, 1200)  # floor at 1200m

    # Write synthetic DEM in UTM directly (skip 4326 round-trip)
    transform_utm = rasterio.transform.from_bounds(minx, miny, maxx, maxy, width, height)
    profile = {
        "driver": "GTiff",
        "dtype": "float32",
        "nodata": -32768,
        "width": width,
        "height": height,
        "count": 1,
        "crs": "EPSG:32645",
        "transform": transform_utm,
        "compress": "lzw",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }
    dem_utm_path = output_dir / "dem_utm.tif"
    with rasterio.open(dem_utm_path, "w", **profile) as dst:
        dst.write(elevation.astype(np.float32), 1)

    # Clip to exact boundary - write to final path directly
    with rasterio.open(dem_utm_path) as src:
        out_image, out_transform = mask(
            src, [mapping(boundary_utm)], crop=True, nodata=src.nodata
        )
        out_meta = src.meta.copy()
        out_meta.update(
            {
                "driver": "COG",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform,
                "compress": "lzw",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
            }
        )
    # Write clipped version to final path
    with rasterio.open(dem_utm_path, "w", **out_meta) as dst:
        dst.write(out_image)

    # Also create a 4326 version for reference
    bounds_4326 = gdf.total_bounds
    minx_4326, miny_4326, maxx_4326, maxy_4326 = bounds_4326
    width_4326 = int(np.ceil((maxx_4326 - minx_4326) / (args.resolution / 111000)))
    height_4326 = int(np.ceil((maxy_4326 - miny_4326) / (args.resolution / 111000)))
    transform_4326 = rasterio.transform.from_bounds(minx_4326, miny_4326, maxx_4326, maxy_4326, width_4326, height_4326)
    profile_4326 = {
        "driver": "GTiff",
        "dtype": "float32",
        "nodata": -32768,
        "width": width_4326,
        "height": height_4326,
        "count": 1,
        "crs": "EPSG:4326",
        "transform": transform_4326,
        "compress": "lzw",
        "tiled": True,
    }
    dem_4326_path = output_dir / "dem_4326.tif"
    with rasterio.open(dem_4326_path, "w", **profile_4326) as dst:
        # Reproject from UTM to 4326
        with rasterio.open(dem_utm_path) as src:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=transform_utm,
                src_crs="EPSG:32645",
                dst_transform=transform_4326,
                dst_crs="EPSG:4326",
                resampling=Resampling.bilinear,
            )

    with rasterio.open(dem_utm_path) as src:
        metadata = {
            "path": str(dem_utm_path),
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "sha256": _sha256_file(dem_utm_path),
            "size_bytes": dem_utm_path.stat().st_size,
        }

    # Write manifest
    manifest = {
        "stage": "bake_dem",
        "source": "synthetic-placeholder",
        "note": "SYNTHETIC DEM - replace with real SRTM/COPDEM for production",
        "boundary": str(boundary_path),
        "boundary_sha256": _sha256_file(boundary_path),
        "resolution_m": args.resolution,
        "output_crs": "EPSG:32645",
        "output": metadata,
        "git_revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "completed_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    manifest_path = output_dir / "dem_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"DEM ready (SYNTHETIC): {metadata['path']} ({metadata['size_bytes']} bytes)")
    print(f"Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())