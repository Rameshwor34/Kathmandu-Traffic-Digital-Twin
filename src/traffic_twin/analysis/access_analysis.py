"""Motor-vehicle access metadata assessment.

This module describes the *metadata*, not reality. Most Kathmandu roads carry no
access tag at all, and absence of a tag is not evidence that a road is open or
closed. Consequently:

* every restricted, allowed and unspecified edge is counted separately;
* a vehicle-specific tag is reported per vehicle class, never merged into a
  single accessibility verdict;
* the result never becomes a binary "accessible / not accessible" label.

The policy vocabulary comes from :mod:`traffic_twin.network.road_policy`; this
module does not duplicate the classification rules.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import (
    STATUS_WARNING,
    MetricResult,
    require_directed_multigraph,
    section,
)
from traffic_twin.network.road_policy import VEHICLE_SPECIFIC_KEYS

ACCESS_STATUS_ATTRIBUTE = "traffic_twin_effective_access_status"
ROUTING_STATUS_ATTRIBUTE = "traffic_twin_routing_access_status"
VEHICLE_JSON_ATTRIBUTE = "traffic_twin_vehicle_specific_access_json"

UNCERTAINTY_STATEMENT = (
    "Access values describe OSM tagging only. An edge without an access tag is "
    "counted as unspecified, which is neither permission nor prohibition."
)


def analyze_access_metadata(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Summarise preserved access metadata on the graph's edges."""
    require_directed_multigraph(graph)

    edges = list(graph.edges(keys=True, data=True))
    edge_count = len(edges)

    effective = Counter()
    routing = Counter()
    vehicle_tags: Counter[str] = Counter()
    annotated = 0
    conditional_edges = 0

    for _, _, _, data in edges:
        status = data.get(ACCESS_STATUS_ATTRIBUTE)
        effective["missing" if status is None else str(status)] += 1
        routing_status = data.get(ROUTING_STATUS_ATTRIBUTE)
        if routing_status is not None:
            routing[str(routing_status)] += 1
        if data.get(ACCESS_STATUS_ATTRIBUTE) is not None:
            annotated += 1

        encoded = data.get(VEHICLE_JSON_ATTRIBUTE)
        if isinstance(encoded, str) and encoded.strip():
            try:
                decoded = json.loads(encoded)
            except json.JSONDecodeError:
                decoded = {}
            if isinstance(decoded, dict):
                for key in decoded:
                    if key in VEHICLE_SPECIFIC_KEYS:
                        vehicle_tags[key] += 1

        conditional = data.get("traffic_twin_conditional_access_json")
        if isinstance(conditional, str) and conditional.strip() not in ("", "{}"):
            conditional_edges += 1

    explicit_restricted = effective.get("restricted", 0)
    explicit_allowed = effective.get("allowed", 0)
    unspecified = effective.get("unspecified", 0) + effective.get("missing", 0)

    metrics: dict[str, MetricResult] = {
        "edges_with_policy_annotation": MetricResult(
            name="edges_with_policy_annotation",
            value=annotated,
            unit="edges",
            note="edges carrying a preserved access-policy annotation",
        ),
        "edges_explicitly_allowed": MetricResult(
            name="edges_explicitly_allowed",
            value=explicit_allowed,
            unit="edges",
        ),
        "edges_explicitly_restricted": MetricResult(
            name="edges_explicitly_restricted",
            value=explicit_restricted,
            unit="edges",
        ),
        "edges_with_unspecified_access": MetricResult(
            name="edges_with_unspecified_access",
            value=unspecified,
            unit="edges",
            status=STATUS_WARNING,
            note=UNCERTAINTY_STATEMENT,
        ),
        "edges_with_conditional_access": MetricResult(
            name="edges_with_conditional_access",
            value=conditional_edges,
            unit="edges",
            note="conditional expressions are preserved verbatim and not evaluated",
        ),
        "vehicle_specific_tag_class_count": MetricResult(
            name="vehicle_specific_tag_class_count",
            value=len(vehicle_tags),
            unit="vehicle classes",
        ),
        "access_coverage_fraction": MetricResult(
            name="access_coverage_fraction",
            value=(annotated / edge_count) if edge_count else 0.0,
            unit="fraction of edges",
            status=STATUS_WARNING,
        ),
    }

    payload = section(
        "access_metadata",
        metrics,
        notes=[
            UNCERTAINTY_STATEMENT,
            "No binary real-world accessibility label is produced: missing metadata "
            "cannot support one.",
        ],
    )
    payload["effective_access_status_counts"] = dict(sorted(effective.items()))
    payload["routing_access_status_counts"] = dict(sorted(routing.items()))
    payload["vehicle_specific_tag_edge_counts"] = dict(sorted(vehicle_tags.items()))
    payload["motorcar_vs_motorcycle"] = {
        "motorcar_tagged_edges": vehicle_tags.get("motorcar", 0),
        "motorcycle_tagged_edges": vehicle_tags.get("motorcycle", 0),
        "divergent": (
            vehicle_tags.get("motorcar", 0) != vehicle_tags.get("motorcycle", 0)
        ),
    }
    return payload


__all__ = [
    "ACCESS_STATUS_ATTRIBUTE",
    "ROUTING_STATUS_ATTRIBUTE",
    "UNCERTAINTY_STATEMENT",
    "VEHICLE_JSON_ATTRIBUTE",
    "analyze_access_metadata",
]
