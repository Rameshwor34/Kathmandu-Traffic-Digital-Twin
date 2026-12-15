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
