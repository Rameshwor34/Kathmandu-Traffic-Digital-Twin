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


# Element84 Earth Search ``sentinel-2-l2a`` COGs from processing baseline 04.00
# on already have ESA's BOA_ADD_OFFSET (-1000 DN) removed, yet the STAC items
# still publish ``raster:bands`` offset -0.1. Applying both shifts reflectance
# down by 0.1 (S4: 81% of blue cells over Kathmandu came out negative).
# Evidence: github.com/sertit/eoreader/discussions/120 (checked against source
# granules); the ``earthsearch:boa_offset_applied`` flag is reported unreliable,
# so the processing baseline decides. The physical check below guards the rule.
PROVIDER_HARMONIZED_COLLECTIONS = frozenset({"sentinel-2-l2a"})
OFFSET_EVIDENCE_URL = "https://github.com/sertit/eoreader/discussions/120"
MAX_NEGATIVE_FRACTION = 0.01


def processing_baseline_at_least(baseline: Any, minimum: float = 4.0) -> bool:
    """True when an ``s2:processing_baseline`` such as "05.11" is >= ``minimum``."""
    try:
        return float(str(baseline)) >= minimum
    except (TypeError, ValueError):
        return False


def effective_scale_offset(scale: float, offset: float, collection: str,
                           processing_baseline: Any) -> tuple[float, float, str]:
    """(scale, offset, note) to turn DN into surface reflectance for this asset."""
    if offset != 0.0 and collection in PROVIDER_HARMONIZED_COLLECTIONS \
            and processing_baseline_at_least(processing_baseline):
        return scale, 0.0, (f"STAC offset {offset} not applied: {collection} DN are already harmonized for "
                            f"baseline {processing_baseline} >= 04.00 ({OFFSET_EVIDENCE_URL})")
    return scale, offset, "STAC raster:bands scale/offset applied as published"


def negative_fractions(stack: np.ndarray, bands: Iterable[str]) -> dict[str, float]:
    """Fraction of valid (finite) cells below zero, per band of a (bands, rows, cols) stack."""
    fractions: dict[str, float] = {}
    for band, layer in zip(bands, stack):
        valid = layer[np.isfinite(layer)]
        fractions[band] = float(np.mean(valid < 0)) if valid.size else float("nan")
    return fractions


def check_reflectance_physical(stack: np.ndarray, bands: Iterable[str],
                               max_negative_fraction: float = MAX_NEGATIVE_FRACTION) -> dict[str, float]:
    """Raise ValueError when any band has more negative surface reflectance than a
    scene can physically show (dark water/shadow only); returns the fractions."""
    fractions = negative_fractions(stack, bands)
    bad = {b: f for b, f in fractions.items() if not np.isfinite(f) or f > max_negative_fraction}
    if bad:
        raise ValueError(f"implausible reflectance: negative fraction per band {bad} exceeds "
                         f"{max_negative_fraction}; check the DN scale/offset convention")
    return fractions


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
    "MAX_NEGATIVE_FRACTION", "OFFSET_EVIDENCE_URL", "PROVIDER_HARMONIZED_COLLECTIONS",
    "check_reflectance_physical", "effective_scale_offset", "negative_fractions",
    "processing_baseline_at_least",
    "BAND_ASSETS", "SCL_CLOUDY", "SceneScore", "aoi_cloud_fraction", "asset_key",
    "asset_scale_offset", "choose_scene", "to_reflectance",
]
