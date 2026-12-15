#!/usr/bin/env python3
"""S4: alignment overlay and measured co-registration of DEM, Sentinel-2 and OSM buildings.

Re-runnable command (PowerShell, repo root):
  .\\.venv\\Scripts\\python.exe scripts\\create_alignment_overlay.py `
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson `
      --dem data/derived/s4_geodata/dem/dem_utm.tif `
      --sentinel data/derived/s4_geodata/sentinel/sentinel_utm.tif `
      --scl data/derived/s4_geodata/sentinel/sentinel_scl_utm.tif `
      --buildings data/derived/s4_geodata/buildings/buildings.parquet `
      --output-dir data/derived/s4_geodata/alignment

Outputs
* ``alignment_overlay.png`` - hillshade, true colour, buildings on both.
* ``alignment.json`` - inputs with hashes, grid checks, and the measured
  vector-raster offset (traffic_twin.alignment.estimate_offset): the shift of
  the OSM building mask that maximises NDVI contrast against Sentinel-2.
  Cloud/shadow/no-data cells from the SCL band are excluded.

Why M13R timed out (> 600 s): it read the province-sized rasters of the
province-boundary bakes (Sentinel 26,227 x 16,299 x 4 bands, ~6.8 GB as
float32; DEM 8,743 x 5,433). The pinned valley grids are ~140x smaller.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Load rasterio/pyproj with their bundled PROJ/GDAL data, not a machine-wide
# PROJ_LIB/PROJ_DATA/GDAL_DATA from another product (docs/ENVIRONMENT.md, S2/S4).
_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
from traffic_twin.proj_env import isolate_proj_environment  # noqa: E402

isolate_proj_environment()

import geopandas as gpd  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import LightSource  # noqa: E402

from traffic_twin.alignment import estimate_offset, footprint_mask, ndvi  # noqa: E402
from traffic_twin.rasters import StudyGrid  # noqa: E402
from traffic_twin.sentinel import SCL_CLOUDY  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _grid_of(path: Path) -> StudyGrid:
    with rasterio.open(path) as src:
        return StudyGrid(str(src.crs), src.transform, src.width, src.height, float(src.res[0]))


def _stretch(band: np.ndarray, low: float = 2, high: float = 98) -> np.ndarray:
    finite = band[np.isfinite(band)]
    if finite.size == 0:
        return np.zeros_like(band)
    lo, hi = np.percentile(finite, [low, high])
    return np.clip((band - lo) / (hi - lo if hi > lo else 1.0), 0, 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--boundary", required=True)
    parser.add_argument("--dem", required=True)
    parser.add_argument("--sentinel", required=True, help="4-band reflectance (B02,B03,B04,B08)")
    parser.add_argument("--scl", required=True, help="Sentinel-2 SCL raster on the same grid")
    parser.add_argument("--buildings", required=True, help="Buildings GeoParquet (EPSG:32645)")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--max-shift-cells", type=int, default=3)
    args = parser.parse_args(argv)

    started = time.perf_counter()
    paths = {name: Path(getattr(args, name)) for name in ("boundary", "dem", "sentinel", "scl", "buildings")}
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    boundary = gpd.read_file(paths["boundary"]).to_crs(epsg=32645)
    buildings = gpd.read_parquet(paths["buildings"])
    if buildings.crs is None or buildings.crs.to_epsg() != 32645:
        buildings = buildings.to_crs(epsg=32645)

    grid = _grid_of(paths["sentinel"])
    scl_grid = _grid_of(paths["scl"])
    if (scl_grid.transform, scl_grid.width, scl_grid.height) != (grid.transform, grid.width, grid.height):
        raise RuntimeError("SCL and reflectance rasters are not on the same grid")
    with rasterio.open(paths["sentinel"]) as src:
        blue, green, red, nir = (src.read(i).astype("float32") for i in (1, 2, 3, 4))
    with rasterio.open(paths["scl"]) as src:
        scl = src.read(1)
    with rasterio.open(paths["dem"]) as src:
        dem = src.read(1).astype("float32")
        dem_grid = StudyGrid(str(src.crs), src.transform, src.width, src.height, float(src.res[0]))
        dem_extent = (src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top)

    index = ndvi(red, nir)
    excluded = ~np.isfinite(scl) | np.isin(scl, SCL_CLOUDY)
    index[excluded] = np.nan
    finite = index[np.isfinite(index)]
    if finite.size == 0 or float(finite.min()) < -1.0 or float(finite.max()) > 1.0:
        raise RuntimeError("NDVI outside [-1, 1]; refusing to estimate an offset from it")
    print(f"NDVI: {finite.size} defined cells ({finite.size / index.size:.4f}), "
          f"min {finite.min():.3f}, median {np.median(finite):.3f}, max {finite.max():.3f}")
    mask = footprint_mask(buildings.geometry, grid)
    result = estimate_offset(index, mask, grid.resolution, max_shift_cells=args.max_shift_cells)
    print(f"Offset estimate: dx={result.best_dx_m} m, dy={result.best_dy_m} m, "
          f"contrast {result.best_contrast:.4f} (at 0,0: {result.contrast_at_zero:.4f}), "
          f"building cells {result.building_cells}")

    rgb = np.dstack([_stretch(red), _stretch(green), _stretch(blue)])
    rgb[~np.isfinite(red)] = 1.0
    shade = LightSource(azdeg=315, altdeg=45).hillshade(np.nan_to_num(dem, nan=np.nanmedian(dem)),
                                                       vert_exag=2, dx=dem_grid.resolution, dy=dem_grid.resolution)
    shade[~np.isfinite(dem)] = np.nan
    extent = (grid.bounds[0], grid.bounds[2], grid.bounds[1], grid.bounds[3])

    fig, axes = plt.subplots(2, 2, figsize=(14, 12), constrained_layout=True)
    axes[0, 0].imshow(shade, cmap="gray", extent=dem_extent)
    axes[0, 0].set_title(f"GLO-30 DSM hillshade ({dem_grid.resolution:.0f} m)")
    axes[0, 1].imshow(rgb, extent=extent)
    axes[0, 1].set_title("Sentinel-2 L2A true colour (10 m)")
    axes[1, 0].imshow(shade, cmap="gray", extent=dem_extent)
    buildings.boundary.plot(ax=axes[1, 0], color="tab:red", linewidth=0.15)
    axes[1, 0].set_title(f"OSM buildings on DSM (n={len(buildings):,})")
    axes[1, 1].imshow(rgb, extent=extent)
    buildings.boundary.plot(ax=axes[1, 1], color="yellow", linewidth=0.15)
    axes[1, 1].set_title(f"OSM buildings on Sentinel-2; best shift ({result.best_dx_m:+.0f}, {result.best_dy_m:+.0f}) m")
    for ax in axes.flat:
        boundary.boundary.plot(ax=ax, color="black", linewidth=0.8)
        ax.set_axis_off()
    overlay_path = output_dir / "alignment_overlay.png"
    fig.savefig(overlay_path, dpi=150)
    plt.close(fig)

    report = {
        "stage": "create_alignment_overlay",
        "inputs": {name: {"path": path.as_posix(), "sha256": _sha256_file(path)} for name, path in paths.items()},
        "grid": {"crs": grid.crs, "resolution_m": grid.resolution, "width": grid.width, "height": grid.height,
                 "dem_resolution_m": dem_grid.resolution},
        "co_registration": {
            "method": "grid search of OSM building mask shift maximising NDVI(ring) - NDVI(buildings); "
                      "SCL cloud/shadow/no-data excluded (traffic_twin.alignment)",
            "best_dx_m": result.best_dx_m,
            "best_dy_m": result.best_dy_m,
            "best_contrast": result.best_contrast,
            "contrast_at_zero": result.contrast_at_zero,
            "aligned_within_one_cell": result.aligned_within_one_cell,
            "search_radius_m": result.search_radius_m,
            "building_cells": result.building_cells,
            "contrast_surface": result.surface,
        },
        "outputs": {"overlay_png": {"path": overlay_path.as_posix(), "sha256": _sha256_file(overlay_path)}},
        "wall_seconds": round(time.perf_counter() - started, 1),
        "git_revision": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "alignment.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Overlay: {overlay_path} ({report['wall_seconds']} s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
