#!/usr/bin/env python3
"""M13R: Real DEM baker for Kathmandu Valley AOI (category B derived data).

Downloads GLO-30 (Copernicus DEM 30m) tiles from AWS/Planetary Computer,
mosaics and clips to AOI boundary, writes Cloud-Optimized GeoTIFF (COG) with LZW.

Re-runnable command (directive §5a):
  .venv python scripts/bake_dem_real.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --output-dir data/derived/terrain_imagery_buildings/dem

GLO-30 is a surface model (includes buildings/vegetation), not bare earth.
Vertical datum: EGM2008. Check for raised/floating buildings; never
silently alter the source DEM.

--allow-synthetic flag (off by default) writes synthetic output to
separate paths for explicit fallback only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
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
import rasterio
from rasterio.mask import mask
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


def _get_glo30_tile_urls(bounds_4326: tuple[float, float, float, float]) -> list[str]:
    """Get GLO-30 tile URLs covering the bounding box.
    
    GLO-30 tiles are 1x1 degree, named like Copernicus_DSM_COG_10_N27_00_E085_00_DEM.tif
    Available via Planetary Computer STAC API with signed URLs.
    AWS URL pattern: https://copernicus-dem-30m.s3.amazonaws.com/{tile_name}/{tile_name}
    """
    minx, miny, maxx, maxy = bounds_4326
    
    # Calculate tile indices (1-degree tiles)
    min_lon_tile = int(np.floor(minx))
    max_lon_tile = int(np.floor(maxx))
    min_lat_tile = int(np.floor(miny))
    max_lat_tile = int(np.floor(maxy))
    
    urls = []
    for lat_tile in range(min_lat_tile, max_lat_tile + 1):
        for lon_tile in range(min_lon_tile, max_lon_tile + 1):
            # Format: Copernicus_DSM_COG_10_N{lat:02d}_00_E{lon:03d}_00_DEM.tif
            lat_str = f"N{lat_tile:02d}_00" if lat_tile >= 0 else f"S{abs(lat_tile):02d}_00"
            lon_str = f"E{lon_tile:03d}_00" if lon_tile >= 0 else f"W{abs(lon_tile):03d}_00"
            tile_name = f"Copernicus_DSM_COG_10_{lat_str}_{lon_str}_DEM.tif"
            # AWS public URL pattern (corrected: tile_name appears as folder and file)
            url = f"https://copernicus-dem-30m.s3.amazonaws.com/{tile_name.replace('.tif', '')}/{tile_name}"
            urls.append(url)
    
    return urls


def _download_glo30_tiles(
    bounds_4326: tuple[float, float, float, float],
    temp_dir: Path,
    max_bytes: int = 3_000_000_000,
) -> list[Path]:
    """Download GLO-30 tiles covering the AOI using windowed COG reads.
    
    Uses rasterio's windowed reading to download only the needed portions.
    Prints estimated bytes before downloading.
    Tries AWS direct URLs first, falls back to Planetary Computer STAC API.
    """
    import requests
    from tqdm import tqdm
    
    urls = _get_glo30_tile_urls(bounds_4326)
    print(f"GLO-30 tiles needed: {len(urls)}")
    for url in urls:
        print(f"  {url}")
    
    # Estimate download size by checking Content-Length headers
    total_estimated = 0
    for url in urls:
        try:
            resp = requests.head(url, timeout=30)
            if resp.status_code == 200:
                size = int(resp.headers.get('Content-Length', 0))
                total_estimated += size
                print(f"  {url}: {size/1e6:.1f} MB")
            else:
                print(f"  {url}: HEAD failed ({resp.status_code})")
        except Exception as e:
            print(f"  {url}: HEAD error: {e}")
    
    print(f"Estimated total download: {total_estimated/1e6:.1f} MB")
    if total_estimated > max_bytes:
        raise RuntimeError(f"Estimated download {total_estimated/1e9:.2f} GB exceeds {max_bytes/1e9:.1f} GB cap")
    
    downloaded = []
    for url in urls:
        tile_name = url.split('/')[-1]
        local_path = temp_dir / tile_name
        
        try:
            resp = requests.get(url, stream=True, timeout=300)
            if resp.status_code == 404:
                # Try Planetary Computer STAC API for signed URL
                print(f"  AWS URL returned 404, trying Planetary Computer...")
                pc_url = _get_glo30_pc_signed_url(tile_name)
                if pc_url:
                    resp = requests.get(pc_url, stream=True, timeout=300)
            resp.raise_for_status()
            local_path.parent.mkdir(parents=True, exist_ok=True)
            with local_path.open('wb') as f:
                for chunk in resp.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
            downloaded.append(local_path)
            print(f"Downloaded: {tile_name} ({local_path.stat().st_size/1e6:.1f} MB)")
        except Exception as e:
            print(f"Failed to download {tile_name}: {e}")
            raise
    
    return downloaded


def _get_glo30_pc_signed_url(tile_name: str) -> str | None:
    """Get signed URL for GLO-30 tile from Planetary Computer STAC API."""
    try:
        import planetary_computer
        from pystac_client import Client
        
        catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
        # Search for the specific tile in the Copernicus DEM 30m collection
        search = catalog.search(
            collections=["copernicus-dem-30m"],
            query={"tile_id": {"eq": tile_name.replace(".tif", "")}},
            max_items=1,
        )
        items = list(search.items())
        if items:
            item = items[0]
            assets = item.get("assets", {})
            # Try common asset keys
            for key in ["data", "dem", "cog", "image"]:
                if key in assets:
                    href = assets[key].get("href")
                    if href:
                        return planetary_computer.sign(href)
            # If no standard key, try first asset
            for asset in assets.values():
                href = asset.get("href")
                if href:
                    return planetary_computer.sign(href)
    except Exception as e:
        print(f"  Planetary Computer search failed: {e}")
    return None


def _mosaic_and_clip_dem(
    tile_paths: list[Path],
    boundary_geom,
    boundary_utm,
    output_path: Path,
    target_crs: str = "EPSG:32645",
    resolution: float = 30.0,
) -> dict[str, Any]:
    """Mosaic GLO-30 tiles and clip to boundary."""
    
    # First, reproject boundary to 4326 for tile intersection
    to_4326 = pyproj.Transformer.from_crs("EPSG:32645", "EPSG:4326", always_xy=True).transform
    boundary_4326 = transform(to_4326, boundary_utm)
    
    # Open all tiles and mosaic
    src_datasets = [rasterio.open(p) for p in tile_paths]
    
    try:
        # Calculate output bounds in target CRS
        minx, miny, maxx, maxy = boundary_utm.bounds
        width = int(np.ceil((maxx - minx) / resolution))
        height = int(np.ceil((maxy - miny) / resolution))
        transform_utm = rasterio.transform.from_bounds(minx, miny, maxx, maxy, width, height)
        
        # Create output profile
        profile = {
            "driver": "GTiff",
            "dtype": "float32",
            "nodata": -32768,
            "width": width,
            "height": height,
            "count": 1,
            "crs": target_crs,
            "transform": transform_utm,
            "compress": "lzw",
            "tiled": True,
            "blockxsize": 256,
            "blockysize": 256,
        }
        
        # Mosaic using rasterio.merge
        from rasterio.merge import merge
        mosaic, mosaic_transform = merge(src_datasets, bounds=(minx, miny, maxx, maxy), res=resolution)
        
        # Write mosaic to temp file - mosaic is (bands, height, width), take first band
        mosaic_path = output_path.with_suffix('.mosaic.tif')
        with rasterio.open(mosaic_path, 'w', **profile) as dst:
            dst.write(mosaic[0].astype(np.float32), 1)
        
        # Clip to exact boundary
        with rasterio.open(mosaic_path) as src:
            out_image, out_transform = mask(
                src, [mapping(boundary_utm)], crop=True, nodata=src.nodata
            )
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "COG",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform,
                "compress": "lzw",
                "tiled": True,
                "blockxsize": 256,
                "blockysize": 256,
            })
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(output_path, 'w', **out_meta) as dst:
            dst.write(out_image)
        
        # Clean up mosaic temp file
        mosaic_path.unlink(missing_ok=True)
        
        with rasterio.open(output_path) as src:
            return {
                "path": str(output_path),
                "crs": str(src.crs),
                "bounds": list(src.bounds),
                "width": src.width,
                "height": src.height,
                "dtype": str(src.dtypes[0]),
                "nodata": src.nodata,
                "sha256": _sha256_file(output_path),
                "size_bytes": output_path.stat().st_size,
            }
    finally:
        for ds in src_datasets:
            ds.close()


def _create_synthetic_dem(
    boundary_utm,
    output_dir: Path,
    resolution: float = 30.0,
) -> dict[str, Any]:
    """Create synthetic DEM as fallback (explicitly labeled)."""
    minx, miny, maxx, maxy = boundary_utm.bounds
    width = int(np.ceil((maxx - minx) / resolution))
    height = int(np.ceil((maxy - miny) / resolution))
    transform_utm = rasterio.transform.from_bounds(minx, miny, maxx, maxy, width, height)
    
    np.random.seed(42)
    x = np.linspace(minx, maxx, width)
    y = np.linspace(miny, maxy, height)
    X, Y = np.meshgrid(x, y)
    base_elev = 1300.0
    hills = 200 * np.sin((X - minx) / 5000) * np.cos((Y - miny) / 5000)
    noise = 50 * np.random.randn(height, width)
    elevation = base_elev + hills + noise
    elevation = np.maximum(elevation, 1200)
    
    profile = {
        "driver": "COG",
        "dtype": "float32",
        "nodata": -32768,
        "width": width,
        "height": height,
        "count": 1,
        "crs": "EPSG:32645",
        "transform": transform_utm,
        "compress": "lzw",
    }
    
    output_path = output_dir / "dem_utm_synthetic.tif"
    output_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, 'w', **profile) as dst:
        dst.write(elevation.astype(np.float32), 1)
    
    with rasterio.open(output_path) as src:
        return {
            "path": str(output_path),
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "sha256": _sha256_file(output_path),
            "size_bytes": output_path.stat().st_size,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--output-dir", required=True, help="Output directory for DEM")
    parser.add_argument("--resolution", type=float, default=30.0, help="Resolution in meters")
    parser.add_argument("--allow-synthetic", action="store_true", help="Allow synthetic fallback")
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
    print(f"Resolution: {args.resolution}m")
    print(f"Source: GLO-30 (Copernicus DEM 30m) - surface model, EGM2008 datum")
    print(f"Allow synthetic: {args.allow_synthetic}")

    # Check if real DEM already exists
    dem_real_path = output_dir / "dem_utm.tif"
    dem_synthetic_path = output_dir / "dem_utm_synthetic.tif"
    
    if dem_real_path.is_file() and not args.force:
        print(f"Real DEM already exists: {dem_real_path}")
        with rasterio.open(dem_real_path) as src:
            metadata = {
                "path": str(dem_real_path),
                "crs": str(src.crs),
                "bounds": list(src.bounds),
                "width": src.width,
                "height": src.height,
                "dtype": str(src.dtypes[0]),
                "nodata": src.nodata,
                "sha256": _sha256_file(dem_real_path),
                "size_bytes": dem_real_path.stat().st_size,
            }
        source = "glo30"
        note = "GLO-30 Copernicus DEM 30m (surface model, EGM2008 datum)"
    else:
        # Try to download real GLO-30 data
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                temp_dir = Path(tmpdir)
                tile_paths = _download_glo30_tiles(bounds_4326, temp_dir)
                metadata = _mosaic_and_clip_dem(
                    tile_paths, boundary_geom, boundary_utm, dem_real_path, 
                    resolution=args.resolution
                )
            source = "glo30"
            note = "GLO-30 Copernicus DEM 30m (surface model, EGM2008 datum)"
            print(f"Real DEM ready: {metadata['path']} ({metadata['size_bytes']} bytes)")
        except Exception as e:
            print(f"Failed to download real DEM: {e}")
            if args.allow_synthetic:
                print("Falling back to synthetic DEM (explicitly allowed)...")
                metadata = _create_synthetic_dem(boundary_utm, output_dir, args.resolution)
                # Move to synthetic path
                shutil.move(metadata['path'], dem_synthetic_path)
                metadata['path'] = str(dem_synthetic_path)
                source = "synthetic-placeholder"
                note = "SYNTHETIC DEM - GLO-30 download failed, synthetic fallback enabled via --allow-synthetic"
                print(f"Synthetic DEM ready: {metadata['path']} ({metadata['size_bytes']} bytes)")
            else:
                raise RuntimeError(f"GLO-30 download failed and --allow-synthetic not set: {e}")

    # Write manifest
    manifest = {
        "stage": "bake_dem_real",
        "source": source,
        "note": note,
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
    print(f"Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())