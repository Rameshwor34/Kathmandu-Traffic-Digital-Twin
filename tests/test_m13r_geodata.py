"""Tests for M13R real geodata bakers.

These tests use small local fixtures and need no network access.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from shapely.geometry import Polygon, box

import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


# Fixtures

@pytest.fixture
def sample_boundary_geojson(tmp_path: Path) -> Path:
    """Create a small test boundary (1km x 1km in Kathmandu area)."""
    # Kathmandu area bounds in EPSG:4326
    bounds = (85.31, 27.70, 85.32, 27.71)  # ~1km x 1km
    poly = box(*bounds)
    gdf = gpd.GeoDataFrame([{"name": "test"}], geometry=[poly], crs="EPSG:4326")
    path = tmp_path / "test_boundary.geojson"
    gdf.to_file(path, driver="GeoJSON")
    return path


@pytest.fixture
def sample_dem_tif(tmp_path: Path) -> Path:
    """Create a small synthetic DEM for testing."""
    # 100x100 pixels at 30m = 3km x 3km
    width, height = 100, 100
    transform = rasterio.transform.from_bounds(330000, 3060000, 333000, 3063000, width, height)
    
    np.random.seed(42)
    elevation = 1300 + 50 * np.random.randn(height, width)
    
    profile = {
        "driver": "GTiff",
        "dtype": "float32",
        "nodata": -32768,
        "width": width,
        "height": height,
        "count": 1,
        "crs": "EPSG:32645",
        "transform": transform,
        "compress": "lzw",
    }
    
    path = tmp_path / "test_dem.tif"
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(elevation.astype(np.float32), 1)
    return path


@pytest.fixture
def sample_sentinel_tif(tmp_path: Path) -> Path:
    """Create a small synthetic Sentinel-2 4-band image for testing."""
    width, height = 100, 100
    transform = rasterio.transform.from_bounds(330000, 3060000, 333000, 3063000, width, height)
    
    np.random.seed(42)
    bands = []
    base_values = [1000, 1500, 2000, 4000]
    for base in base_values:
        data = base + 100 * np.random.randn(height, width)
        data = np.clip(data, 0, 10000).astype(np.uint16)
        bands.append(data)
    
    profile = {
        "driver": "GTiff",
        "dtype": "uint16",
        "nodata": 0,
        "width": width,
        "height": height,
        "count": 4,
        "crs": "EPSG:32645",
        "transform": transform,
        "compress": "lzw",
    }
    
    path = tmp_path / "test_sentinel.tif"
    with rasterio.open(path, "w", **profile) as dst:
        for i, data in enumerate(bands):
            dst.write(data, i + 1)
            dst.set_band_description(i + 1, ["B02", "B03", "B04", "B08"][i])
    return path


@pytest.fixture
def sample_buildings_gdf() -> gpd.GeoDataFrame:
    """Create a small buildings GeoDataFrame for testing."""
    # Create a few building polygons in EPSG:32645
    polys = [
        Polygon([(330100, 3060100), (330150, 3060100), (330150, 3060150), (330100, 3060150)]),
        Polygon([(330200, 3060200), (330280, 3060200), (330280, 3060280), (330200, 3060280)]),
        Polygon([(330300, 3060300), (330350, 3060300), (330350, 3060350), (330300, 3060350)]),
    ]
    gdf = gpd.GeoDataFrame({
        "osm_id": ["123", "456", "789"],
        "building": ["yes", "residential", "commercial"],
        "building_levels": ["2", "3", "5"],
        "height": ["6", None, "20"],
    }, geometry=polys, crs="EPSG:32645")
    return gdf


# Tests for DEM baker

class TestBakeDemReal:
    """Tests for bake_dem_real.py using local fixtures."""
    
    def test_synthetic_fallback_creates_cog(self, sample_boundary_geojson, tmp_path):
        """Test that --allow-synthetic creates a valid COG."""
        from scripts.bake_dem_real import _create_synthetic_dem
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        
        output_dir = tmp_path / "dem_out"
        metadata = _create_synthetic_dem(boundary_utm, output_dir, resolution=30.0)
        
        # Verify output exists and is valid COG
        assert Path(metadata["path"]).exists()
        assert metadata["size_bytes"] > 0
        assert metadata["crs"] == "EPSG:32645"
        assert metadata["dtype"] == "float32"
        assert metadata["nodata"] == -32768.0
        
        # Verify it's readable as COG
        with rasterio.open(metadata["path"]) as src:
            assert src.driver in ("COG", "GTiff"), f"Expected COG or GTiff driver, got {src.driver}"
            assert src.crs == CRS.from_epsg(32645)
            assert src.count == 1
            assert src.width > 0
            assert src.height > 0
    
    def test_manifest_contains_required_fields(self, sample_boundary_geojson, tmp_path):
        """Test that manifest has all required fields."""
        from scripts.bake_dem_real import _create_synthetic_dem
        import hashlib
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        
        output_dir = tmp_path / "dem_out"
        metadata = _create_synthetic_dem(boundary_utm, output_dir, resolution=30.0)
        
        # Check manifest fields
        required_fields = ["path", "crs", "bounds", "width", "height", "dtype", "nodata", "sha256", "size_bytes"]
        for field in required_fields:
            assert field in metadata, f"Missing field: {field}"
        
        # Verify SHA256 matches
        def _sha256_file(path: Path) -> str:
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        
        assert metadata["sha256"] == _sha256_file(Path(metadata["path"]))


# Tests for Sentinel baker

class TestBakeSentinelReal:
    """Tests for bake_sentinel_real.py using local fixtures."""
    
    def test_synthetic_fallback_creates_4band_cog(self, sample_boundary_geojson, tmp_path):
        """Test that --allow-synthetic creates a valid 4-band COG."""
        from scripts.bake_sentinel_real import _create_synthetic_sentinel
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        bounds_4326 = gdf.total_bounds
        
        output_dir = tmp_path / "sentinel_out"
        metadata = _create_synthetic_sentinel(output_dir, boundary_utm, bounds_4326, ["B02", "B03", "B04", "B08"], resolution=10.0)
        
        # Verify output
        assert Path(metadata["path"]).exists()
        assert metadata["size_bytes"] > 0
        assert metadata["crs"] == "EPSG:32645"
        assert metadata["dtype"] == "uint16"
        assert metadata["count"] == 4
        assert metadata["nodata"] == 0.0
        
        # Verify bands
        with rasterio.open(metadata["path"]) as src:
            assert src.driver in ("COG", "GTiff"), f"Expected COG or GTiff driver, got {src.driver}"
            assert src.count == 4
            descriptions = list(src.descriptions)
            assert "B02" in descriptions
            assert "B03" in descriptions
            assert "B04" in descriptions
            assert "B08" in descriptions
    
    def test_resolution_is_10m_for_b02_b03_b04_b08(self, sample_boundary_geojson, tmp_path):
        """Test that output resolution is 10m for native bands."""
        from scripts.bake_sentinel_real import _create_synthetic_sentinel
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        bounds_4326 = gdf.total_bounds
        
        output_dir = tmp_path / "sentinel_out"
        metadata = _create_synthetic_sentinel(output_dir, boundary_utm, bounds_4326, ["B02", "B03", "B04", "B08"], resolution=10.0)
        
        with rasterio.open(metadata["path"]) as src:
            # Check resolution from transform
            res_x = src.transform.a
            res_y = -src.transform.e
            # Allow small tolerance due to boundary alignment
            assert abs(res_x - 10.0) < 0.1, f"Expected ~10m resolution, got {res_x}"
            assert abs(res_y - 10.0) < 0.1, f"Expected ~10m resolution, got {res_y}"


# Tests for Buildings baker

class TestBakeBuildingsReal:
    """Tests for bake_buildings_real.py using local fixtures."""
    
    def test_height_parsing(self):
        """Test _parse_height handles various formats."""
        from scripts.bake_buildings_real import _parse_height
        
        assert _parse_height("10") == 10.0
        assert _parse_height("10.5") == 10.5
        assert _parse_height("10m") == 10.0
        assert _parse_height("10 meters") == 10.0
        # 32.8ft = 32.8 * 0.3048 = 9.99744 ≈ 10.0
        assert abs(_parse_height("32.8ft") - 10.0) < 0.01
        assert _parse_height("32.8 feet") == pytest.approx(10.0, rel=0.01)
        assert _parse_height(None) is None
        assert _parse_height("") is None
        assert _parse_height("invalid") is None
    
    def test_levels_parsing(self):
        """Test _parse_levels handles various formats."""
        from scripts.bake_buildings_real import _parse_levels
        
        assert _parse_levels("2") == 2
        assert _parse_levels("2.0") == 2
        assert _parse_levels("3") == 3
        assert _parse_levels(None) is None
        assert _parse_levels("") is None
        assert _parse_levels("invalid") is None
    
    def test_height_estimation(self):
        """Test _estimate_height returns correct source."""
        from scripts.bake_buildings_real import _estimate_height
        
        # With levels -> levels_x3
        h, src = _estimate_height("yes", 3)
        assert h == 9.0
        assert src == "levels_x3"
        
        # Without levels, known class -> class_default
        h, src = _estimate_height("residential", None)
        assert h == 3.0
        assert src == "class_default"
        
        h, src = _estimate_height("commercial", None)
        assert h == 4.0
        assert src == "class_default"
        
        # Unknown class -> global_default
        h, src = _estimate_height("unknown_type", None)
        assert h == 3.0
        assert src == "global_default"
    
    def test_add_height_attributes(self, sample_buildings_gdf):
        """Test _add_height_attributes adds required columns."""
        from scripts.bake_buildings_real import _add_height_attributes
        
        gdf, coverage = _add_height_attributes(sample_buildings_gdf)
        
        # Check new columns exist
        assert "height_parsed" in gdf.columns
        assert "levels_parsed" in gdf.columns
        assert "render_height_m" in gdf.columns
        assert "height_source" in gdf.columns
        
        # Check values
        assert gdf.loc[0, "height_parsed"] == 6.0  # "6" -> 6.0
        assert gdf.loc[1, "height_parsed"] is None or (isinstance(gdf.loc[1, "height_parsed"], float) and np.isnan(gdf.loc[1, "height_parsed"]))  # None -> None/NaN
        assert gdf.loc[2, "height_parsed"] == 20.0  # "20" -> 20.0
        
        assert gdf.loc[0, "levels_parsed"] == 2
        assert gdf.loc[1, "levels_parsed"] == 3
        assert gdf.loc[2, "levels_parsed"] == 5
        
        # Check height sources
        assert gdf.loc[0, "height_source"] == "osm_height"  # has height
        assert gdf.loc[1, "height_source"] == "levels_x3"  # has levels
        assert gdf.loc[2, "height_source"] == "osm_height"  # has height
        
        # Check render heights
        assert gdf.loc[0, "render_height_m"] == 6.0
        assert gdf.loc[1, "render_height_m"] == 9.0  # 3 levels * 3
        assert gdf.loc[2, "render_height_m"] == 20.0
        
        # Check coverage
        assert coverage["total"] == 3
        assert coverage["osm_height"] == 2
        assert coverage["levels_x3"] == 1
        assert coverage["estimated_pct"] == pytest.approx(33.3, rel=0.1)
    
    def test_synthetic_fallback_creates_parquet(self, sample_boundary_geojson, tmp_path):
        """Test that --allow-synthetic creates valid GeoParquet."""
        from scripts.bake_buildings_real import _create_synthetic_buildings
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        
        buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm, count=10)
        
        assert len(buildings_gdf) == 10
        assert buildings_gdf.crs == "EPSG:32645"
        assert "render_height_m" in buildings_gdf.columns
        assert "height_source" in buildings_gdf.columns
        assert all(buildings_gdf["height_source"] == "global_default")
        
        # Write and read back
        parquet_path = tmp_path / "test_buildings.parquet"
        buildings_gdf.to_parquet(parquet_path, compression="zstd")
        assert parquet_path.exists()
        
        read_back = gpd.read_parquet(parquet_path)
        assert len(read_back) == 10
        assert "render_height_m" in read_back.columns


# Tests for manifest structure

class TestManifestStructure:
    """Tests that manifests have correct structure."""
    
    def test_dem_manifest_structure(self, sample_boundary_geojson, tmp_path):
        from scripts.bake_dem_real import _create_synthetic_dem
        import subprocess
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        
        output_dir = tmp_path / "dem_out"
        metadata = _create_synthetic_dem(boundary_utm, output_dir, resolution=30.0)
        
        manifest = {
            "stage": "bake_dem_real",
            "source": "synthetic-placeholder",
            "note": "SYNTHETIC DEM - for testing",
            "boundary": str(sample_boundary_geojson),
            "boundary_sha256": "dummy",
            "resolution_m": 30.0,
            "output_crs": "EPSG:32645",
            "output": metadata,
            "git_revision": "test",
            "completed_at_utc": "2024-01-01T00:00:00Z",
        }
        
        # Verify manifest is JSON serializable
        json_str = json.dumps(manifest, indent=2)
        assert "synthetic-placeholder" in json_str
        assert "EPSG:32645" in json_str
    
    def test_sentinel_manifest_structure(self, sample_boundary_geojson, tmp_path):
        from scripts.bake_sentinel_real import _create_synthetic_sentinel
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        bounds_4326 = gdf.total_bounds
        
        output_dir = tmp_path / "sentinel_out"
        metadata = _create_synthetic_sentinel(output_dir, boundary_utm, bounds_4326, ["B02", "B03", "B04", "B08"], resolution=10.0)
        
        manifest = {
            "stage": "bake_sentinel_real",
            "source": "synthetic-placeholder",
            "note": "SYNTHETIC Sentinel-2 - for testing",
            "boundary": str(sample_boundary_geojson),
            "boundary_sha256": "dummy",
            "resolution_m": 10.0,
            "bands": ["B02", "B03", "B04", "B08"],
            "output_crs": "EPSG:32645",
            "output": metadata,
            "git_revision": "test",
            "completed_at_utc": "2024-01-01T00:00:00Z",
        }
        
        json_str = json.dumps(manifest, indent=2)
        assert "synthetic-placeholder" in json_str
        assert "B02" in json_str
        assert "EPSG:32645" in json_str
    
    def test_buildings_manifest_structure(self, sample_boundary_geojson, tmp_path):
        from scripts.bake_buildings_real import _create_synthetic_buildings
        
        gdf = gpd.read_file(sample_boundary_geojson)
        boundary_geom = gdf.geometry.union_all()
        import pyproj
        from shapely.ops import transform
        project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
        boundary_utm = transform(project, boundary_geom)
        
        buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm, count=5)
        
        parquet_path = tmp_path / "buildings.parquet"
        buildings_gdf.to_parquet(parquet_path, compression="zstd")
        
        import hashlib
        def _sha256_file(path: Path) -> str:
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
            return digest.hexdigest()
        
        manifest = {
            "stage": "bake_buildings_real",
            "source": "synthetic-placeholder",
            "note": "SYNTHETIC buildings - for testing",
            "pbf": "dummy",
            "pbf_sha256": None,
            "pbf_url": "https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf",
            "pbf_date": "2024-11-28",
            "boundary": str(sample_boundary_geojson),
            "boundary_sha256": "dummy",
            "output_crs": "EPSG:32645",
            "outputs": {
                "parquet": {
                    "path": str(parquet_path),
                    "sha256": _sha256_file(parquet_path),
                    "size_bytes": parquet_path.stat().st_size,
                },
            },
            "stats": {
                "count": len(buildings_gdf),
                "area_m2_sum": float(buildings_gdf.geometry.area.sum()),
                "height_coverage": {
                    "osm_height": 0,
                    "levels_x3": 0,
                    "class_default": 0,
                    "global_default": len(buildings_gdf),
                    "total": len(buildings_gdf),
                    "estimated_pct": 100.0,
                },
            },
            "git_revision": "test",
            "completed_at_utc": "2024-01-01T00:00:00Z",
        }
        
        json_str = json.dumps(manifest, indent=2)
        assert "synthetic-placeholder" in json_str
        assert "height_coverage" in json_str
        assert "estimated_pct" in json_str


# Integration test for CLI

class TestCLI:
    """Test CLI argument parsing."""
    
    def test_dem_real_cli_help(self):
        import subprocess
        result = subprocess.run([
            sys.executable, str(ROOT / "scripts" / "bake_dem_real.py"), "--help"
        ], capture_output=True, text=True, cwd=ROOT)
        assert result.returncode == 0
        assert "--allow-synthetic" in result.stdout
        assert "--boundary" in result.stdout
        assert "--output-dir" in result.stdout
    
    def test_sentinel_real_cli_help(self):
        import subprocess
        result = subprocess.run([
            sys.executable, str(ROOT / "scripts" / "bake_sentinel_real.py"), "--help"
        ], capture_output=True, text=True, cwd=ROOT)
        assert result.returncode == 0
        assert "--allow-synthetic" in result.stdout
        assert "--boundary" in result.stdout
        assert "--output-dir" in result.stdout
        assert "--resolution" in result.stdout
    
    def test_buildings_real_cli_help(self):
        import subprocess
        result = subprocess.run([
            sys.executable, str(ROOT / "scripts" / "bake_buildings_real.py"), "--help"
        ], capture_output=True, text=True, cwd=ROOT)
        assert result.returncode == 0
        assert "--allow-synthetic" in result.stdout
        assert "--boundary" in result.stdout
        assert "--pbf" in result.stdout
        assert "--output-dir" in result.stdout


if __name__ == "__main__":
    pytest.main([__file__, "-v"])