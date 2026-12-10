"""Property-style tests for edge-segment stable IDs (ADR 2026-12-10, B5)."""

import pytest

from traffic_twin.stable_ids import (
    StableIdError,
    edge_native_id,
    make_edge_stable_id,
    parse_edge_native_id,
)


def test_deterministic_and_unique_per_segment():
    ids = {
        edge_native_id(way, direction, segment)
        for way in (101, 102)
        for direction in ("fwd", "rev")
        for segment in range(4)
    }
    assert len(ids) == 16
    assert edge_native_id(101, "fwd", 0) == edge_native_id("101", "fwd", 0) == "101:fwd:0"


@pytest.mark.parametrize(
    ("way", "direction", "segment"),
    [(1, "fwd", 0), (987654321, "rev", 17), ("42", "fwd", 3)],
)
def test_round_trip(way, direction, segment):
    native = edge_native_id(way, direction, segment)
    assert parse_edge_native_id(native) == (str(way), direction, segment)


def test_full_stable_id_round_trip():
    stable = make_edge_stable_id(555, "rev", 2)
    assert stable.to_string() == "f8:edge:osm:555:rev:2"
    parsed = type(stable).from_string("f8:edge:osm:555:rev:2")
    assert parse_edge_native_id(parsed.native) == ("555", "rev", 2)


@pytest.mark.parametrize(
    ("way", "direction", "segment"),
    [
        ("", "fwd", 0),
        ("10:11", "fwd", 0),
        (10, "backward", 0),
        (10, "fwd", -1),
        (10, "fwd", True),
        (10, "fwd", 1.5),
    ],
)
def test_builder_rejects_malformed(way, direction, segment):
    with pytest.raises(StableIdError):
        edge_native_id(way, direction, segment)


@pytest.mark.parametrize(
    "native",
    ["101:fwd", "101:fwd:0:extra", "101:sideways:0", "101:fwd:-1", "101:fwd:01", ":fwd:0"],
)
def test_parser_rejects_non_canonical(native):
    with pytest.raises(StableIdError):
        parse_edge_native_id(native)
