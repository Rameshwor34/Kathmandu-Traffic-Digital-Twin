"""Directionality and turn-structure observations.

Three different things are kept apart here:

1. **Declared directionality** — what the source tags say (`oneway=yes`).
2. **Graph directionality** — how many directed edges actually exist between a
   pair of nodes.
3. **Legal turn permissions** — which movements are permitted at a junction.

Only the first two are derivable from an extracted graph. OSM turn restrictions
live in relations that the extraction does not read, so this module reports
*potential* movements (an incoming edge followed by an outgoing edge at the same
node) and states plainly that they are not permitted-turn records.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import (
    STATUS_WARNING,
    MetricResult,
    require_directed_multigraph,
    section,
)

ONE_WAY_VALUES = frozenset({"yes", "true", "1"})
REVERSE_ONE_WAY_VALUES = frozenset({"-1"})

TURN_CAVEAT = (
    "Potential movements are pairs of incoming and outgoing edges at a node. "
    "They are not legal turn permissions: OSM turn-restriction relations are not "
    "read by this extraction, and a movement may be prohibited in reality."
)


def _one_way_truthy(value: Any) -> bool:
    return str(value).strip().lower() in ONE_WAY_VALUES


def analyze_directionality(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Compute directionality metrics and potential movement counts."""
    require_directed_multigraph(graph)

    edges = list(graph.edges(keys=True, data=True))
    declared_one_way = sum(1 for _, _, _, data in edges if _one_way_truthy(data.get("oneway")))
    declared_reverse = sum(
        1
        for _, _, _, data in edges
        if str(data.get("oneway", "")).strip().lower() in REVERSE_ONE_WAY_VALUES
    )
    missing_oneway = sum(1 for _, _, _, data in edges if data.get("oneway") is None)

    pairs = Counter((u, v) for u, v in graph.edges())
    bidirectional_pairs = 0
    one_direction_pairs = 0
    seen: set[frozenset[Any]] = set()
    for (u, v) in pairs:
        marker = frozenset((u, v))
        if marker in seen:
            continue
        seen.add(marker)
        if graph.has_edge(u, v) and graph.has_edge(v, u):
            bidirectional_pairs += 1
        else:
            one_direction_pairs += 1

    potential_movements = sum(
        graph.in_degree(node) * graph.out_degree(node) for node in graph.nodes
    )
    nodes_with_turns = sum(
        1
        for node in graph.nodes
        if graph.in_degree(node) > 0 and graph.out_degree(node) > 0
    )

    edge_count = len(edges)
    metrics: dict[str, MetricResult] = {
        "declared_one_way_edge_count": MetricResult(
            name="declared_one_way_edge_count",
            value=declared_one_way,
            unit="edges",
            note="edges whose source tags declare one-way operation",
        ),
        "declared_reverse_one_way_edge_count": MetricResult(
            name="declared_reverse_one_way_edge_count",
            value=declared_reverse,
            unit="edges",
            note="edges tagged oneway=-1, which reverses the way's node order",
        ),
        "edges_without_oneway_tag": MetricResult(
            name="edges_without_oneway_tag",
            value=missing_oneway,
            unit="edges",
            note="absence of a tag is not evidence of two-way operation",
            status=STATUS_WARNING,
        ),
        "declared_one_way_fraction": MetricResult(
            name="declared_one_way_fraction",
            value=(declared_one_way / edge_count) if edge_count else 0.0,
            unit="fraction of edges",
            status=STATUS_WARNING,
        ),
        "bidirectional_node_pair_count": MetricResult(
            name="bidirectional_node_pair_count",
            value=bidirectional_pairs,
            unit="node pairs",
            note="pairs with edges in both directions",
        ),
        "single_direction_node_pair_count": MetricResult(
            name="single_direction_node_pair_count",
            value=one_direction_pairs,
            unit="node pairs",
        ),
        "potential_movement_count": MetricResult(
            name="potential_movement_count",
            value=potential_movements,
            unit="movements",
            status=STATUS_WARNING,
            note=TURN_CAVEAT,
            parameters={"definition": "sum over nodes of in_degree * out_degree"},
        ),
        "nodes_with_potential_turn": MetricResult(
            name="nodes_with_potential_turn",
            value=nodes_with_turns,
            unit="nodes",
        ),
    }

    payload = section(
        "directionality",
        metrics,
        notes=[
            TURN_CAVEAT,
            "Declared directionality comes from OSM tags; graph directionality comes "
            "from the extracted edges. They can disagree, and a disagreement is a "
            "data-quality signal rather than an error to hide.",
        ],
        warnings=(
            [f"{missing_oneway} edge(s) carry no oneway tag"]
            if missing_oneway
            else []
        ),
    )
    payload["oneway_value_counts"] = dict(
        sorted(
            Counter(
                "missing" if data.get("oneway") is None else str(data.get("oneway"))
                for _, _, _, data in edges
            ).items()
        )
    )
    return payload


__all__ = [
    "ONE_WAY_VALUES",
    "REVERSE_ONE_WAY_VALUES",
    "TURN_CAVEAT",
    "analyze_directionality",
]
