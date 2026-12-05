"""Motor-vehicle access filtering and policy annotation.

The physical road graph and the *routing* decision are kept separate. A way
that is access-restricted is still a physical road: excluding it from the graph
would erase infrastructure that exists on the ground. Instead every included way
carries its access evidence as explicit annotations, and the restriction is left
for a later, reviewable routing decision.

Only source-tag evidence is recorded. A missing tag is preserved as missing
(``unspecified`` / ``default_rules_required``); it is never converted into an
allow or a deny.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Mapping

from traffic_twin.network.road_policy import POLICY_ID, evaluate_road_tags

ANNOTATION_PREFIX = "traffic_twin_"

#: Edge annotations written onto every included way, in stable order.
ANNOTATION_KEYS = (
    "traffic_twin_policy_id",
    "traffic_twin_included_in_general_road_graph",
    "traffic_twin_is_area_feature",
    "traffic_twin_effective_access_key",
    "traffic_twin_effective_access_value",
    "traffic_twin_effective_access_status",
    "traffic_twin_routing_access_status",
    "traffic_twin_routing_scope",
    "traffic_twin_vehicle_specific_access_json",
    "traffic_twin_conditional_access_json",
)

#: Statuses that must survive the whole pipeline for a later audit.
RESTRICTIVE_STATUSES = frozenset({"restricted", "conditional", "review"})


class AccessError(ValueError):
    """Raised when a way cannot be annotated consistently with the policy."""


def _compact_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def annotation_tags(tags: Mapping[str, str]) -> dict[str, str]:
    """Return the policy annotations for one included OSM way.

    Raises:
        AccessError: the way is not a general road edge under the policy, so
            annotating it would imply it belongs to the graph.
    """
    if not isinstance(tags, Mapping):
        raise AccessError("way tags must be a mapping")

    decision = evaluate_road_tags(tags)
    if not decision["included_in_general_road_graph"]:
        raise AccessError(
            "way is not part of the general road graph under the policy "
            f"({decision.get('exclusion_reason')}); no annotation is produced"
        )

    annotations = {
        "traffic_twin_policy_id": str(decision["policy_id"]),
        "traffic_twin_included_in_general_road_graph": "true",
        "traffic_twin_is_area_feature": str(
            bool(decision.get("is_area_feature"))
        ).lower(),
        "traffic_twin_effective_access_key": decision.get("effective_access_key") or "",
        "traffic_twin_effective_access_value": decision.get("effective_access_value")
        or "",
        "traffic_twin_effective_access_status": str(
            decision["effective_access_status"]
        ),
        "traffic_twin_routing_access_status": str(decision["routing_access_status"]),
        "traffic_twin_routing_scope": str(decision["routing_scope"]),
        "traffic_twin_vehicle_specific_access_json": _compact_json(
            decision.get("vehicle_specific_access", {})
        ),
        "traffic_twin_conditional_access_json": _compact_json(
            decision.get("conditional_access", {})
        ),
    }

    missing = [key for key in ANNOTATION_KEYS if key not in annotations]
    if missing:  # pragma: no cover - guards against an edit drift
        raise AccessError(f"annotation set is incomplete: {missing}")
    return annotations


@dataclass
class AccessSummary:
    """Deterministic counters describing one policy-filtering pass."""

    policy_id: str = POLICY_ID
    source_way_count: int = 0
    included_way_count: int = 0
    excluded_way_count: int = 0
    exclusion_reason_counts: dict[str, int] = field(default_factory=dict)
    effective_access_status_counts: dict[str, int] = field(default_factory=dict)
    routing_access_status_counts: dict[str, int] = field(default_factory=dict)
    routing_scope_counts: dict[str, int] = field(default_factory=dict)

    @staticmethod
    def _increment(counter: dict[str, int], key: Any) -> None:
        normalized = str(key) if key is not None else "unspecified"
        counter[normalized] = counter.get(normalized, 0) + 1

    def record(self, decision: Mapping[str, Any]) -> bool:
        """Record one way decision and return whether the way was included."""
        self.source_way_count += 1
        self._increment(
            self.effective_access_status_counts,
            decision.get("effective_access_status"),
        )
        self._increment(
            self.routing_access_status_counts,
            decision.get("routing_access_status"),
        )
        self._increment(self.routing_scope_counts, decision.get("routing_scope"))

        included = bool(decision.get("included_in_general_road_graph"))
        if included:
            self.included_way_count += 1
        else:
            self.excluded_way_count += 1
            self._increment(
                self.exclusion_reason_counts, decision.get("exclusion_reason")
            )
        return included

    def as_dict(self) -> dict[str, Any]:
        if self.included_way_count + self.excluded_way_count != self.source_way_count:
            raise AccessError(
                "included and excluded way counts must sum to the source total"
            )
        return {
            "policy_id": self.policy_id,
            "source_way_count": self.source_way_count,
            "included_way_count": self.included_way_count,
            "excluded_way_count": self.excluded_way_count,
            "exclusion_reason_counts": dict(sorted(self.exclusion_reason_counts.items())),
            "effective_access_status_counts": dict(
                sorted(self.effective_access_status_counts.items())
            ),
            "routing_access_status_counts": dict(
                sorted(self.routing_access_status_counts.items())
            ),
            "routing_scope_counts": dict(sorted(self.routing_scope_counts.items())),
        }


def is_restrictive(status: Any) -> bool:
    """True when an access status requires review before routing."""
    return str(status) in RESTRICTIVE_STATUSES


__all__ = [
    "ANNOTATION_KEYS",
    "ANNOTATION_PREFIX",
    "RESTRICTIVE_STATUSES",
    "AccessError",
    "AccessSummary",
    "annotation_tags",
    "is_restrictive",
]
