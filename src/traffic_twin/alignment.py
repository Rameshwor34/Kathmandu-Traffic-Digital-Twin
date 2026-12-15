"""Quantitative vector-raster co-registration check (S4).

Building footprints are impervious, so on Sentinel-2 they have lower NDVI than
the cells just around them. Rasterising the footprints on the image grid and
shifting that mask by whole cells, the contrast

    C(dx, dy) = mean NDVI(ring around shifted buildings) - mean NDVI(shifted buildings)

should peak at the true offset between the vector layer and the image. A peak
at (0, 0) means the two agree to within one grid cell. This replaces the
M13R "control points", which were a 3x3 lattice over the bounds and measured
nothing.

Pure numpy apart from rasterisation (no scipy dependency); works on any StudyGrid.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
from rasterio.features import rasterize
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from traffic_twin.rasters import StudyGrid


# Sentinel-2 L2A reflectance (scale 1e-4, offset -0.1 since baseline 04.00) can be
# slightly negative over dark targets. With red + NIR near zero the NDVI ratio is
# unbounded, so a handful of water/shadow cells would dominate any mean. Cells
# with a negative band or a band sum below this floor are undefined (NaN).
NDVI_MIN_BAND_SUM = 0.02


def ndvi(red: np.ndarray, nir: np.ndarray, min_band_sum: float = NDVI_MIN_BAND_SUM) -> np.ndarray:
    """(NIR - red) / (NIR + red) in [-1, 1]; NaN where a band is negative, missing
    or the band sum is below ``min_band_sum`` (reflectance units)."""
    red = np.asarray(red, dtype="float64")
    nir = np.asarray(nir, dtype="float64")
    total = nir + red
    defined = np.isfinite(total) & (red >= 0) & (nir >= 0) & (total >= min_band_sum)
    value = np.full(np.broadcast(red, nir).shape, np.nan)
    np.divide(nir - red, total, out=value, where=defined)
    return value.astype("float32")


def footprint_mask(geometries: Iterable[BaseGeometry], grid: StudyGrid) -> np.ndarray:
    """Boolean mask of grid cells whose centres fall in any footprint."""
    shapes = [(mapping(g), 1) for g in geometries if g is not None and not g.is_empty]
    if not shapes:
        return np.zeros((grid.height, grid.width), dtype=bool)
    return rasterize(shapes, out_shape=(grid.height, grid.width), transform=grid.transform,
                     fill=0, dtype="uint8", all_touched=False).astype(bool)


def _shift(mask: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Shift a mask by dx cells east and dy cells north (no wrap-around)."""
    out = np.zeros_like(mask)
    rows, cols = mask.shape
    src_r = slice(max(0, dy), rows + min(0, dy))
    dst_r = slice(max(0, -dy), rows + min(0, -dy))
    src_c = slice(max(0, -dx), cols + min(0, -dx))
    dst_c = slice(max(0, dx), cols + min(0, dx))
    out[dst_r, dst_c] = mask[src_r, src_c]
    return out


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Square (Chebyshev) binary dilation by ``radius`` cells using shifted ORs."""
    out = mask.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx or dy:
                out |= _shift(mask, dx, dy)
    return out


@dataclass(frozen=True)
class OffsetResult:
    best_dx_m: float
    best_dy_m: float
    best_contrast: float
    contrast_at_zero: float
    search_radius_m: float
    cell_m: float
    building_cells: int
    surface: dict[str, float]

    @property
    def aligned_within_one_cell(self) -> bool:
        return abs(self.best_dx_m) <= self.cell_m and abs(self.best_dy_m) <= self.cell_m


def estimate_offset(index: np.ndarray, buildings: np.ndarray, cell_m: float, max_shift_cells: int = 3,
                    ring_cells: int = 2) -> OffsetResult:
    """Grid-search the shift that maximises ring-minus-building contrast of ``index``."""
    if index.shape != buildings.shape:
        raise ValueError("index and building mask must share a grid")
    if not buildings.any():
        raise ValueError("no building cells to test alignment with")
    valid = np.isfinite(index)
    surface: dict[str, float] = {}
    best = (-np.inf, 0, 0)
    for dy in range(-max_shift_cells, max_shift_cells + 1):
        for dx in range(-max_shift_cells, max_shift_cells + 1):
            inside = _shift(buildings, dx, dy)
            ring = _dilate(inside, ring_cells) & ~inside
            a, b = inside & valid, ring & valid
            if not a.any() or not b.any():
                continue
            contrast = float(np.mean(index[b]) - np.mean(index[a]))
            surface[f"{dx * cell_m:+.0f},{dy * cell_m:+.0f}"] = round(contrast, 6)
            if contrast > best[0]:
                best = (contrast, dx, dy)
    zero = surface.get(f"{0:+.0f},{0:+.0f}", float("nan"))
    return OffsetResult(best[1] * cell_m, best[2] * cell_m, best[0], zero, max_shift_cells * cell_m, cell_m,
                        int(buildings.sum()), surface)


__all__ = ["NDVI_MIN_BAND_SUM", "OffsetResult", "estimate_offset", "footprint_mask", "ndvi"]
