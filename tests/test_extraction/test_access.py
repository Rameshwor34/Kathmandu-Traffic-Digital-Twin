"""Tests for motor-vehicle access annotation and summary accounting."""

from __future__ import annotations

import json

import pytest

from traffic_twin.extraction.access import (
    ANNOTATION_KEYS,
    AccessError,
    AccessSummary,
    annotation_tags,
    is_restrictive,
)
from traffic_twin.network.road_policy import evaluate_road_tags


def _assert_all_annotations(annotations: dict[str, str]) -> None:
    assert tuple(annotations) == ANNOTATION_KEYS
    for key, value in annotations.items():
        assert isinstance(key, str) and key.startswith("traffic_twin_")
        assert isinstance(value, str)


# -- annotation --------------------------------------------------------------


def test_plain_road_is_annotated_with_every_key() -> None:
    annotations = annotation_tags({"highway": "primary", "name": "Example Road"})
    _assert_all_annotations(annotations)
    assert annotations["traffic_twin_included_in_general_road_graph"] == "true"
    assert annotations["traffic_twin_effective_access_status"] == "unspecified"
    assert annotations["traffic_twin_routing_access_status"] == "default_rules_required"


def test_explicit_restriction_is_preserved_on_the_edge() -> None:
    annotations = annotation_tags({"highway": "service", "motor_vehicle": "no"})
    assert annotations["traffic_twin_effective_access_key"] == "motor_vehicle"
    assert annotations["traffic_twin_effective_access_value"] == "no"
    assert annotations["traffic_twin_effective_access_status"] == "restricted"
    assert annotations["traffic_twin_routing_access_status"] == "restricted_access"


def test_access_precedence_prefers_the_most_specific_tag() -> None:
    annotations = annotation_tags(
        {"highway": "residential", "access": "yes", "vehicle": "no"}
    )
    assert annotations["traffic_twin_effective_access_key"] == "vehicle"
    assert annotations["traffic_twin_effective_access_status"] == "restricted"


def test_conditional_access_is_preserved_verbatim_as_json() -> None:
    annotations = annotation_tags(
        {"highway": "primary", "motor_vehicle:conditional": "no @ (22:00-06:00)"}
    )
    payload = json.loads(annotations["traffic_twin_conditional_access_json"])
    assert payload == {"motor_vehicle:conditional": "no @ (22:00-06:00)"}
    assert annotations["traffic_twin_routing_access_status"] == "conditional_review"


def test_vehicle_specific_access_is_recorded_independently() -> None:
    annotations = annotation_tags(
        {"highway": "tertiary", "motorcar": "no", "motorcycle": "yes"}
    )
    payload = json.loads(annotations["traffic_twin_vehicle_specific_access_json"])
    assert payload["motorcar"] == {"value": "no", "status": "restricted"}
    assert payload["motorcycle"] == {"value": "yes", "status": "allowed"}


def test_area_features_are_not_annotated() -> None:
    with pytest.raises(AccessError, match="not part of the general road graph"):
        annotation_tags({"highway": "pedestrian", "area": "yes"})


def test_non_motor_classes_are_not_annotated() -> None:
    with pytest.raises(AccessError, match="non_motor_highway_class"):
        annotation_tags({"highway": "footway"})


def test_missing_highway_is_not_annotated() -> None:
    with pytest.raises(AccessError, match="unsupported_or_missing_highway_class"):
        annotation_tags({"name": "no highway tag"})


def test_tags_must_be_a_mapping() -> None:
    with pytest.raises(AccessError, match="must be a mapping"):
        annotation_tags([("highway", "primary")])  # type: ignore[arg-type]


def test_annotation_is_deterministic() -> None:
    tags = {"highway": "primary", "motor_vehicle": "destination"}
    assert annotation_tags(tags) == annotation_tags(dict(tags))


# -- summary accounting ------------------------------------------------------


def test_summary_counts_included_and_excluded_ways() -> None:
    summary = AccessSummary()
    summary.record(evaluate_road_tags({"highway": "primary"}))
    summary.record(evaluate_road_tags({"highway": "footway"}))
    summary.record(evaluate_road_tags({"highway": "area", "area": "yes"}))

    payload = summary.as_dict()
    assert payload["source_way_count"] == 3
    assert payload["included_way_count"] == 1
    assert payload["excluded_way_count"] == 2
    assert payload["exclusion_reason_counts"] == {
        "area_feature_not_road_edge": 1,
        "non_motor_highway_class": 1,
    }


def test_summary_records_access_status_even_for_excluded_ways() -> None:
    summary = AccessSummary()
    summary.record(evaluate_road_tags({"highway": "footway", "access": "no"}))
    payload = summary.as_dict()
    assert payload["effective_access_status_counts"] == {"restricted": 1}
    assert payload["routing_access_status_counts"] == {"restricted_access": 1}


def test_summary_keys_are_sorted_for_determinism() -> None:
    summary = AccessSummary()
    for highway in ("primary", "residential", "tertiary", "service"):
        summary.record(evaluate_road_tags({"highway": highway}))
    keys = list(summary.as_dict()["routing_scope_counts"])
    assert keys == sorted(keys)


def test_inconsistent_summary_is_detected() -> None:
    summary = AccessSummary(source_way_count=5, included_way_count=1, excluded_way_count=1)
    with pytest.raises(AccessError, match="must sum to the source total"):
        summary.as_dict()


def test_missing_keys_are_normalized_to_unspecified() -> None:
    summary = AccessSummary()
    summary.record({"included_in_general_road_graph": True})
    payload = summary.as_dict()
    assert payload["routing_scope_counts"] == {"unspecified": 1}


def test_restrictive_status_helper_matches_policy_vocabulary() -> None:
    assert is_restrictive("restricted") is True
    assert is_restrictive("conditional") is True
    assert is_restrictive("review") is True
    assert is_restrictive("allowed") is False
    assert is_restrictive(None) is False
