"""S4: traffic_twin.rasters - reprojection onto the study grid.

Synthetic rasters only (no downloaded data). The key test warps a lon/lat
raster whose value is a linear function of (lon, lat) onto the EPSG:32645
grid and checks cell centres against the exact function: the M13R bakers,
which treated metre bounds as degrees, would fail it by orders of magnitude.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

rasterio = pytest.importorskip("rasterio")
from pyproj import Transformer  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from shapely.geometry import box  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from traffic_twin.rasters import StudyGrid, mask_outside, valid_stats, warp_sources, write_cog  # noqa: E402

TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True)
TO_LL = Transformer.from_crs("EPSG:32645", "EPSG:4326", always_xy=True)


def linear_field(lon, lat):
    return 1000.0 * (lon - 85.0) + 400.0 * (lat - 27.0) + 1200.0


def _write_lonlat_raster(path: Path, west=85.20, north=27.80, size=400, step=0.001,
                         nodata=-32768.0, fill_from_col=None):
    cols = np.arange(size) + 0.5
    rows = np.arange(size) + 0.5
    lon = west + cols * step
    lat = north - rows * step
    data = linear_field(lon[np.newaxis, :], lat[:, np.newaxis]).astype("float32")
    if fill_from_col is not None:
        data[:, fill_from_col:] = nodata
    profile = {"driver": "GTiff", "dtype": "float32", "count": 1, "width": size, "height": size,
               "crs": "EPSG:4326", "transform": from_origin(west, north, step, step), "nodata": nodata}
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return path


def _boundary_utm():
    x0, y0 = TO_UTM.transform(85.25, 27.55)
    x1, y1 = TO_UTM.transform(85.40, 27.75)
    return box(x0, y0, x1, y1)


def test_grid_is_snapped_and_covers_boundary():
    boundary = _boundary_utm()
    grid = StudyGrid.from_boundary(boundary, 30.0)
    gx0, gy0, gx1, gy1 = grid.bounds
    bx0, by0, bx1, by1 = boundary.bounds
    assert gx0 % 30 == 0 and gy1 % 30 == 0
    assert gx0 < bx0 and gy0 < by0 and gx1 > bx1 and gy1 > by1
    assert grid.crs == "EPSG:32645"


def test_lonlat_source_lands_at_the_right_place(tmp_path):
    source = _write_lonlat_raster(tmp_path / "dem_ll.tif")
    grid = StudyGrid.from_boundary(_boundary_utm(), 30.0)
    out = warp_sources([source], grid)

    rng = np.random.default_rng(7)
    checked = 0
    for _ in range(200):
        row, col = int(rng.integers(0, grid.height)), int(rng.integers(0, grid.width))
        if math.isnan(out[row, col]):
            continue
        lon, lat = TO_LL.transform(*grid.xy(row, col))
        assert out[row, col] == pytest.approx(linear_field(lon, lat), abs=0.05)
        checked += 1
    assert checked > 150


def test_later_sources_only_fill_gaps(tmp_path):
    first = _write_lonlat_raster(tmp_path / "a.tif", fill_from_col=150)  # east part is nodata
    second_path = tmp_path / "b.tif"
    _write_lonlat_raster(second_path)
    with rasterio.open(second_path, "r+") as ds:  # constant value to tell sources apart
        ds.write(np.full((ds.height, ds.width), 5.0, dtype="float32"), 1)

    grid = StudyGrid.from_boundary(_boundary_utm(), 30.0)
    out = warp_sources([first, second_path], grid)
    lon_cut = 85.20 + 150 * 0.001
    row = grid.height // 2
    west_col = next(c for c in range(grid.width) if TO_LL.transform(*grid.xy(row, c))[0] < lon_cut - 0.005)
    east_col = next(c for c in range(grid.width - 1, -1, -1)
                    if TO_LL.transform(*grid.xy(row, c))[0] > lon_cut + 0.005 and not math.isnan(out[row, c]))
    lon, lat = TO_LL.transform(*grid.xy(row, west_col))
    assert out[row, west_col] == pytest.approx(linear_field(lon, lat), abs=0.05)
    assert out[row, east_col] == pytest.approx(5.0)


def test_mask_outside_boundary(tmp_path):
    boundary = _boundary_utm()
    grid = StudyGrid.from_boundary(boundary, 30.0, pad_cells=3)
    data = np.ones((grid.height, grid.width), dtype="float32")
    masked = mask_outside(data, grid, boundary)
    assert np.isnan(masked[0, 0]) and np.isnan(masked[-1, -1])
    assert masked[grid.height // 2, grid.width // 2] == 1.0
    stack = mask_outside(np.ones((2, grid.height, grid.width), dtype="float32"), grid, boundary)
    assert np.isnan(stack[1, 0, 0]) and stack[0, grid.height // 2, grid.width // 2] == 1.0


def test_write_cog_roundtrip(tmp_path):
    grid = StudyGrid.from_boundary(_boundary_utm(), 30.0)
    data = np.arange(grid.width * grid.height, dtype="float32").reshape(grid.height, grid.width)
    data[0, 0] = np.nan
    path = tmp_path / "out.tif"
    write_cog(path, data, grid, nodata=float("nan"), descriptions=["elevation_m"], tags={"source": "test"})
    with rasterio.open(path) as ds:
        assert ds.crs.to_epsg() == 32645
        assert ds.transform == grid.transform
        assert ds.descriptions == ("elevation_m",)
        assert ds.tags()["source"] == "test"
        back = ds.read(1)
    assert np.isnan(back[0, 0]) and back[1, 1] == data[1, 1]


def test_valid_stats_ignores_nodata():
    stats = valid_stats(np.array([[np.nan, 1.0], [2.0, 3.0]], dtype="float32"))
    assert stats["valid_cells"] == 3 and stats["min"] == 1.0 and stats["max"] == 3.0
    assert valid_stats(np.full((2, 2), np.nan))["valid_cells"] == 0


# --- bake_dem_real end to end on a local synthetic tile --------------------------

def _boundary_file(tmp_path, west=85.25, south=27.60, east=85.35, north=27.70):
    gpd = pytest.importorskip("geopandas")
    path = tmp_path / "boundary.geojson"
    gpd.GeoDataFrame({"aoi_id": ["valley"]}, geometry=[box(west, south, east, north)], crs="EPSG:4326").to_file(
        path, driver="GeoJSON")
    return path


def test_dem_bake_writes_correct_values_and_manifest(tmp_path):
    import json

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.bake_dem_real import main

    tile = _write_lonlat_raster(tmp_path / "tile.tif", west=85.20, north=27.80, size=300)
    out = tmp_path / "dem"
    assert main(["--boundary", str(_boundary_file(tmp_path)), "--output-dir", str(out),
                 "--tiles", str(tile)]) == 0

    manifest = json.loads((out / "dem_manifest.json").read_text(encoding="utf-8"))
    assert manifest["source"] == "glo30"
    assert manifest["vertical_datum"].startswith("EGM2008")
    assert manifest["elevation_stats_m"]["valid_fraction_inside_boundary"] >= 0.99
    with rasterio.open(out / "dem_utm.tif") as ds:
        assert ds.crs.to_epsg() == 32645 and ds.res == (30.0, 30.0)
        data = ds.read(1)
        T = ds.transform
    rows, cols = np.nonzero(~np.isnan(data))
    for index in range(0, rows.size, max(1, rows.size // 50)):
        r, c = rows[index], cols[index]
        lon, lat = TO_LL.transform(*(T @ (c + 0.5, r + 0.5)))
        assert data[r, c] == pytest.approx(linear_field(lon, lat), abs=0.05)


def test_dem_bake_refuses_incomplete_coverage(tmp_path):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.bake_dem_real import main

    tile = _write_lonlat_raster(tmp_path / "tile.tif", west=85.20, north=27.80, size=300, fill_from_col=120)
    with pytest.raises(RuntimeError, match="inside the boundary have elevation"):
        main(["--boundary", str(_boundary_file(tmp_path)), "--output-dir", str(tmp_path / "dem"),
              "--tiles", str(tile)])
