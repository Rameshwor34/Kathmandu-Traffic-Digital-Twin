"""Tests for the coords conversion module."""

from __future__ import annotations

import math

import pytest

from traffic_twin.coords import (
    PROJECTED_CRS,
    SOURCE_CRS,
    CoordsError,
    lonlat_to_sumo,
    sumo_angle_to_unity_yaw,
    sumo_to_lonlat,
    sumo_to_unity,
    unity_to_sumo,
)

KATHMANDU_LON = 85.3240
KATHMANDU_LAT = 27.7172


def test_source_and_projected_crs_are_configured() -> None:
    assert SOURCE_CRS == "EPSG:4326"
    assert PROJECTED_CRS == "EPSG:32645"


def test_kathmandu_round_trip_error_is_below_centimetre() -> None:
    easting, northing = lonlat_to_sumo(KATHMANDU_LON, KATHMANDU_LAT)
    back_lon, back_lat = sumo_to_lonlat(easting, northing)
    easting2, northing2 = lonlat_to_sumo(back_lon, back_lat)
    error_m = math.hypot(easting2 - easting, northing2 - northing)
    assert error_m <= 0.01, f"round-trip error {error_m} m exceeds 0.01 m"


def test_valley_corners_round_trip_error_is_below_centimetre() -> None:
    corners = [
        (85.20, 27.60),
        (85.50, 27.60),
        (85.50, 27.85),
        (85.20, 27.85),
    ]
    for lon, lat in corners:
        easting, northing = lonlat_to_sumo(lon, lat)
        back_lon, back_lat = sumo_to_lonlat(easting, northing)
        easting2, northing2 = lonlat_to_sumo(back_lon, back_lat)
        error_m = math.hypot(easting2 - easting, northing2 - northing)
        assert error_m <= 0.01, f"round-trip error {error_m} m at ({lon}, {lat})"


def test_lonlat_to_sumo_produces_metres_not_degrees() -> None:
    easting, northing = lonlat_to_sumo(KATHMANDU_LON, KATHMANDU_LAT)
    assert easting > 1000, "projected easting must be in metres, not degrees"
    assert northing > 1000, "projected northing must be in metres, not degrees"


def test_sumo_to_unity_is_identity() -> None:
    easting, northing = 123456.789, 987654.321
    unity_x, unity_z = sumo_to_unity(easting, northing)
    assert unity_x == easting
    assert unity_z == northing


def test_unity_to_sumo_is_identity() -> None:
    unity_x, unity_z = 123456.789, 987654.321
    easting, northing = unity_to_sumo(unity_x, unity_z)
    assert easting == unity_x
    assert northing == unity_z


def test_sumo_unity_round_trip_is_exact() -> None:
    easting, northing = 123456.789, 987654.321
    unity_x, unity_z = sumo_to_unity(easting, northing)
    back_e, back_n = unity_to_sumo(unity_x, unity_z)
    assert back_e == easting
    assert back_n == northing


def test_sumo_angle_equals_unity_yaw() -> None:
    # SUMO angle is degrees clockwise from north; Unity yaw matches directly.
    assert sumo_angle_to_unity_yaw(0.0) == 0.0
    assert sumo_angle_to_unity_yaw(90.0) == 90.0
    assert sumo_angle_to_unity_yaw(180.0) == 180.0
    assert sumo_angle_to_unity_yaw(270.0) == 270.0


def test_supported_inputs_return_floats() -> None:
    easting, northing = lonlat_to_sumo(KATHMANDU_LON, KATHMANDU_LAT)
    assert isinstance(easting, float)
    assert isinstance(northing, float)
    lon, lat = sumo_to_lonlat(easting, northing)
    assert isinstance(lon, float)
    assert isinstance(lat, float)


def test_corridor_field_sites_against_sumolib() -> None:
    """S6 uses a local offset. The coordinate helpers return unshifted UTM."""
    sumolib = pytest.importorskip("sumolib")
    network = sumolib.net.Net()
    network.setLocation(
        "-326888.94,-3053273.29", "6584.52,12923.46,8590.48,13858.99",
        "85.245103,27.593120,85.481771,27.776612",
        "+proj=utm +zone=45 +ellps=WGS84 +datum=WGS84 +units=m +no_defs",
    )
    dx, dy = network.getLocationOffset()
    # Junction centres from the frozen S6 network, independent of the local asset cache.
    for x, y in ((7672.90, 13338.39), (7026.96, 13345.09)):
        lon, lat = network.convertXY2LonLat(x, y)
        east, north = lonlat_to_sumo(lon, lat)
        assert math.hypot(east + dx - x, north + dy - y) < 0.01
        back = sumo_to_lonlat(x - dx, y - dy)
        assert math.dist(network.convertLonLat2XY(*back), (x, y)) < 0.01


def test_invalid_crs_raises_clear_error() -> None:
    from pyproj.exceptions import CRSError

    import traffic_twin.coords as coords

    with pytest.raises((CoordsError, CRSError)):
        coords._transformer("not-a-crs", "EPSG:32645")
