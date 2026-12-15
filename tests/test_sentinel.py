"""S4: Sentinel-2 helpers and the bake script with a mocked STAC search.

All rasters are synthetic and local; no network access. Scene A has the lower
scene-level cloud (5 %) but its clouds sit over the study area; scene B has
15 % scene-level cloud, all outside it. Selection by AOI cloud must pick B.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

rasterio = pytest.importorskip("rasterio")
gpd = pytest.importorskip("geopandas")
from pyproj import Transformer  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from shapely.geometry import box, mapping  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT, ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from traffic_twin.sentinel import (  # noqa: E402
    SceneScore, aoi_cloud_fraction, asset_key, asset_scale_offset, choose_scene, to_reflectance)

TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)
AOI_LL = box(85.30, 27.65, 85.34, 27.69)
SCENE_LL = box(85.20, 27.55, 85.45, 27.80)


# --- pure helpers -----------------------------------------------------------------

def test_asset_lookup_and_scale_offset():
    assets = {"blue": {"raster:bands": [{"scale": 0.0001, "offset": -0.1}]}, "scl": {}}
    assert asset_key(assets, "B02") == "blue"
    assert asset_key(assets, "SCL") == "scl"
    assert asset_scale_offset(assets["blue"]) == (0.0001, -0.1)
    assert asset_scale_offset({}) is None
    with pytest.raises(KeyError):
        asset_key(assets, "B08")


def test_reflectance_conversion_applies_once_and_masks_dn_zero():
    dn = np.array([[0, 1000], [2500, np.nan]], dtype="float32")
    out = to_reflectance(dn, 0.0001, -0.1)
    assert np.isnan(out[0, 0]) and np.isnan(out[1, 1])
    assert out[0, 1] == pytest.approx(0.0, abs=1e-6) and out[1, 0] == pytest.approx(0.15, abs=1e-6)


def test_aoi_cloud_fraction_counts_only_inside_cells():
    scl = np.array([[9, 4, 4], [3, 4, 0], [np.nan, 8, 10]], dtype="float32")
    inside = np.array([[True, True, True], [True, True, True], [False, False, False]])
    cloud, missing = aoi_cloud_fraction(scl, inside)
    assert cloud == pytest.approx(2 / 6) and missing == pytest.approx(1 / 6)


def test_choose_scene_prefers_aoi_cloud_then_latest():
    a = SceneScore("a", "2024-10-05T05:00:00+00:00", 5.0, 0.30, 0.0)
    b = SceneScore("b", "2024-11-09T05:00:00+00:00", 15.0, 0.00, 0.0)
    c = SceneScore("c", "2024-12-01T05:00:00+00:00", 1.0, 0.00, 0.20)  # does not cover the AOI
    d = SceneScore("d", "2024-10-20T05:00:00+00:00", 9.0, 0.00, 0.0)
    assert choose_scene([a, b, c, d]).item_id == "b"
    with pytest.raises(ValueError):
        choose_scene([c])


# --- bake script end to end with a fake STAC item list -------------------------------

def _write_utm(path: Path, data: np.ndarray, west: float, north: float, res: float) -> str:
    profile = {"driver": "GTiff", "dtype": str(data.dtype), "count": 1, "width": data.shape[1],
               "height": data.shape[0], "crs": "EPSG:32645", "transform": from_origin(west, north, res, res),
               "nodata": 0}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return str(path)


def _fake_item(tmp_path: Path, name: str, scene_cloud: float, cloud_over_aoi: bool, when: str):
    x0, y0, x1, y1 = (*TO_UTM.transform(*SCENE_LL.bounds[:2]), *TO_UTM.transform(*SCENE_LL.bounds[2:]))
    west, north = float(np.floor(x0 / 20) * 20), float(np.ceil(y1 / 20) * 20)
    cols, rows = int((x1 - west) / 10) + 2, int((north - y0) / 10) + 2
    assets = {}
    for i, (band, key) in enumerate((("B02", "blue"), ("B03", "green"), ("B04", "red"), ("B08", "nir"))):
        dn = np.full((rows, cols), 1000 + 500 * i, dtype="uint16")  # reflectance 0.0, 0.05, 0.10, 0.15
        href = _write_utm(tmp_path / f"{name}_{key}.tif", dn, west, north, 10.0)
        assets[key] = SimpleNamespace(href=href, to_dict=lambda: {"raster:bands": [{"scale": 0.0001, "offset": -0.1}]})
    scl = np.full((rows // 2, cols // 2), 4, dtype="uint8")  # vegetation everywhere
    ax0, ay0 = TO_UTM.transform(*AOI_LL.bounds[:2])
    ax1, ay1 = TO_UTM.transform(*AOI_LL.bounds[2:])
    c0, c1 = int((ax0 - west) / 20), int((ax1 - west) / 20)
    r0, r1 = int((north - ay1) / 20), int((north - ay0) / 20)
    if cloud_over_aoi:
        scl[r0:r1, c0:c1] = 9
    else:
        scl[: max(r0 - 5, 1), :] = 9  # clouds north of the AOI
    assets["scl"] = SimpleNamespace(href=_write_utm(tmp_path / f"{name}_scl.tif", scl, west, north, 20.0),
                                    to_dict=lambda: {})
    return SimpleNamespace(id=name, geometry=mapping(SCENE_LL), assets=assets,
                           properties={"eo:cloud_cover": scene_cloud, "s2:mgrs_tile": "45RUL",
                                       "s2:processing_baseline": "05.10"},
                           datetime=datetime.fromisoformat(when).replace(tzinfo=timezone.utc))


def test_bake_picks_clear_aoi_scene_and_writes_reflectance(tmp_path, monkeypatch):
    import scripts.bake_sentinel_real as baker

    items = [_fake_item(tmp_path, "S2A_cloudy_over_aoi", 5.0, True, "2024-10-05T05:00:00"),
             _fake_item(tmp_path, "S2B_clear_aoi", 15.0, False, "2024-11-09T05:00:00")]
    monkeypatch.setattr(baker, "_search_items", lambda *a, **k: items)
    boundary = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame({"aoi_id": ["valley"]}, geometry=[AOI_LL], crs="EPSG:4326").to_file(boundary, driver="GeoJSON")

    out = tmp_path / "s2"
    assert baker.main(["--boundary", str(boundary), "--output-dir", str(out)]) == 0
    manifest = json.loads((out / "sentinel_manifest.json").read_text(encoding="utf-8"))
    assert manifest["item_id"] == "S2B_clear_aoi"
    assert manifest["chosen"]["aoi_cloud_fraction"] == 0.0
    assert {c["item_id"]: c["aoi_cloud_fraction"] for c in manifest["candidates"]}["S2A_cloudy_over_aoi"] > 0.9
    assert manifest["notice"].endswith("2024 processed by ESA")
    with rasterio.open(out / "sentinel_utm.tif") as ds:
        assert ds.count == 4 and ds.crs.to_epsg() == 32645 and ds.res == (10.0, 10.0)
        data = ds.read()
    centre = data[:, data.shape[1] // 2, data.shape[2] // 2]
    assert centre == pytest.approx([0.0, 0.05, 0.10, 0.15], abs=1e-5)
    assert np.isnan(data[0, 0, 0])  # outside the boundary


def test_bake_without_covering_scene_refuses(tmp_path, monkeypatch):
    import scripts.bake_sentinel_real as baker

    monkeypatch.setattr(baker, "_search_items", lambda *a, **k: [])
    boundary = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame(geometry=[AOI_LL], crs="EPSG:4326").to_file(boundary, driver="GeoJSON")
    with pytest.raises(RuntimeError, match="allow-synthetic"):
        baker.main(["--boundary", str(boundary), "--output-dir", str(tmp_path / "s2")])
