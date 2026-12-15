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
import rasterio
from rasterio.mask import mask
from rasterio.warp import calculate_default_transform, reproject, Resampling
import shapely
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


GLO30_LICENCE_URL = "https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf"
GLO30_NOTICE = (
    "produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved"
)
MIN_VALID_FRACTION = 0.99


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Pinned study boundary GeoJSON (EPSG:4326)")
    parser.add_argument("--output-dir", required=True, help="Output directory for the DEM")
    parser.add_argument("--resolution", type=float, default=30.0, help="Grid resolution in metres (EPSG:32645)")
    parser.add_argument("--tiles", nargs="*", default=None,
                        help="Local GLO-30 tile files to use instead of the public AWS COGs")
    parser.add_argument("--allow-synthetic", action="store_true",
                        help="Allow a labelled synthetic fallback if no real tiles can be read (off by default)")
    args = parser.parse_args(argv)

    from traffic_twin.rasters import StudyGrid, mask_outside, valid_stats, warp_sources, write_cog  # noqa: E402

    boundary_path = Path(args.boundary)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file(boundary_path)
    if gdf.crs is None:
        gdf.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf.to_crs(epsg=4326).geometry.union_all()
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)
    boundary_utm = shapely.transform(boundary_geom, to_utm.transform, interleaved=False)
    boundary_sha = _sha256_file(boundary_path)
    grid = StudyGrid.from_boundary(boundary_utm, args.resolution)
    print(f"Boundary: {boundary_path} (sha256 {boundary_sha})")
    print(f"Grid: {grid.width} x {grid.height} cells at {grid.resolution} m, EPSG:32645, bounds {grid.bounds}")

    if args.tiles:
        sources = [str(Path(tile)) for tile in args.tiles]
    else:
        sources = ["/vsicurl/" + url for url in _get_glo30_tile_urls(tuple(boundary_geom.bounds))]
    print("Sources:")
    for source in sources:
        print(f"  {source}")

    started = datetime.now(timezone.utc)
    try:
        dem = warp_sources(sources, grid, resampling=Resampling.bilinear)
    except Exception as exc:
        if not args.allow_synthetic:
            raise RuntimeError(f"could not read GLO-30 tiles ({exc}); --allow-synthetic not set") from exc
        print(f"[warn] GLO-30 unreadable ({exc}); writing LABELLED synthetic DEM")
        info = _create_synthetic_dem(boundary_utm, output_dir, resolution=args.resolution)
        (output_dir / "dem_synthetic_manifest.json").write_text(json.dumps({
            "stage": "bake_dem_real", "source": "synthetic-placeholder",
            "note": "SYNTHETIC DEM - GLO-30 unreadable; not observed data", "output": info,
            "completed_at_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n", encoding="utf-8")
        return 0

    inside = mask_outside(np.ones((grid.height, grid.width), dtype="float32"), grid, boundary_utm)
    cells_inside = int(np.count_nonzero(~np.isnan(inside)))
    dem = mask_outside(dem, grid, boundary_utm)
    stats = valid_stats(dem)
    valid_fraction = stats.get("valid_cells", 0) / cells_inside if cells_inside else 0.0
    stats["cells_inside_boundary"] = cells_inside
    stats["valid_fraction_inside_boundary"] = round(valid_fraction, 6)
    print(f"Elevation stats (m, EGM2008): {json.dumps(stats)}")
    if valid_fraction < MIN_VALID_FRACTION:
        raise RuntimeError(
            f"only {valid_fraction:.2%} of cells inside the boundary have elevation; refusing to write"
        )

    dem_path = output_dir / "dem_utm.tif"
    write_cog(dem_path, dem.astype("float32"), grid, nodata=float("nan"),
              descriptions=["elevation_m_EGM2008"],
              tags={"source": "Copernicus DEM GLO-30 (DSM)", "vertical_datum": "EGM2008 (EPSG:3855)",
                    "notice": GLO30_NOTICE})
    with rasterio.open(dem_path) as written:
        output_info = {
            "path": dem_path.as_posix(), "crs": str(written.crs), "bounds": list(written.bounds),
            "width": written.width, "height": written.height, "dtype": written.dtypes[0],
            "nodata": "nan", "resolution_m": grid.resolution,
            "sha256": _sha256_file(dem_path), "size_bytes": dem_path.stat().st_size,
        }

    manifest = {
        "stage": "bake_dem_real",
        "source": "glo30",
        "data_kind": "observed (Copernicus DEM GLO-30, digital SURFACE model)",
        "method": "WarpedVRT bilinear resampling of GLO-30 onto a snapped EPSG:32645 grid; cells with centres "
                  "outside the boundary set to NaN (traffic_twin.rasters, S4)",
        "vertical_datum": "EGM2008 orthometric height, EPSG:3855",
        "surface_model_caveat": "DSM: includes buildings and vegetation; not bare-earth terrain",
        "licence_url": GLO30_LICENCE_URL,
        "required_notice": GLO30_NOTICE,
        "sources": sources,
        "boundary": boundary_path.as_posix(),
        "boundary_sha256": boundary_sha,
        "resolution_m": grid.resolution,
        "output_crs": "EPSG:32645",
        "output": output_info,
        "elevation_stats_m": stats,
        "git_revision": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "dem_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"DEM: {dem_path} ({output_info['size_bytes']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
