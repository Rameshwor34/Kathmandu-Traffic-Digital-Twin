"""Sentinel-2 L2A scene selection and reflectance decoding (S4).

Pure helpers used by ``scripts/bake_sentinel_real.py``; no network access here.

* Bands are read through ``traffic_twin.rasters.warp_sources`` (windowed reads
  of remote COGs), so only the study window is transferred.
* Digital numbers are converted to surface reflectance exactly once with the
  scale/offset published for the asset (STAC ``raster:bands``), falling back
  to the scale/offset stored in the GeoTIFF. DN 0 is the L2A no-data value.
* A scene is chosen by its cloud fraction *inside the study area*, computed
  from the Scene Classification Layer (SCL), not by the scene-level
  ``eo:cloud_cover`` that also counts clouds far outside the valley.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

import numpy as np

# Sentinel-2 L2A Scene Classification Layer classes (ESA SCL definition).
SCL_NO_DATA = 0
SCL_SATURATED = 1
SCL_CLOUD_SHADOW = 3
SCL_CLOUD_MEDIUM = 8
SCL_CLOUD_HIGH = 9
SCL_CIRRUS = 10
SCL_CLOUDY = (SCL_CLOUD_SHADOW, SCL_CLOUD_MEDIUM, SCL_CLOUD_HIGH, SCL_CIRRUS)

# Earth Search v1 asset keys for the bands used here.
BAND_ASSETS: dict[str, tuple[str, ...]] = {
    "B02": ("blue", "B02"),
    "B03": ("green", "B03"),
    "B04": ("red", "B04"),
    "B08": ("nir", "B08"),
    "SCL": ("scl", "SCL"),
}


def asset_key(assets: Mapping[str, Any], band: str) -> str:
    """Name of the STAC asset holding ``band`` (raises KeyError if absent)."""
    for candidate in BAND_ASSETS.get(band, (band,)):
        if candidate in assets:
            return candidate
    raise KeyError(f"band {band} not among assets {sorted(assets)}")


def asset_scale_offset(asset: Mapping[str, Any]) -> tuple[float, float] | None:
    """(scale, offset) from STAC ``raster:bands``; None when not published."""
    bands = asset.get("raster:bands") or []
    if bands and isinstance(bands[0], Mapping) and "scale" in bands[0]:
        return float(bands[0]["scale"]), float(bands[0].get("offset", 0.0))
    return None


def to_reflectance(dn: np.ndarray, scale: float, offset: float) -> np.ndarray:
    """float32 reflectance = DN * scale + offset; DN 0 or NaN -> NaN (no data)."""
    values = dn.astype("float32")
    nodata = np.isnan(values) | (values == 0)
    reflectance = values * np.float32(scale) + np.float32(offset)
    reflectance[nodata] = np.nan
    return reflectance


def aoi_cloud_fraction(scl: np.ndarray, inside: np.ndarray) -> tuple[float, float]:
    """(cloud fraction, no-data fraction) of SCL cells inside the study area.

    ``inside`` is a boolean mask of cells whose centres are in the boundary;
    ``scl`` holds class codes with NaN where the scene has no coverage.
    """
    cells = int(np.count_nonzero(inside))
    if cells == 0:
        raise ValueError("study-area mask is empty")
    values = scl[inside]
    missing = np.isnan(values) | (values == SCL_NO_DATA)
    cloudy = np.isin(values, SCL_CLOUDY) & ~missing
    return float(np.count_nonzero(cloudy) / cells), float(np.count_nonzero(missing) / cells)


@dataclass(frozen=True)
class SceneScore:
    item_id: str
    datetime: str
    scene_cloud_pct: float
    aoi_cloud_fraction: float
    aoi_nodata_fraction: float


def choose_scene(scores: Iterable[SceneScore], max_nodata: float = 0.001) -> SceneScore:
    """Least AOI cloud among scenes that cover the AOI; ties go to the latest date."""
    eligible = [s for s in scores if s.aoi_nodata_fraction <= max_nodata]
    if not eligible:
        raise ValueError("no scene covers the study area")
    return min(eligible, key=lambda s: (round(s.aoi_cloud_fraction, 6),
                                        -datetime.fromisoformat(s.datetime.replace("Z", "+00:00")).timestamp()))


__all__ = [
    "BAND_ASSETS", "SCL_CLOUDY", "SceneScore", "aoi_cloud_fraction", "asset_key",
    "asset_scale_offset", "choose_scene", "to_reflectance",
]
