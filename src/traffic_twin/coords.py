"""Coordinate conversions between lon/lat, SUMO metres, and Unity.

Source CRS: EPSG:4326 (lon, lat degrees).
Working projected CRS: EPSG:32645 (UTM zone 45N, metres). Kathmandu
(~85.3 deg E, 27.7 deg N) lies in UTM zone 45 (84 deg E - 90 deg E),
northern hemisphere, so EPSG:32645 is the correct projected CRS for the
study area. Validity is asserted by pyproj at import; a wrong CRS fails
fast rather than silently producing metre-scale garbage.

Unity convention: x = east, z = north, y = up. SUMO angle is degrees
clockwise from north, so Unity yaw equals SUMO angle (see
sumo_angle_to_unity_yaw).
"""

from __future__ import annotations

SOURCE_CRS = "EPSG:4326"
PROJECTED_CRS = "EPSG:32645"


class CoordsError(ValueError):
    """Raised when a coordinate conversion cannot be performed."""


def _transformer(source_crs: str, target_crs: str):
    from pyproj import CRS, Transformer
    from pyproj.exceptions import CRSError

    try:
        source = CRS.from_user_input(source_crs)
        target = CRS.from_user_input(target_crs)
    except (CRSError, TypeError, ValueError) as exc:
        raise CoordsError(f"could not parse CRS values: {exc}") from exc
    return Transformer.from_crs(source, target, always_xy=True)


# Module-level transformers assert CRS validity on first import (fail fast).
_to_sumo = _transformer(SOURCE_CRS, PROJECTED_CRS)
_to_lonlat = _transformer(PROJECTED_CRS, SOURCE_CRS)


def lonlat_to_sumo(lon: float, lat: float) -> tuple[float, float]:
    """Convert longitude/latitude (degrees) to SUMO easting/northing (metres)."""
    easting, northing = _to_sumo.transform(float(lon), float(lat))
    return float(easting), float(northing)


def sumo_to_lonlat(easting: float, northing: float) -> tuple[float, float]:
    """Convert SUMO easting/northing (metres) to longitude/latitude (degrees)."""
    lon, lat = _to_lonlat.transform(float(easting), float(northing))
    return float(lon), float(lat)


def sumo_to_unity(easting: float, northing: float) -> tuple[float, float]:
    """Convert SUMO (east, north) metres to Unity (x, z).

    Unity x = east, Unity z = north, so this is the identity mapping in
    double precision. Callers send tile-local floats to rendering.
    """
    return float(easting), float(northing)


def unity_to_sumo(unity_x: float, unity_z: float) -> tuple[float, float]:
    """Convert Unity (x, z) to SUMO (east, north) metres (identity)."""
    return float(unity_x), float(unity_z)


def sumo_angle_to_unity_yaw(sumo_angle_deg: float) -> float:
    """Convert a SUMO heading (degrees clockwise from north) to Unity yaw.

    Unity yaw matches SUMO angle directly, so this is the identity mapping.
    """
    return float(sumo_angle_deg)
