# Design note: M1-U3 valley AOI spec + tiling scheme

## Purpose
Define the Kathmandu study area (AOI) as a `PROPOSED` polygon awaiting user
approval (GATE), plus a reusable tiling scheme and a tile-index generator
tested on synthetic bounds. No real data is downloaded here.

## AOI status
The current pinned scope is Kathmandu Metropolitan City (~49.475 km²,
`configs/network/network.yaml`), explicitly NOT the full Valley. A full
Kathmandu Valley boundary (KVDA/RSLUP ~654.7–721.9 km², or three districts
~899 km²) has no downloadable vector polygon identified yet
(`docs/study-area-review.md`). The AOI proposal below is `PROPOSED` only and
requires explicit user approval before any real extraction (GATE: section 8).

## Tiling scheme
- Tile footprint: square tiles in EPSG:32645 metres, default 1000 m × 1000 m
  (configurable). Small enough to keep per-tile geometry + SUMO sub-network in
  RAM on a 16 GB machine.
- Tile naming: `t<col:04d>_<row:04d>` where col/row are tile-grid indices
  derived from a tile origin (min easting, min northing) and tile size.
- Tile metadata schema (JSON per tile): tile_id, crs (EPSG:32645), tile_size_m,
  origin_easting/northing, bounds [minx,miny,maxx,maxy], edge_count,
  junction_count, net_sha256, scenario_id, generated_at, source_pbf_sha256,
  boundary_sha256.
- Tile index: `tile_index.json` at network root listing every tile id + metadata
  path + status (planned/generated/loaded).

## Module: src/traffic_twin/tiling.py
- `TileGrid(origin_e, origin_n, tile_size_m)` with `tile_id(lon, lat)` / 
  `tile_id_from_easting_northing(e, n)` / `tile_bounds(tile_id)` /
  `tiles_covering(bounds)` / `write_tile_index(path, entries)` /
  `read_tile_index(path)`.
- All arithmetic in double precision; tiles emit float bounds for Unity.

## Tests (tests/test_tiling.py)
- Tile id deterministic for a given lon/lat.
- Round-trip tile_id -> bounds -> contains point.
- tiles_covering returns non-overlapping cover of a synthetic bbox.
- write/read tile_index preserves entries; refuses to overwrite existing file.
- Invalid tile size (<= 0) raises.

## Honesty
Tiling is a deployment/organization concern; it carries no traffic or geographic
claims beyond the CRS transform already validated in M1-U1.
