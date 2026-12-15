"""Raster resampling onto the study grid (S4).

The M13R DEM and Sentinel bakers called ``rasterio.merge.merge`` with
EPSG:32645 metre bounds and a 30 m resolution on EPSG:4326 tiles, i.e. they
treated metres as degrees, and then wrote the result under a UTM transform
without reprojecting. This module replaces that with one tested path:

1. ``StudyGrid.from_boundary`` - a north-up EPSG:32645 grid whose origin is
   snapped to a multiple of the resolution, padded to cover the boundary.
2. ``warp_sources`` - each source (local path or ``/vsicurl/`` URL) is opened
   through a ``WarpedVRT`` targeting that grid, so remote COGs are read only
   for the needed window and overview. Later sources fill only pixels that
   earlier sources left as nodata.
3. ``mask_outside`` - pixels whose centres fall outside the boundary become
   nodata.
4. ``write_cog`` - LZW/DEFLATE-compressed Cloud-Optimized GeoTIFF.

All functions are pure apart from I/O on the paths they are given.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
import rasterio
from affine import Affine
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.vrt import WarpedVRT
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

GRID_CRS = "EPSG:32645"


@dataclass(frozen=True)
class StudyGrid:
    crs: str
    transform: Affine
    width: int
    height: int
    resolution: float

    @classmethod
    def from_boundary(cls, boundary_utm: BaseGeometry, resolution: float, crs: str = GRID_CRS,
                      pad_cells: int = 1) -> "StudyGrid":
        """Snapped grid covering ``boundary_utm`` (already in ``crs``) plus ``pad_cells``."""
        if resolution <= 0:
            raise ValueError("resolution must be positive")
        minx, miny, maxx, maxy = boundary_utm.bounds
        x0 = math.floor(minx / resolution) * resolution - pad_cells * resolution
        y1 = math.ceil(maxy / resolution) * resolution + pad_cells * resolution
        x1 = math.ceil(maxx / resolution) * resolution + pad_cells * resolution
        y0 = math.floor(miny / resolution) * resolution - pad_cells * resolution
        width = int(round((x1 - x0) / resolution))
        height = int(round((y1 - y0) / resolution))
        return cls(crs, Affine(resolution, 0.0, x0, 0.0, -resolution, y1), width, height, resolution)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        x0, y1 = self.transform.c, self.transform.f
        return (x0, y1 - self.height * self.resolution, x0 + self.width * self.resolution, y1)

    def xy(self, row: int, col: int) -> tuple[float, float]:
        """Centre of a cell in grid CRS coordinates."""
        x, y = self.transform @ (col + 0.5, row + 0.5)
        return float(x), float(y)


def warp_sources(
    sources: Sequence[str | Path],
    grid: StudyGrid,
    *,
    band: int = 1,
    resampling: Resampling = Resampling.bilinear,
    dst_nodata: float = np.nan,
    dtype: str = "float32",
    src_nodata: float | None = None,
) -> np.ndarray:
    """Resample one band of each source onto ``grid``; first valid value wins."""
    if not sources:
        raise ValueError("no sources given")
    out = np.full((grid.height, grid.width), dst_nodata, dtype=dtype)
    for source in sources:
        with rasterio.open(str(source)) as src:
            nodata = src_nodata if src_nodata is not None else src.nodata
            vrt_options = {
                "crs": grid.crs,
                "transform": grid.transform,
                "width": grid.width,
                "height": grid.height,
                "resampling": resampling,
                "dtype": dtype,
                "nodata": dst_nodata,
            }
            if nodata is not None:
                vrt_options["src_nodata"] = nodata
            with WarpedVRT(src, **vrt_options) as vrt:
                data = vrt.read(band, masked=True)
        valid = ~np.ma.getmaskarray(data)
        if dst_nodata is not None and not (isinstance(dst_nodata, float) and math.isnan(dst_nodata)):
            valid &= data.data != dst_nodata
        else:
            valid &= ~np.isnan(data.data)
        fill = valid & _is_nodata(out, dst_nodata)
        out[fill] = data.data[fill]
    return out


def _is_nodata(array: np.ndarray, nodata: float | None) -> np.ndarray:
    if nodata is None:
        return np.zeros(array.shape, dtype=bool)
    if isinstance(nodata, float) and math.isnan(nodata):
        return np.isnan(array)
    return array == nodata


def mask_outside(array: np.ndarray, grid: StudyGrid, boundary_utm: BaseGeometry,
                 nodata: float = np.nan) -> np.ndarray:
    """Set cells whose centres lie outside ``boundary_utm`` to ``nodata`` (copy)."""
    outside = geometry_mask([mapping(boundary_utm)], out_shape=(grid.height, grid.width),
                            transform=grid.transform, invert=False, all_touched=False)
    result = array.copy()
    if array.ndim == 3:
        result[:, outside] = nodata
    else:
        result[outside] = nodata
    return result


def write_cog(path: Path, data: np.ndarray, grid: StudyGrid, *, nodata: float | None,
              descriptions: Iterable[str] | None = None, compress: str = "DEFLATE",
              tags: dict[str, str] | None = None) -> None:
    """Write a 2-D or (bands, rows, cols) array as a Cloud-Optimized GeoTIFF."""
    arr = data[np.newaxis, ...] if data.ndim == 2 else data
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "COG",
        "dtype": str(arr.dtype),
        "count": arr.shape[0],
        "width": grid.width,
        "height": grid.height,
        "crs": grid.crs,
        "transform": grid.transform,
        "nodata": nodata,
        "compress": compress,
        "predictor": 3 if np.issubdtype(arr.dtype, np.floating) else 2,
        "blocksize": 256,
        "overview_resampling": "average",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr)
        if descriptions:
            for index, text in enumerate(descriptions, start=1):
                dst.set_band_description(index, text)
        if tags:
            dst.update_tags(**tags)


def valid_stats(array: np.ndarray, nodata: float = np.nan) -> dict[str, float | int]:
    """Summary of valid cells (for manifests and sanity checks)."""
    values = array[~_is_nodata(array, nodata)] if array.size else array
    if values.size == 0:
        return {"valid_cells": 0}
    return {
        "valid_cells": int(values.size),
        "min": float(values.min()),
        "p02": float(np.percentile(values, 2)),
        "median": float(np.median(values)),
        "p98": float(np.percentile(values, 98)),
        "max": float(values.max()),
        "mean": float(values.mean()),
    }


__all__ = ["GRID_CRS", "StudyGrid", "mask_outside", "valid_stats", "warp_sources", "write_cog"]
