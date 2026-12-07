# Design note: M1-U1 coords module

## Purpose
Single source of truth for CRS conversions between lon/lat (EPSG:4326),
SUMO projected metres (EPSG:32645 UTM zone 45N), and Unity (x=east,
z=north, y=up). SUMO angle is degrees clockwise from north; Unity yaw =
SUMO angle (verified by test + documented example).

## CRS decision
- Source: EPSG:4326 (lon, lat degrees).
- Projected: EPSG:32645 (UTM zone 45N, metres). Kathmandu (~85.3°E,
  27.7°N) lies in UTM zone 45 (84°E–90°E), northern hemisphere. Validity
  asserted by pyproj at import; a wrong CRS fails fast rather than
  silently producing metre-scale garbage.

## Module: src/traffic_twin/coords.py
- `lonlat_to_sumo(lon, lat) -> (easting, northing)` float metres
- `sumo_to_lonlat(easting, northing) -> (lon, lat)` float degrees
- `sumo_to_unity(easting, northing) -> (unity_x, unity_z)` (identity:
  SUMO east -> Unity x, SUMO north -> Unity z)
- `unity_to_sumo(unity_x, unity_z) -> (easting, northing)` (identity)
- Module-level `SOURCE_CRS = "EPSG:4326"`, `PROJECTED_CRS = "EPSG:32645"`
- pyproj.Transformer with `always_xy=True`; always_xy avoids lat/lon order
  bugs. Double precision internally; callers send tile-local floats to
  rendering.

## Tests (tests/test_coords.py)
- Round-trip lonlat -> sumo -> lonlat error ≤ 0.01 m at Kathmandu point
  (85.3240° E, 27.7172° N) and at valley corners.
- sumo <-> unity round-trip is exact (identity), error 0.0 m.
- SUMO angle = Unity yaw example: heading 90° (east) -> Unity yaw 90°.
- sumolib cross-check: if `sumolib` importable, compare
  `lonlat_to_sumo` against `sumolib.coordinates.convertLonlatToXY` with
  the net offset; otherwise `pytest.skip("sumolib unavailable: SUMO not installed")`.

## Honesty
No sumolib cross-check can pass on this machine (SUMO absent). That test is
skipped with an explicit reason, never passed silently.
