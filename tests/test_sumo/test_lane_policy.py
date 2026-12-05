"""Tests for the explicit lane and speed modelling policy."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.lane_policy import (
    LANES_ASSUMED,
    LANES_DEFAULT,
    LANES_OBSERVED,
    LaneSpeedPolicy,
    decide_lane_and_speed,
    parse_lanes,
    parse_speed_kmh,
)


@pytest.mark.parametrize(
    "value,expected",
    [("2", 2), (3, 3), (" 4 ", 4), (None, None), ("2;1", None), ("two", None), ("0", None), ("99", None)],
)
def test_parse_lanes(value, expected) -> None:
    assert parse_lanes(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        ("50", 50.0),
        (50, 50.0),
        ("50 km/h", 50.0),
        ("30 mph", 48.28032),
        ("none", None),
        ("signals", None),
        ("walk", None),
        ("0", None),
        ("500", None),
        (None, None),
    ],
)
def test_parse_speed_kmh(value, expected) -> None:
    result = parse_speed_kmh(value)
    if expected is None:
        assert result is None
    else:
        assert result == pytest.approx(expected)


def test_observed_tags_are_marked_observed() -> None:
    decision = decide_lane_and_speed({"highway": "primary", "lanes": "3", "maxspeed": "60"})
    assert decision.lanes == 3
    assert decision.speed_kmh == 60.0
    assert decision.lanes_origin == LANES_OBSERVED
    assert decision.speed_origin == LANES_OBSERVED
    assert decision.note is None


def test_missing_tags_fall_back_to_declared_class_defaults() -> None:
    decision = decide_lane_and_speed({"highway": "primary"})
    assert decision.lanes == 2
    assert decision.lanes_origin == LANES_DEFAULT
    assert decision.speed_origin == LANES_DEFAULT
    assert "not an observed property" in decision.note


def test_an_unknown_class_uses_a_declared_fallback_marked_assumed() -> None:
    decision = decide_lane_and_speed({"highway": "aerialway"})
    assert decision.lanes_origin == LANES_ASSUMED
    assert decision.speed_origin == LANES_ASSUMED


def test_speed_is_reported_in_ms_for_sumo() -> None:
    decision = decide_lane_and_speed({"highway": "primary", "maxspeed": "36"})
    assert decision.speed_ms == pytest.approx(10.0)


def test_overrides_change_defaults_without_touching_observed_values() -> None:
    policy = LaneSpeedPolicy(fallback_lanes=2, fallback_speed_kmh=15.0)
    decision = decide_lane_and_speed({"highway": "aerialway"}, policy=policy)
    assert decision.lanes == 2
    assert decision.speed_kmh == 15.0

    observed = decide_lane_and_speed(
        {"highway": "residential", "lanes": "1", "maxspeed": "25"}, policy=policy
    )
    assert observed.lanes == 1
    assert observed.speed_kmh == 25.0


def test_policy_serializes_its_defaults_for_the_report() -> None:
    payload = LaneSpeedPolicy().as_dict()
    assert payload["lanes_by_class"]["motorway"] == 2
    assert payload["fallback_lanes"] == 1
    assert list(payload["speed_kmh_by_class"]) == sorted(payload["speed_kmh_by_class"])


def test_policy_rejects_an_impossible_fallback() -> None:
    with pytest.raises(ValueError, match="fallback_lanes"):
        LaneSpeedPolicy(fallback_lanes=0)
    with pytest.raises(ValueError, match="fallback_speed_kmh"):
        LaneSpeedPolicy(fallback_speed_kmh=0.0)
    with pytest.raises(ValueError, match="lane default"):
        LaneSpeedPolicy(lanes_by_class={"primary": 0})
