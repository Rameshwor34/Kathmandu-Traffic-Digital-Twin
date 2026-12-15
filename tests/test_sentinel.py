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
    OFFSET_EVIDENCE_URL, SceneScore, aoi_cloud_fraction, asset_key, asset_scale_offset,
    check_reflectance_physical, choose_scene, effective_scale_offset, negative_fractions,
    processing_baseline_at_least, to_reflectance)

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


def test_earth_search_offset_is_not_applied_twice():
    assert processing_baseline_at_least("05.11") and processing_baseline_at_least("04.00")
    assert not processing_baseline_at_least("03.01") and not processing_baseline_at_least(None)
    scale, offset, note = effective_scale_offset(0.0001, -0.1, "sentinel-2-l2a", "05.11")
    assert (scale, offset) == (0.0001, 0.0) and OFFSET_EVIDENCE_URL in note
    # Older baselines, other collections, or no published offset keep the STAC values.
    assert effective_scale_offset(0.0001, -0.1, "sentinel-2-l2a", "03.01")[:2] == (0.0001, -0.1)
    assert effective_scale_offset(0.0001, -0.1, "sentinel-2-c1-l2a", "05.11")[:2] == (0.0001, -0.1)
    assert effective_scale_offset(0.0001, 0.0, "sentinel-2-l2a", "05.11")[:2] == (0.0001, 0.0)


def test_physical_check_rejects_double_offset_reflectance():
    rng = np.random.default_rng(1)
    dn = rng.integers(500, 3000, size=(4, 50, 50)).astype("float32")
    good = dn * 1e-4
    good[:, 0, 0] = np.nan
    assert negative_fractions(good, "ABCD") == {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.0}
    assert check_reflectance_physical(good, "ABCD")["A"] == 0.0
    with pytest.raises(ValueError, match="implausible reflectance"):
        check_reflectance_physical(good - 0.1, "ABCD")  # the S4 bug: offset applied twice
    empty = np.full((1, 3, 3), np.nan, dtype="float32")
    with pytest.raises(ValueError):
        check_reflectance_physical(empty, "A")


# --- bake script end to end with a fake STAC item list -------------------------------

def _write_utm(path: Path, data: np.ndarray, west: float, north: float, res: float) -> str:
    profile = {"driver": "GTiff", "dtype": str(data.dtype), "count": 1, "width": data.shape[1],
               "height": data.shape[0], "crs": "EPSG:32645", "transform": from_origin(west, north, res, res),
               "nodata": 0}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return str(path)


# Harmonized Earth Search DN (offset already removed): reflectance = DN * 1e-4.
FAKE_DN = (800, 1000, 1200, 2500)
FAKE_REFLECTANCE = [0.08, 0.10, 0.12, 0.25]


def _fake_item(tmp_path: Path, name: str, scene_cloud: float, cloud_over_aoi: bool, when: str,
               baseline: str = "05.10"):
    x0, y0, x1, y1 = (*TO_UTM.transform(*SCENE_LL.bounds[:2]), *TO_UTM.transform(*SCENE_LL.bounds[2:]))
    west, north = float(np.floor(x0 / 20) * 20), float(np.ceil(y1 / 20) * 20)
    cols, rows = int((x1 - west) / 10) + 2, int((north - y0) / 10) + 2
    assets = {}
    for i, (band, key) in enumerate((("B02", "blue"), ("B03", "green"), ("B04", "red"), ("B08", "nir"))):
        dn = np.full((rows, cols), FAKE_DN[i], dtype="uint16")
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
                                       "s2:processing_baseline": baseline},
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
    assert centre == pytest.approx(FAKE_REFLECTANCE, abs=1e-5)
    assert all(b["stac_offset"] == -0.1 and b["offset"] == 0.0 for b in manifest["bands"])
    assert manifest["negative_fraction"] == {"B02": 0.0, "B03": 0.0, "B04": 0.0, "B08": 0.0}
    assert np.isnan(data[0, 0, 0])  # outside the boundary


def test_bake_without_covering_scene_refuses(tmp_path, monkeypatch):
    import scripts.bake_sentinel_real as baker

    monkeypatch.setattr(baker, "_search_items", lambda *a, **k: [])
    boundary = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame(geometry=[AOI_LL], crs="EPSG:4326").to_file(boundary, driver="GeoJSON")
    with pytest.raises(RuntimeError, match="allow-synthetic"):
        baker.main(["--boundary", str(boundary), "--output-dir", str(tmp_path / "s2")])


def test_bake_refuses_physically_implausible_reflectance(tmp_path, monkeypatch):
    import scripts.bake_sentinel_real as baker

    # A pre-04.00 baseline keeps the published -0.1 offset; with harmonized DN that
    # yields negative blue reflectance everywhere, which the bake must refuse.
    items = [_fake_item(tmp_path, "S2B_old_baseline", 1.0, False, "2024-11-09T05:00:00", baseline="03.01")]
    monkeypatch.setattr(baker, "_search_items", lambda *a, **k: items)
    boundary = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame({"aoi_id": ["valley"]}, geometry=[AOI_LL], crs="EPSG:4326").to_file(boundary, driver="GeoJSON")
    with pytest.raises(ValueError, match="implausible reflectance"):
        baker.main(["--boundary", str(boundary), "--output-dir", str(tmp_path / "s2")])
    assert not (tmp_path / "s2" / "sentinel_utm.tif").exists()
