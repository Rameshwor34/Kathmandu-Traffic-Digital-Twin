import pytest

from traffic_twin.network.road_policy import (
    POLICY_ID,
    evaluate_road_tags,
)


@pytest.mark.parametrize(
    "highway",
    [
        "motorway", "motorway_link", "trunk", "trunk_link",
        "primary", "primary_link", "secondary", "secondary_link",
        "tertiary", "tertiary_link", "unclassified", "residential",
        "living_street", "service", "track", "road",
    ],
)
def test_core_road_classes_are_included(highway):
    result = evaluate_road_tags({"highway": highway})

    assert result["included_in_general_road_graph"] is True
    assert result["exclusion_reason"] is None


@pytest.mark.parametrize(
    "highway",
    [
        "footway", "path", "cycleway", "pedestrian",
        "bridleway", "steps", "rest_area",
    ],
)
def test_non_motor_classes_are_excluded(highway):
    result = evaluate_road_tags({"highway": highway})

    assert result["included_in_general_road_graph"] is False
    assert result["routing_scope"] == "not_in_general_road_graph"


def test_missing_or_unknown_highway_is_excluded():
    assert not evaluate_road_tags({})["included_in_general_road_graph"]
    assert not evaluate_road_tags(
        {"highway": "construction"}
    )["included_in_general_road_graph"]


def test_area_yes_is_not_converted_to_a_road_edge():
    result = evaluate_road_tags({
        "highway": "service",
        "area": "yes",
        "area:highway": "pedestrian",
    })

    assert result["is_area_feature"] is True
    assert result["included_in_general_road_graph"] is False
    assert result["exclusion_reason"] == "area_feature_not_road_edge"


@pytest.mark.parametrize(
    ("tags", "expected_key", "expected_value", "expected_status"),
    [
        ({"access": "yes"}, "access", "yes", "allowed"),
        (
            {"vehicle": "private", "access": "yes"},
            "vehicle", "private", "restricted",
        ),
        (
            {"motor_vehicle": "no", "vehicle": "yes", "access": "yes"},
            "motor_vehicle", "no", "restricted",
        ),
        (
            {"motor_vehicle": "yes", "access": "private"},
            "motor_vehicle", "yes", "allowed",
        ),
        (
            {"access": "destination"},
            "access", "destination", "conditional",
        ),
        (
            {"access": "customers"},
            "access", "customers", "conditional",
        ),
        (
            {"access": "permit"},
            "access", "permit", "restricted",
        ),
        (
            {"access": "service"},
            "access", "service", "review",
        ),
        (
            {"access": "unusual_value"},
            "access", "unusual_value", "review",
        ),
        ({}, None, None, "unspecified"),
    ],
)
def test_general_access_precedence_and_classification(
    tags, expected_key, expected_value, expected_status
):
    result = evaluate_road_tags({"highway": "residential", **tags})

    assert result["effective_access_key"] == expected_key
    assert result["effective_access_value"] == expected_value
    assert result["effective_access_status"] == expected_status


def test_motorcar_restriction_does_not_override_general_access():
    result = evaluate_road_tags({
        "highway": "residential",
        "motorcar": "no",
        "motorcycle": "yes",
    })

    assert result["effective_access_status"] == "unspecified"
    assert result["vehicle_specific_access"]["motorcar"]["status"] == "restricted"
    assert result["vehicle_specific_access"]["motorcycle"]["status"] == "allowed"


def test_vehicle_specific_restrictions_are_preserved_separately():
    result = evaluate_road_tags({
        "highway": "residential",
        "motor_vehicle": "yes",
        "bus": "no",
        "hgv": "no",
        "motorcycle": "yes",
    })

    assert result["effective_access_status"] == "allowed"
    assert result["vehicle_specific_access"]["bus"]["status"] == "restricted"
    assert result["vehicle_specific_access"]["hgv"]["status"] == "restricted"
    assert result["vehicle_specific_access"]["motorcycle"]["status"] == "allowed"


def test_goods_vehicle_restriction_is_preserved_separately():
    result = evaluate_road_tags({
        "highway": "residential",
        "motor_vehicle": "yes",
        "goods": "no",
    })

    assert result["effective_access_status"] == "allowed"
    assert result["vehicle_specific_access"]["goods"] == {
        "value": "no",
        "status": "restricted",
    }


def test_conditional_expressions_are_preserved_without_evaluation():
    expression = "no @ (2025-03-01 -)"

    result = evaluate_road_tags({
        "highway": "residential",
        "motor_vehicle:conditional": expression,
        "access:conditional": "destination @ (Mo-Fr 08:00-17:00)",
    })

    assert result["conditional_access"] == {
        "motor_vehicle:conditional": expression,
        "access:conditional": "destination @ (Mo-Fr 08:00-17:00)",
    }
    assert result["effective_access_status"] == "unspecified"
    assert result["routing_access_status"] == "conditional_review"


@pytest.mark.parametrize(
    ("tags", "expected_status"),
    [
        ({"motor_vehicle": "yes"}, "explicitly_allowed"),
        ({"motor_vehicle": "no"}, "restricted_access"),
        ({"access": "customers"}, "limited_access_review"),
        ({"access": "unusual_value"}, "manual_review"),
        ({}, "default_rules_required"),
        (
            {"motor_vehicle:conditional": "no @ (2025-03-01 -)"},
            "conditional_review",
        ),
        (
            {"vehicle:conditional": "no @ (Mo-Fr 08:00-17:00)"},
            "conditional_review",
        ),
        (
            {"access:conditional": "destination @ (Mo-Fr 08:00-17:00)"},
            "conditional_review",
        ),
        (
            {"bicycle:conditional": "no @ (Mo-Fr 08:00-17:00)"},
            "default_rules_required",
        ),
    ],
)
def test_routing_access_status_is_conservative(tags, expected_status):
    result = evaluate_road_tags({"highway": "residential", **tags})

    assert result["routing_access_status"] == expected_status


def test_static_restriction_remains_restricted_with_conditional_tag():
    result = evaluate_road_tags({
        "highway": "residential",
        "motor_vehicle": "no",
        "motor_vehicle:conditional": "yes @ (Mo-Fr 08:00-17:00)",
    })

    assert result["routing_access_status"] == "restricted_access"
    assert result["conditional_access"] == {
        "motor_vehicle:conditional": "yes @ (Mo-Fr 08:00-17:00)"
    }


@pytest.mark.parametrize(
    ("service", "expected_scope"),
    [
        ("parking_aisle", "parking_area_only"),
        ("driveway", "property_access_only"),
        ("alley", "local_access_review"),
        ("emergency_access", "emergency_access_only"),
        ("drive-through", "private_site_only"),
        ("bus", "bus_specific"),
    ],
)
def test_service_subtypes_have_distinct_routing_scopes(
    service, expected_scope
):
    result = evaluate_road_tags({
        "highway": "service",
        "service": service,
    })

    assert result["included_in_general_road_graph"] is True
    assert result["routing_scope"] == expected_scope


def test_unclassified_service_is_not_assumed_public_through_road():
    result = evaluate_road_tags({"highway": "service"})

    assert result["included_in_general_road_graph"] is True
    assert result["routing_scope"] == "service_access_review"


def test_motor_vehicle_no_overrides_access_yes():
    result = evaluate_road_tags({
        "highway": "residential",
        "access": "yes",
        "motor_vehicle": "no",
    })

    assert result["effective_access_key"] == "motor_vehicle"
    assert result["effective_access_status"] == "restricted"


def test_original_tags_are_preserved():
    tags = {
        "highway": "residential",
        "name": "Example Road",
        "oneway": "-1",
        "motor_vehicle": "yes",
        "motor_vehicle:conditional": "no @ (2025-03-01 -)",
    }

    result = evaluate_road_tags(tags)

    assert result["raw_tags"] == tags
    assert result["raw_tags"] is not tags


def test_policy_identifier_is_explicit():
    assert evaluate_road_tags({"highway": "primary"})["policy_id"] == POLICY_ID


def test_non_mapping_input_is_rejected():
    with pytest.raises(TypeError, match="tags must be a mapping"):
        evaluate_road_tags(None)
