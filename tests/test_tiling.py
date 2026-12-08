"""Tests for the tiling module."""

from __future__ import annotations

import pytest

from traffic_twin.coords import lonlat_to_sumo
from traffic_twin.tiling import (
    DEFAULT_TILE_SIZE_M,
    Tile,
    TileGrid,
    TileIndex,
    TilingError,
)

KATHMANDU_LON = 85.3240
KATHMANDU_LAT = 27.7172


def test_default_tile_size() -> None:
    assert DEFAULT_TILE_SIZE_M == 1000.0


def test_tile_grid_tile_id_deterministic() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=1000.0)
    assert grid.tile_id(500.0, 500.0) == "t0000_0000"
    assert grid.tile_id(1500.0, 500.0) == "t0001_0000"
    assert grid.tile_id(500.0, 1500.0) == "t0000_0001"
    assert grid.tile_id(-500.0, -500.0) == "t-001_-001"


def test_tile_id_from_lonlat_projects_first() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=1000.0)
    easting, northing = lonlat_to_sumo(KATHMANDU_LON, KATHMANDU_LAT)
    expected = grid.tile_id(easting, northing)
    assert grid.tile_id_from_lonlat(KATHMANDU_LON, KATHMANDU_LAT) == expected


def test_tile_bounds_round_trip_contains_point() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=1000.0)
    tile = grid.tile_bounds("t0002_0003")
    assert tile.col == 2
    assert tile.row == 3
    assert tile.min_easting == 2000.0
    assert tile.min_northing == 3000.0
    assert tile.max_easting == 3000.0
    assert tile.max_northing == 4000.0
    assert tile.contains(2500.0, 3500.0)
    assert not tile.contains(3000.0, 3500.0)  # upper bound exclusive
    assert not tile.contains(2000.0, 4000.0)


def test_tile_bounds_invalid_id_raises() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0)
    with pytest.raises(TilingError):
        grid.tile_bounds("bogus")
    # truly malformed (missing the leading 't' or non-numeric grid indices):
    with pytest.raises(TilingError):
        grid.tile_bounds("tile_1")
    with pytest.raises(TilingError):
        grid.tile_bounds("txx_0")


def test_tiles_covering_returns_non_overlapping_cover() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=1000.0)
    tiles = grid.tiles_covering(250.0, 250.0, 2250.0, 2250.0)
    ids = [t.tile_id for t in tiles]
    assert ids == [
        "t0000_0000",
        "t0001_0000",
        "t0002_0000",
        "t0000_0001",
        "t0001_0001",
        "t0002_0001",
        "t0000_0002",
        "t0001_0002",
        "t0002_0002",
    ]
    # non-overlapping interiors
    for i, a in enumerate(tiles):
        for b in tiles[i + 1 :]:
            assert not (
                a.min_easting < b.max_easting
                and a.max_easting > b.min_easting
                and a.min_northing < b.max_northing
                and a.max_northing > b.min_northing
            )


def test_tiles_covering_edge_aligned_max_not_new_tile() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=1000.0)
    tiles = grid.tiles_covering(0.0, 0.0, 1000.0, 1000.0)
    assert [t.tile_id for t in tiles] == ["t0000_0000"]


def test_tiles_covering_invalid_bounds_raises() -> None:
    grid = TileGrid(origin_easting=0.0, origin_northing=0.0)
    with pytest.raises(TilingError):
        grid.tiles_covering(1000.0, 0.0, 0.0, 1000.0)
    with pytest.raises(TilingError):
        grid.tiles_covering(0.0, 1000.0, 1000.0, 0.0)


def test_tile_grid_invalid_size_raises() -> None:
    with pytest.raises(TilingError):
        TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=0.0)
    with pytest.raises(TilingError):
        TileGrid(origin_easting=0.0, origin_northing=0.0, tile_size_m=-1.0)


def test_tile_index_json_round_trip() -> None:
    index = TileIndex(network_id="net-pilot", tile_size_m=500.0)
    index.add_entry(
        "t0000_0000",
        {
            "bounds": [0.0, 0.0, 500.0, 500.0],
            "edge_count": 12,
            "junction_count": 7,
            "status": "planned",
        },
    )
    index.add_entry(
        "t0001_0000",
        {
            "bounds": [500.0, 0.0, 1000.0, 500.0],
            "edge_count": 9,
            "junction_count": 5,
            "status": "generated",
        },
    )

    restored = TileIndex.from_json(index.to_json())
    assert restored.network_id == "net-pilot"
    assert restored.tile_count == 2
    assert restored.tiles["t0000_0000"]["edge_count"] == 12
    assert restored.tiles["t0001_0000"]["status"] == "generated"


def test_tile_index_write_refuses_to_overwrite(tmp_path) -> None:
    target = tmp_path / "tile_index.json"
    target.write_text("stale\n", encoding="utf-8")
    index = TileIndex(network_id="net-pilot")
    with pytest.raises(TilingError):
        index.write_json(str(target))


def test_tile_grid_origin_must_be_finite() -> None:
    with pytest.raises(TilingError):
        TileGrid(origin_easting=float("nan"), origin_northing=0.0)
    with pytest.raises(TilingError):
        TileGrid(origin_easting=0.0, origin_northing=float("inf"))


def test_tile_as_dict_rounds_to_millimetres() -> None:
    grid = TileGrid(origin_easting=123.456789, origin_northing=987.654321, tile_size_m=100.0)
    tile = grid.tile_bounds("t0000_0000")
    d = tile.as_dict()
    assert d["min_easting"] == 123.457
    assert d["min_northing"] == 987.654
