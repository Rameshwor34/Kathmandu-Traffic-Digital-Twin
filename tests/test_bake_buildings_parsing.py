"""Regression tests for OSM height/levels parsing in scripts/bake_buildings_real.py.

GeoPandas hands tag columns to ``_parse_height``/``_parse_levels`` as mixed
objects: strings for present tags, ``float('nan')`` for missing ones, and
NumPy or Python numbers when a column was inferred as numeric. Before the
S2 fix, ``_parse_levels(nan)`` raised AttributeError, numeric levels were
called with ``.strip()``, and malformed strings such as ``"1.2.3m"`` raised
ValueError, any of which aborted a real (non-synthetic) buildings bake.

All inputs here are hand-written fixtures; no OSM data is read.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("geopandas")
pytest.importorskip("pyproj")
pytest.importorskip("shapely")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.bake_buildings_real import (  # noqa: E402
    _add_height_attributes,
    _parse_height,
    _parse_levels,
)


# --- _parse_height -----------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10", 10.0),
        ("10.5", 10.5),
        (" 12 ", 12.0),
        ("10m", 10.0),
        ("10 m", 10.0),
        ("10 meter", 10.0),
        ("10 meters", 10.0),
        ("10 metres", 10.0),
        ("10M", 10.0),
        ("32.8ft", 32.8 * 0.3048),
        ("32.8 feet", 32.8 * 0.3048),
        (".5", 0.5),
    ],
)
def test_parse_height_strings(raw, expected):
    assert _parse_height(raw) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (10, 10.0),
        (10.5, 10.5),
        (np.int64(7), 7.0),
        (np.int32(7), 7.0),
        (np.float64(12.25), 12.25),
        (np.float32(3.5), 3.5),
    ],
)
def test_parse_height_numeric_scalars(raw, expected):
    result = _parse_height(raw)
    assert isinstance(result, float)
    assert result == pytest.approx(expected)


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "   ",
        "invalid",
        "tall",
        "1.2.3",
        "1.2.3m",
        "10 km",
        "nan",
        "inf",
        "-inf",
        "-5",
        "0",
        float("nan"),
        np.nan,
        np.float32("nan"),
        float("inf"),
        -float("inf"),
        -3.0,
        0,
        True,
        False,
        np.bool_(True),
    ],
)
def test_parse_height_rejects_missing_invalid_and_nonpositive(raw):
    assert _parse_height(raw) is None


# --- _parse_levels -----------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2", 2),
        ("2.0", 2),
        (" 3 ", 3),
        ("0", 0),
        ("2.7", 2),
        (3, 3),
        (3.0, 3),
        (np.int64(4), 4),
        (np.int32(4), 4),
        (np.float64(5.0), 5),
        (np.float32(6.0), 6),
    ],
)
def test_parse_levels_valid(raw, expected):
    result = _parse_levels(raw)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "raw",
    [
        None,
        "",
        "invalid",
        "two",
        "1.2.3",
        "nan",
        "inf",
        "-1",
        float("nan"),
        np.nan,
        np.float32("nan"),
        float("inf"),
        -float("inf"),
        -1,
        True,
        False,
        np.bool_(False),
    ],
)
def test_parse_levels_rejects_missing_invalid_and_negative(raw):
    assert _parse_levels(raw) is None


def test_parsers_handle_a_mixed_object_column():
    """Mirror the GeoPandas ``.apply`` call on an object column with gaps."""
    heights = ["10", float("nan"), 12.5, np.int64(9), "32.8ft", None, "1.2.3m"]
    levels = ["2", float("nan"), 3, np.float64(4.0), None, "x", "2.0"]

    parsed_heights = [_parse_height(v) for v in heights]
    parsed_levels = [_parse_levels(v) for v in levels]

    assert parsed_heights[0] == 10.0
    assert parsed_heights[1] is None
    assert parsed_heights[2] == 12.5
    assert parsed_heights[3] == 9.0
    assert math.isclose(parsed_heights[4], 32.8 * 0.3048)
    assert parsed_heights[5] is None
    assert parsed_heights[6] is None
    assert parsed_levels == [2, None, 3, 4, None, None, 2]


def test_add_height_attributes_survives_mixed_tag_columns():
    """End-to-end on the real attribute step: HEAD raised ValueError here."""
    gpd = pytest.importorskip("geopandas")
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        {
            "building": ["house", "yes", "commercial", "house"],
            "height": ["10", np.nan, "1.2.3m", np.nan],
            "building_levels": [np.nan, "3", np.nan, 2.0],
        },
        geometry=[box(0, 0, 1, 1)] * 4,
        crs="EPSG:4326",
    )

    out, coverage = _add_height_attributes(gdf)

    assert list(out["height_source"]) == [
        "osm_height",
        "levels_x3",
        "class_default",
        "levels_x3",
    ]
    assert list(out["render_height_m"]) == pytest.approx([10.0, 9.0, 4.0, 6.0])
    assert coverage["osm_height"] == 1
    assert coverage["levels_x3"] == 2
    assert coverage["class_default"] == 1
    assert coverage["total"] == 4
