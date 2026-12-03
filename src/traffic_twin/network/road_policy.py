"""Deterministic OSM road membership and access policy.

This module evaluates OSM tags without performing extraction, geometry
processing, routing, or network mutation.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


POLICY_ID = "kathmandu_mixed_motor_vehicle_v1"

CORE_ROAD_CLASSES = frozenset({
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "service",
    "track",
    "road",
})

NON_MOTOR_CLASSES = frozenset({
    "footway",
    "path",
    "cycleway",
    "pedestrian",
    "bridleway",
    "steps",
    "rest_area",
})

ALLOWED_VALUES = frozenset({
    "yes",
    "permissive",
    "designated",
    "official",
})

CONDITIONAL_VALUES = frozenset({
    "destination",
    "customers",
})

RESTRICTED_VALUES = frozenset({
    "no",
    "private",
    "permit",
    "military",
})

GENERAL_ACCESS_PRECEDENCE = (
    "motor_vehicle",
    "vehicle",
    "access",
)

GENERAL_CONDITIONAL_ACCESS_KEYS = (
    "motor_vehicle:conditional",
    "vehicle:conditional",
    "access:conditional",
)

VEHICLE_SPECIFIC_KEYS = (
    "motorcar",
    "motorcycle",
    "moped",
    "bus",
    "psv",
    "hgv",
    "goods",
)

SERVICE_ROUTING_SCOPES = {
    "parking_aisle": "parking_area_only",
    "driveway": "property_access_only",
    "alley": "local_access_review",
    "emergency_access": "emergency_access_only",
    "drive-through": "private_site_only",
    "bus": "bus_specific",
}


def _classify_access(value: str | None) -> str:
    """Classify one access value without interpreting unknown values."""
    if value is None:
        return "unspecified"

    normalized = value.strip().lower()

    if normalized in ALLOWED_VALUES:
        return "allowed"
    if normalized in CONDITIONAL_VALUES:
        return "conditional"
    if normalized in RESTRICTED_VALUES:
        return "restricted"
    if normalized == "service":
        return "review"

    return "review"


def _effective_general_access(
    tags: Mapping[str, str],
) -> tuple[str | None, str | None, str]:
    """Apply motor_vehicle > vehicle > access precedence."""
    for key in GENERAL_ACCESS_PRECEDENCE:
        if key in tags:
            value = str(tags[key]).strip()
            return key, value, _classify_access(value)

    return None, None, "unspecified"


def _vehicle_access(tags: Mapping[str, str]) -> dict[str, dict[str, str]]:
    """Return explicit vehicle-specific restrictions independently."""
    result = {}

    for key in VEHICLE_SPECIFIC_KEYS:
        if key in tags:
            value = str(tags[key]).strip()
            result[key] = {
                "value": value,
                "status": _classify_access(value),
            }

    return result


def _conditional_access(tags: Mapping[str, str]) -> dict[str, str]:
    """Preserve conditional expressions verbatim for later evaluation."""
    return {
        key: str(value)
        for key, value in tags.items()
        if key.endswith(":conditional")
    }


def _routing_access_status(
    access_status: str,
    conditional_access: Mapping[str, str],
) -> str:
    """Classify general motor-vehicle access conservatively.

    This is an access-review status, not a final routing decision.
    Conditional expressions are preserved but never evaluated here.
    """
    if access_status == "restricted":
        return "restricted_access"

    if any(
        key in conditional_access
        for key in GENERAL_CONDITIONAL_ACCESS_KEYS
    ):
        return "conditional_review"

    if access_status == "conditional":
        return "limited_access_review"

    if access_status == "review":
        return "manual_review"

    if access_status == "unspecified":
        return "default_rules_required"

    if access_status == "allowed":
        return "explicitly_allowed"

    return "manual_review"


def evaluate_road_tags(tags: Mapping[str, str]) -> dict[str, Any]:
    """Evaluate OSM way tags under the Kathmandu mixed-vehicle policy.

    The returned membership decision concerns the general physical road
    graph. Access and routing fields are separate decisions. No conditional
    expression is evaluated here.
    """
    if not isinstance(tags, Mapping):
        raise TypeError("tags must be a mapping")

    raw_tags = {str(key): str(value) for key, value in tags.items()}

    highway = raw_tags.get("highway")
    service = raw_tags.get("service")
    is_area = raw_tags.get("area", "").strip().lower() == "yes"

    included = highway in CORE_ROAD_CLASSES and not is_area

    if is_area:
        exclusion_reason = "area_feature_not_road_edge"
    elif highway == "rest_area":
        exclusion_reason = "facility_not_road_edge"
    elif highway in NON_MOTOR_CLASSES:
        exclusion_reason = "non_motor_highway_class"
    elif highway not in CORE_ROAD_CLASSES:
        exclusion_reason = "unsupported_or_missing_highway_class"
    else:
        exclusion_reason = None

    if not included:
        routing_scope = "not_in_general_road_graph"
    elif highway != "service":
        routing_scope = "general_road_candidate"
    elif service in SERVICE_ROUTING_SCOPES:
        routing_scope = SERVICE_ROUTING_SCOPES[service]
    elif service is None:
        routing_scope = "service_access_review"
    else:
        routing_scope = "unclassified_service_review"

    access_key, access_value, access_status = _effective_general_access(
        raw_tags
    )
    conditional_access = _conditional_access(raw_tags)
    routing_access_status = _routing_access_status(
        access_status,
        conditional_access,
    )

    return {
        "policy_id": POLICY_ID,
        "included_in_general_road_graph": included,
        "highway": highway,
        "is_area_feature": is_area,
        "exclusion_reason": exclusion_reason,
        "effective_access_key": access_key,
        "effective_access_value": access_value,
        "effective_access_status": access_status,
        "routing_access_status": routing_access_status,
        "vehicle_specific_access": _vehicle_access(raw_tags),
        "conditional_access": conditional_access,
        "routing_scope": routing_scope,
        "raw_tags": raw_tags,
    }
