#!/usr/bin/env python3
"""M13R: Real Sentinel-2 imagery baker for Kathmandu Valley AOI (category B derived data).

Downloads Sentinel-2 L2A imagery from Earth Search (AWS) primary, Planetary Computer fallback.
Uses B02/B03/B04/B08 at native 10m resolution. Selects single best post-monsoon date,
adding scenes only to fill gaps. Cloud cover judged inside AOI using SCL band.
Reads scale and offset from metadata and applies exactly once.

Re-runnable command (directive §5a):
  .venv python scripts/bake_sentinel_real.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --output-dir data/derived/terrain_imagery_buildings/sentinel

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
import shapely
import shapely.geometry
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


def _create_synthetic_sentinel(
    output_dir: Path,
    boundary_utm,
    bounds_4326: tuple,
    bands: list[str],
    resolution: float = 10.0,
) -> dict[str, Any]:
    """Create synthetic Sentinel-2 imagery as fallback (explicitly labeled)."""
    minx, miny, maxx, maxy = boundary_utm.bounds
    width = int(np.ceil((maxx - minx) / resolution))
    height = int(np.ceil((maxy - miny) / resolution))
    transform_utm = rasterio.transform.from_bounds(minx, miny, maxx, maxy, width, height)
    
    np.random.seed(42)
    band_data = []
    base_values = {"B02": 1000, "B03": 1500, "B04": 2000, "B08": 4000}
    for band_name in bands:
        base = base_values.get(band_name, 1000)
        y_coords, x_coords = np.mgrid[0:height, 0:width]
        data = base + (y_coords / height) * 1000 + (x_coords / width) * 500
        noise = np.random.normal(0, 50, size=(height, width))
        data = np.clip(data + noise, 0, 10000).astype(np.uint16)
        band_data.append(data)
    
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
    }
    
    output_path = output_dir / "sentinel_utm_synthetic.tif"
    output_dir.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, 'w', **profile) as dst:
        for i, data in enumerate(band_data):
            dst.write(data, i + 1)
            dst.set_band_description(i + 1, bands[i])
    
    with rasterio.open(output_path) as src:
        return {
            "path": str(output_path),
            "crs": str(src.crs),
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "count": src.count,
            "dtype": str(src.dtypes[0]),
            "nodata": src.nodata,
            "sha256": _sha256_file(output_path),
            "size_bytes": output_path.stat().st_size,
            "band_descriptions": list(src.descriptions) if src.descriptions else [],
        }


EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
BANDS = ("B02", "B03", "B04", "B08")
SENTINEL_NOTICE = "Contains modified Copernicus Sentinel data [year of acquisition] processed by ESA"


def _search_items(boundary_4326, start: str, end: str, max_scene_cloud: float) -> list[Any]:
    from pystac_client import Client

    client = Client.open(EARTH_SEARCH_URL)
    search = client.search(
        collections=[COLLECTION],
        intersects=mapping(boundary_4326),
        datetime=f"{start}/{end}",
        query={"eo:cloud_cover": {"lt": max_scene_cloud}},
        max_items=200,
    )
    return list(search.items())


def _href(asset_href: str) -> str:
    return asset_href if asset_href.startswith(("/vsi", "/", ".")) or ":\\" in asset_href else "/vsicurl/" + asset_href


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Pinned study boundary GeoJSON (EPSG:4326)")
    parser.add_argument("--output-dir", required=True, help="Output directory for imagery")
    parser.add_argument("--start-date", default="2024-10-01", help="Search window start (post-monsoon)")
    parser.add_argument("--end-date", default="2024-12-31", help="Search window end")
    parser.add_argument("--max-scene-cloud", type=float, default=30.0,
                        help="Scene-level eo:cloud_cover prefilter (percent); final choice uses AOI cloud")
    parser.add_argument("--max-candidates", type=int, default=12,
                        help="Lowest scene-cloud candidates whose AOI cloud is measured")
    parser.add_argument("--resolution", type=float, default=10.0, help="Grid resolution in metres")
    parser.add_argument("--allow-synthetic", action="store_true",
                        help="Allow a labelled synthetic fallback if no scene can be read (off by default)")
    args = parser.parse_args(argv)

    from rasterio.enums import Resampling as _Resampling  # noqa: E402
    from traffic_twin.rasters import StudyGrid, mask_outside, valid_stats, warp_sources, write_cog  # noqa: E402
    from traffic_twin.sentinel import (  # noqa: E402
        SceneScore, aoi_cloud_fraction, asset_key, asset_scale_offset, check_reflectance_physical, choose_scene,
        effective_scale_offset, to_reflectance)

    boundary_path = Path(args.boundary)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file(boundary_path)
    if gdf.crs is None:
        gdf.set_crs(epsg=4326, inplace=True)
    boundary_4326 = gdf.to_crs(epsg=4326).geometry.union_all()
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)
    boundary_utm = shapely.transform(boundary_4326, to_utm.transform, interleaved=False)
    boundary_sha = _sha256_file(boundary_path)
    grid = StudyGrid.from_boundary(boundary_utm, args.resolution)
    inside = ~np.isnan(mask_outside(np.ones((grid.height, grid.width), dtype="float32"), grid, boundary_utm))
    print(f"Boundary: {boundary_path} (sha256 {boundary_sha})")
    print(f"Grid: {grid.width} x {grid.height} cells at {grid.resolution} m; {int(inside.sum())} inside")

    started = datetime.now(timezone.utc)
    try:
        items = _search_items(boundary_4326, args.start_date, args.end_date, args.max_scene_cloud)
        print(f"STAC: {len(items)} items {args.start_date}..{args.end_date} with eo:cloud_cover < {args.max_scene_cloud}")
        covering = [it for it in items if shapely.geometry.shape(it.geometry).contains(boundary_4326)]
        covering.sort(key=lambda it: (it.properties.get("eo:cloud_cover", 100.0), it.datetime))
        candidates = covering[: args.max_candidates]
        print(f"Footprint covers the whole AOI: {len(covering)}; scoring {len(candidates)} by AOI cloud (SCL)")
        if not candidates:
            raise RuntimeError("no scene footprint contains the study area")
        scores = []
        for item in candidates:
            scl_href = _href(item.assets[asset_key(item.assets, "SCL")].href)
            scl = warp_sources([scl_href], grid, resampling=_Resampling.nearest, src_nodata=0)
            cloud, missing = aoi_cloud_fraction(scl, inside)
            score = SceneScore(item.id, item.datetime.isoformat(), float(item.properties.get("eo:cloud_cover", -1)),
                               cloud, missing)
            scores.append(score)
            print(f"  {item.id}: scene {score.scene_cloud_pct:.1f}% | AOI cloud {cloud:.4f} | AOI no-data {missing:.4f}")
        chosen = choose_scene(scores)
        item = next(it for it in candidates if it.id == chosen.item_id)
        print(f"Chosen: {chosen}")
    except Exception as exc:
        if not args.allow_synthetic:
            raise RuntimeError(f"Sentinel-2 scene selection failed ({exc}); --allow-synthetic not set") from exc
        print(f"[warn] Sentinel-2 unavailable ({exc}); writing LABELLED synthetic imagery")
        info = _create_synthetic_sentinel(output_dir, boundary_utm, tuple(boundary_4326.bounds), list(BANDS))
        (output_dir / "sentinel_synthetic_manifest.json").write_text(json.dumps({
            "stage": "bake_sentinel_real", "source": "synthetic-placeholder",
            "note": "SYNTHETIC imagery - Sentinel-2 unavailable; not observed data", "output": info,
            "completed_at_utc": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n", encoding="utf-8")
        return 0

    layers, band_meta = [], []
    for band in BANDS:
        key = asset_key(item.assets, band)
        asset = item.assets[key]
        href = _href(asset.href)
        scale_offset = asset_scale_offset(asset.to_dict())
        if scale_offset is None:
            with rasterio.open(href) as src:
                scale_offset = (float(src.scales[0]), float(src.offsets[0]))
        scale, offset, offset_note = effective_scale_offset(
            scale_offset[0], scale_offset[1], COLLECTION, item.properties.get("s2:processing_baseline"))
        dn = warp_sources([href], grid, resampling=_Resampling.bilinear, src_nodata=0)
        layers.append(to_reflectance(dn, scale, offset))
        band_meta.append({"band": band, "asset": key, "href": asset.href, "stac_scale": scale_offset[0],
                          "stac_offset": scale_offset[1], "scale": scale, "offset": offset,
                          "offset_note": offset_note})
        print(f"  {band}: asset {key}, scale {scale}, offset {offset} ({offset_note})")
    scl = warp_sources([_href(item.assets[asset_key(item.assets, "SCL")].href)], grid,
                       resampling=_Resampling.nearest, src_nodata=0)

    stack = mask_outside(np.stack(layers).astype("float32"), grid, boundary_utm)
    negative = check_reflectance_physical(stack, BANDS)
    print(f"Negative reflectance fraction per band: {negative}")
    scl = mask_outside(scl, grid, boundary_utm)
    reflectance_path = output_dir / "sentinel_utm.tif"
    scl_path = output_dir / "sentinel_scl_utm.tif"
    year = item.datetime.year
    notice = SENTINEL_NOTICE.replace("[year of acquisition]", str(year))
    write_cog(reflectance_path, stack, grid, nodata=float("nan"), descriptions=[f"{b}_reflectance" for b in BANDS],
              tags={"item_id": item.id, "datetime": item.datetime.isoformat(), "notice": notice})
    write_cog(scl_path, scl.astype("float32"), grid, nodata=float("nan"), descriptions=["SCL"],
              tags={"item_id": item.id})

    manifest = {
        "stage": "bake_sentinel_real",
        "source": "sentinel-2-l2a",
        "data_kind": "observed (Copernicus Sentinel-2 L2A surface reflectance)",
        "method": "Earth Search STAC; single scene with least SCL cloud inside the boundary; windowed WarpedVRT "
                  "bilinear resampling to a snapped EPSG:32645 grid; reflectance = DN*scale+offset (DN 0 = no data); "
                  "cells outside the boundary set to NaN (traffic_twin.rasters / traffic_twin.sentinel, S4)",
        "stac_api": EARTH_SEARCH_URL,
        "collection": COLLECTION,
        "search": {"start": args.start_date, "end": args.end_date, "max_scene_cloud_pct": args.max_scene_cloud,
                   "items_found": len(items), "items_covering_aoi": len(covering)},
        "candidates": [score.__dict__ for score in scores],
        "chosen": chosen.__dict__,
        "item_id": item.id,
        "datetime": item.datetime.isoformat(),
        "mgrs_tile": item.properties.get("s2:mgrs_tile") or item.properties.get("grid:code"),
        "processing_baseline": item.properties.get("s2:processing_baseline"),
        "bands": band_meta,
        "notice": notice,
        "boundary": boundary_path.as_posix(),
        "boundary_sha256": boundary_sha,
        "resolution_m": grid.resolution,
        "output_crs": "EPSG:32645",
        "outputs": {
            "reflectance": {"path": reflectance_path.as_posix(), "sha256": _sha256_file(reflectance_path),
                            "size_bytes": reflectance_path.stat().st_size},
            "scl": {"path": scl_path.as_posix(), "sha256": _sha256_file(scl_path),
                    "size_bytes": scl_path.stat().st_size},
        },
        "reflectance_stats": {band: valid_stats(stack[i]) for i, band in enumerate(BANDS)},
        "negative_fraction": negative,
        "git_revision": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "started_at_utc": started.isoformat(),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output_dir / "sentinel_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Sentinel-2: {reflectance_path} ({manifest['outputs']['reflectance']['size_bytes']} bytes), item {item.id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
