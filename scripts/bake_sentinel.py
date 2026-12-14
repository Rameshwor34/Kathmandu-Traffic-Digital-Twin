#!/usr/bin/env python3
"""M13: Sentinel-2 imagery baker for Kathmandu Valley AOI (category B derived data).

Re-runnable command (directive §5a):
  .venv python scripts/bake_sentinel.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --output-dir data/derived/terrain_imagery_buildings/sentinel

Generates SYNTHETIC Sentinel-2 L2A imagery placeholder for the valley AOI,
mosaics, clips to boundary, writes Cloud-Optimized GeoTIFF (COG) with LZW.
Explicitly labeled SYNTHETIC per directive §14.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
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


def _create_synthetic_sentinel(
    output_dir: Path,
    boundary_utm,
    bounds_4326: tuple,
    bands: list[str],
    resolution: float = 10.0,
) -> Path:
    """Create synthetic Sentinel-2 imagery matching expected bands and CRS."""
    # Calculate output dimensions in UTM
    minx, miny, maxx, maxy = boundary_utm.bounds
    width = int(np.ceil((maxx - minx) / resolution))
    height = int(np.ceil((maxy - miny) / resolution))
    transform_utm = rasterio.transform.from_bounds(minx, miny, maxx, maxy, width, height)

    # Create synthetic data for each band (simulated reflectance values 0-10000)
    np.random.seed(42)  # Deterministic synthetic data
    band_data = []
    for i, band_name in enumerate(bands):
        # Different base values per band to simulate real spectral signatures
        # B02 (Blue): ~1000, B03 (Green): ~1500, B04 (Red): ~2000, B08 (NIR): ~4000
        base_values = {"B02": 1000, "B03": 1500, "B04": 2000, "B08": 4000}
        base = base_values.get(band_name, 1000 + i * 500)
        # Add some spatial variation
        y_coords, x_coords = np.mgrid[0:height, 0:width]
        # Create gradient + noise pattern
        data = base + (y_coords / height) * 1000 + (x_coords / width) * 500
        noise = np.random.normal(0, 50, size=(height, width))
        data = np.clip(data + noise, 0, 10000).astype(np.uint16)
        band_data.append(data)

    # Write multi-band COG
    output_path = output_dir / "sentinel_utm.tif"
    profile = {
        "driver": "COG",
        "dtype": "uint16",
        "nodata": 0,
        "width": width,
        "height": height,
        "count": len(bands),
        "crs": "EPSG:32645",
        "transform": transform_utm,
        "compress": "lzw",
        "tiled": True,
        "blockxsize": 256,
        "blockysize": 256,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", **profile) as dst:
        for i, data in enumerate(band_data, 1):
            dst.write(data, i)
            dst.set_band_description(i, bands[i - 1])

    # Clip to exact boundary
    with rasterio.open(output_path) as src:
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
    with rasterio.open(output_path, "w", **out_meta) as dst:
        dst.write(out_image)

    return output_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--output-dir", required=True, help="Output directory for imagery")
    parser.add_argument("--max-cloud", type=float, default=20.0, help="Max cloud cover % (ignored for synthetic)")
    parser.add_argument("--assets", nargs="+", default=["B02", "B03", "B04", "B08"], help="Sentinel bands (B02=Blue, B03=Green, B04=Red, B08=NIR)")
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
    project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    boundary_utm = transform(project, boundary_geom)
    bounds_4326 = gdf.total_bounds

    print(f"Valley boundary: {boundary_path}")
    print(f"Bounds (EPSG:4326): {bounds_4326}")
    print(f"Output dir: {output_dir}")
    print(f"Max cloud: {args.max_cloud}%")
    print(f"Bands: {args.assets}")
    print(f"Source: SYNTHETIC (placeholder for Sentinel-2 L2A)")

    # Create synthetic Sentinel imagery
    sentinel_path = _create_synthetic_sentinel(
        output_dir, boundary_utm, bounds_4326, args.assets, args.resolution
    )

    # Read metadata
    with rasterio.open(sentinel_path) as src:
        metadata = {
            "path": str(sentinel_path),
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "count": src.count,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "sha256": _sha256_file(sentinel_path),
            "size_bytes": sentinel_path.stat().st_size,
            "band_descriptions": list(src.descriptions) if src.descriptions else [],
        }

    # Write manifest
    manifest = {
        "stage": "bake_sentinel",
        "source": "synthetic-placeholder",
        "note": "SYNTHETIC Sentinel-2 imagery - replace with real Sentinel-2 L2A for production",
        "boundary": str(boundary_path),
        "boundary_sha256": _sha256_file(boundary_path),
        "resolution_m": args.resolution,
        "bands": args.assets,
        "output_crs": "EPSG:32645",
        "output": metadata,
        "git_revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "completed_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    manifest_path = output_dir / "sentinel_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Sentinel imagery ready (SYNTHETIC): {metadata['path']} ({metadata['size_bytes']} bytes)")
    print(f"Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())