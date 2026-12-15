"""S4: vector-raster co-registration estimate on synthetic data."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("rasterio")
from shapely.geometry import box  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from traffic_twin.alignment import _shift, estimate_offset, footprint_mask, ndvi  # noqa: E402
from traffic_twin.rasters import StudyGrid  # noqa: E402

GRID = StudyGrid.from_boundary(box(330000, 3060000, 332000, 3062000), 10.0, pad_cells=0)


def _buildings(offset_x=0.0, offset_y=0.0):
    rng = np.random.default_rng(3)
    shapes = []
    for _ in range(60):
        x = 330100 + rng.integers(0, 170) * 10 + offset_x
        y = 3060100 + rng.integers(0, 170) * 10 + offset_y
        shapes.append(box(x, y, x + 30, y + 20))
    return shapes


def _image_from(shapes):
    image = np.full((GRID.height, GRID.width), 0.6, dtype="float32")
    image[footprint_mask(shapes, GRID)] = 0.1
    return image


def test_shift_direction_is_east_and_north():
    mask = np.zeros((5, 5), dtype=bool)
    mask[2, 2] = True
    assert _shift(mask, 1, 0)[2, 3]       # one cell east
    assert _shift(mask, 0, 1)[1, 2]       # one cell north (rows grow southwards)
    assert not _shift(mask, 9, 0).any()   # shifted off the grid


def test_aligned_layers_peak_at_zero():
    shapes = _buildings()
    result = estimate_offset(_image_from(shapes), footprint_mask(shapes, GRID), 10.0)
    assert (result.best_dx_m, result.best_dy_m) == (0.0, 0.0)
    assert result.aligned_within_one_cell
    assert result.best_contrast == pytest.approx(result.contrast_at_zero)


def test_known_misregistration_is_recovered():
    truth = _buildings()
    displaced = [s.__class__(np.asarray(s.exterior.coords) + (20.0, -10.0)) for s in truth]  # vectors 20 m E, 10 m S
    result = estimate_offset(_image_from(truth), footprint_mask(displaced, GRID), 10.0)
    assert (result.best_dx_m, result.best_dy_m) == (-20.0, 10.0)
    assert not result.aligned_within_one_cell


def test_ndvi_and_input_checks():
    out = ndvi(np.array([0.1, 0.0], dtype="float32"), np.array([0.3, 0.0], dtype="float32"))
    assert out[0] == pytest.approx(0.5) and np.isnan(out[1])
    with pytest.raises(ValueError):
        estimate_offset(np.zeros((3, 3)), np.zeros((3, 3), dtype=bool), 10.0)


def test_ndvi_is_bounded_for_dark_and_negative_reflectance():
    # Regression (S4): L2A offset -0.1 makes dark cells slightly negative; the raw
    # ratio for red=-0.0099, nir=0.01 is ~199 and dominated the offset contrast.
    red = np.array([-0.0099, 0.004, 0.05, 0.08, np.nan], dtype="float32")
    nir = np.array([0.0100, 0.006, -0.01, 0.40, 0.3], dtype="float32")
    out = ndvi(red, nir)
    assert np.isnan(out[0]) and np.isnan(out[1]) and np.isnan(out[2]) and np.isnan(out[4])
    assert out[3] == pytest.approx((0.40 - 0.08) / 0.48, rel=1e-6)
    rng = np.random.default_rng(7)
    r, n = rng.uniform(-0.1, 0.6, 10_000), rng.uniform(-0.1, 0.6, 10_000)
    finite = ndvi(r, n)[np.isfinite(ndvi(r, n))]
    assert finite.size > 0 and finite.min() >= -1.0 and finite.max() <= 1.0


def test_dark_outliers_do_not_move_the_peak():
    rng = np.random.default_rng(3)
    shape = (60, 60)
    buildings = np.zeros(shape, dtype=bool)
    for r0, c0 in [(10, 10), (10, 35), (30, 20), (40, 45), (45, 8)]:
        buildings[r0:r0 + 5, c0:c0 + 6] = True
    red = np.where(buildings, 0.15, 0.05) + rng.normal(0, 0.005, shape)
    nir = np.where(buildings, 0.18, 0.35) + rng.normal(0, 0.005, shape)
    # A few near-zero (shadow/water) cells around buildings, as in the real scene.
    for r, c in [(9, 12), (16, 37), (29, 22), (46, 47)]:
        red[r, c], nir[r, c] = -0.0099, 0.0100
    result = estimate_offset(ndvi(red, nir), buildings, 10.0, max_shift_cells=3)
    assert (result.best_dx_m, result.best_dy_m) == (0.0, 0.0)
    assert -2.0 <= result.best_contrast <= 2.0


def test_overlay_script_end_to_end(tmp_path):
    import json

    gpd = pytest.importorskip("geopandas")
    pytest.importorskip("matplotlib")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.create_alignment_overlay import main
    from traffic_twin.rasters import write_cog

    shapes = _buildings()
    image = _image_from(shapes)                      # NDVI-like 0.6 / 0.1
    red = np.full_like(image, 0.05)
    nir = red * (1 + image) / (1 - image)            # gives NDVI == image
    stack = np.stack([red, red, red, nir]).astype("float32")
    write_cog(tmp_path / "s2.tif", stack, GRID, nodata=float("nan"))
    write_cog(tmp_path / "scl.tif", np.full(image.shape, 4.0, dtype="float32"), GRID, nodata=float("nan"))
    dem_grid = StudyGrid.from_boundary(box(330000, 3060000, 332000, 3062000), 30.0, pad_cells=0)
    dem = np.linspace(1300, 1400, dem_grid.width * dem_grid.height, dtype="float32").reshape(dem_grid.height, dem_grid.width)
    write_cog(tmp_path / "dem.tif", dem, dem_grid, nodata=float("nan"))
    gpd.GeoDataFrame(geometry=shapes, crs="EPSG:32645").to_parquet(tmp_path / "b.parquet")
    gpd.GeoDataFrame(geometry=[box(330000, 3060000, 332000, 3062000)], crs="EPSG:32645").to_file(
        tmp_path / "boundary.geojson", driver="GeoJSON")

    out = tmp_path / "align"
    assert main(["--boundary", str(tmp_path / "boundary.geojson"), "--dem", str(tmp_path / "dem.tif"),
                 "--sentinel", str(tmp_path / "s2.tif"), "--scl", str(tmp_path / "scl.tif"),
                 "--buildings", str(tmp_path / "b.parquet"), "--output-dir", str(out)]) == 0
    report = json.loads((out / "alignment.json").read_text(encoding="utf-8"))
    assert report["co_registration"]["best_dx_m"] == 0.0 and report["co_registration"]["best_dy_m"] == 0.0
    assert report["co_registration"]["aligned_within_one_cell"] is True
    assert (out / "alignment_overlay.png").stat().st_size > 10_000
