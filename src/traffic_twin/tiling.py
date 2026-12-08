"""Spatial tiling for the Kathmandu study area.

Tiles are square footprints in EPSG:32645 metres (default 1000 m x 1000 m)
anchored at a configurable tile origin. Tile ids are ``t<col:04d>_<row:04d>``
derived from tile-grid column/row indices. All arithmetic is double precision;
tile bounds are emitted as floats for Unity consumption.

The tiling itself carries no traffic or geographic claims beyond the CRS
transform validated in `traffic_twin.coords`.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from typing import Any, Mapping

from traffic_twin.coords import lonlat_to_sumo

DEFAULT_TILE_SIZE_M = 1000.0


class TilingError(ValueError):
    """Raised when tiling inputs are invalid."""


@dataclass(frozen=True)
class Tile:
    """One tile footprint."""

    tile_id: str
    col: int
    row: int
    min_easting: float
    min_northing: float
    max_easting: float
    max_northing: float
    tile_size_m: float

    def contains(self, easting: float, northing: float) -> bool:
        return (
            self.min_easting <= easting < self.max_easting
            and self.min_northing <= northing < self.max_northing
        )

    def bounds(self) -> tuple[float, float, float, float]:
        return (
            float(self.min_easting),
            float(self.min_northing),
            float(self.max_easting),
            float(self.max_northing),
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "tile_id": self.tile_id,
            "col": self.col,
            "row": self.row,
            "min_easting": round(float(self.min_easting), 3),
            "min_northing": round(float(self.min_northing), 3),
            "max_easting": round(float(self.max_easting), 3),
            "max_northing": round(float(self.max_northing), 3),
            "tile_size_m": float(self.tile_size_m),
        }


@dataclass
class TileGrid:
    """Regular square tile grid over a projected metric CRS."""

    origin_easting: float
    origin_northing: float
    tile_size_m: float = DEFAULT_TILE_SIZE_M

    def __post_init__(self) -> None:
        if not (self.tile_size_m > 0):
            raise TilingError(f"tile_size_m must be positive; got {self.tile_size_m}")
        for name, value in (("origin_easting", self.origin_easting), ("origin_northing", self.origin_northing)):
            if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise TilingError(f"{name} must be a finite number; got {value!r}")

    def _col_row(self, easting: float, northing: float) -> tuple[int, int]:
        col = int((float(easting) - self.origin_easting) // self.tile_size_m)
        row = int((float(northing) - self.origin_northing) // self.tile_size_m)
        return col, row

    def tile_id(self, easting: float, northing: float) -> str:
        col, row = self._col_row(easting, northing)
        return f"t{col:04d}_{row:04d}"

    def tile_id_from_lonlat(self, lon: float, northing_or_lat: float) -> str:
        """Convenience: accept (lon, lat) and project to SUMO metres first."""
        easting, northing = lonlat_to_sumo(float(lon), float(northing_or_lat))
        return self.tile_id(easting, northing)

    def tile_bounds(self, tile_id: str) -> Tile:
        col, row = self._parse_tile_id(tile_id)
        min_e = self.origin_easting + col * self.tile_size_m
        min_n = self.origin_northing + row * self.tile_size_m
        return Tile(
            tile_id=tile_id,
            col=col,
            row=row,
            min_easting=min_e,
            min_northing=min_n,
            max_easting=min_e + self.tile_size_m,
            max_northing=min_n + self.tile_size_m,
            tile_size_m=self.tile_size_m,
        )

    def tiles_covering(
        self, min_easting: float, min_northing: float, max_easting: float, max_northing: float
    ) -> list[Tile]:
        """Return every tile overlapping the given bounds (non-overlapping cover)."""
        if max_easting <= min_easting or max_northing <= min_northing:
            raise TilingError("bounds must have max > min on both axes")
        start_col, start_row = self._col_row(min_easting, min_northing)
        end_col, end_row = self._col_row(
            max_easting - 1e-9, max_northing - 1e-9
        )  # nudge inward so an edge-aligned max is not a new tile
        tiles: list[Tile] = []
        for row in range(start_row, end_row + 1):
            for col in range(start_col, end_col + 1):
                tile_id = f"t{col:04d}_{row:04d}"
                tiles.append(self.tile_bounds(tile_id))
        return tiles

    @staticmethod
    def _parse_tile_id(tile_id: str) -> tuple[int, int]:
        parts = tile_id.split("_")
        if len(parts) != 2 or not parts[0].startswith("t"):
            raise TilingError(f"invalid tile id: {tile_id!r}")
        try:
            col = int(parts[0][1:])
            row = int(parts[1])
        except ValueError as exc:
            raise TilingError(f"invalid tile id: {tile_id!r}") from exc
        return col, row


@dataclass
class TileIndex:
    """Manifest of tiles for one network."""

    network_id: str
    crs: str = "EPSG:32645"
    tile_size_m: float = DEFAULT_TILE_SIZE_M
    entries: dict[str, dict[str, Any]] = field(default_factory=dict)

    def add_entry(self, tile_id: str, metadata: Mapping[str, Any]) -> None:
        self.entries[tile_id] = dict(metadata)

    @property
    def tile_count(self) -> int:
        return len(self.entries)

    @property
    def tiles(self) -> dict[str, dict[str, Any]]:
        return self.entries

    def to_dict(self) -> dict[str, Any]:
        return {
            "network_id": self.network_id,
            "crs": self.crs,
            "tile_size_m": self.tile_size_m,
            "tile_count": len(self.entries),
            "tiles": {
                tile_id: metadata for tile_id, metadata in sorted(self.entries.items())
            },
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TileIndex":
        index = cls(
            network_id=str(data["network_id"]),
            crs=str(data.get("crs", "EPSG:32645")),
            tile_size_m=float(data.get("tile_size_m", DEFAULT_TILE_SIZE_M)),
        )
        for tile_id, metadata in data.get("tiles", {}).items():
            index.add_entry(tile_id, dict(metadata))
        return index

    @classmethod
    def from_json(cls, text: str) -> "TileIndex":
        return cls.from_dict(json.loads(text))

    def write_json(self, path: str) -> None:
        from pathlib import Path

        output = Path(path)
        if output.exists():
            raise TilingError(f"refusing to overwrite existing tile index: {output}")
        output.write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def read_json(cls, path: str) -> "TileIndex":
        from pathlib import Path

        return cls.from_json(Path(path).read_text(encoding="utf-8"))


__all__ = [
    "DEFAULT_TILE_SIZE_M",
    "Tile",
    "TileGrid",
    "TileIndex",
    "TilingError",
]
