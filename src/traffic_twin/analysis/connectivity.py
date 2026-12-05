"""Directed connectivity metrics.

Weak and strong connectivity answer different questions and are never
interchanged:

* **Weakly** connected: the graph is connected when direction is ignored.
  A road network can be weakly connected while some roads are unreachable from
  others.
* **Strongly** connected: every node is reachable from every other node
  *following edge direction*. One-way systems routinely break this.

The largest weakly connected component is reported both in absolute nodes and as
a fraction, because the fraction alone hides the size of the graph.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import (
    METHOD_NOT_COMPUTED,
    STATUS_NOT_AVAILABLE,
    STATUS_WARNING,
    AnalysisError,
    MetricResult,
    require_directed_multigraph,
    section,
)


def _component_size_distribution(components: list[set[Any]]) -> dict[int, int]:
    distribution: dict[int, int] = {}
    for component in components:
        size = len(component)
        distribution[size] = distribution.get(size, 0) + 1
    return dict(sorted(distribution.items()))


def analyze_connectivity(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Compute weak and strong connectivity metrics for a directed multigraph."""
    require_directed_multigraph(graph)

    node_count = graph.number_of_nodes()
    weak = list(nx.weakly_connected_components(graph))
    strong = list(nx.strongly_connected_components(graph))

    largest_weak = max((len(component) for component in weak), default=0)
    largest_strong = max((len(component) for component in strong), default=0)

    isolated = sorted(str(node) for node in nx.isolates(graph))

    weak_fraction = largest_weak / node_count if node_count else 0.0
    strong_fraction = largest_strong / node_count if node_count else 0.0

    metrics: dict[str, MetricResult] = {
        "weak_component_count": MetricResult(
            name="weak_component_count",
            value=len(weak),
            unit="components",
            note="connectivity when edge direction is ignored",
        ),
        "strong_component_count": MetricResult(
            name="strong_component_count",
            value=len(strong),
            unit="components",
            note="connectivity following edge direction only",
        ),
        "largest_weak_component_nodes": MetricResult(
            name="largest_weak_component_nodes",
            value=largest_weak,
            unit="nodes",
        ),
        "largest_strong_component_nodes": MetricResult(
            name="largest_strong_component_nodes",
            value=largest_strong,
            unit="nodes",
        ),
        "largest_weak_component_fraction": MetricResult(
            name="largest_weak_component_fraction",
            value=weak_fraction,
            unit="fraction of nodes",
            status=STATUS_WARNING,
            note="a fraction alone hides the absolute size of the graph",
            parameters={"rounding_decimals": 9},
        ),
        "largest_strong_component_fraction": MetricResult(
            name="largest_strong_component_fraction",
            value=strong_fraction,
            unit="fraction of nodes",
            status=STATUS_WARNING,
        ),
        "isolated_node_count": MetricResult(
            name="isolated_node_count",
            value=len(isolated),
            unit="nodes",
            note="nodes with no incident edge in either direction",
        ),
        "is_weakly_connected": MetricResult(
            name="is_weakly_connected",
            value=len(weak) == 1,
        ),
        "is_strongly_connected": MetricResult(
            name="is_strongly_connected",
            value=len(strong) == 1,
        ),
    }

    notes = [
        "Weak connectivity ignores edge direction; strong connectivity follows it.",
        "Neither metric describes traffic reachability, which needs a routing model.",
    ]
    warnings: list[str] = []
    if len(strong) > len(weak):
        warnings.append(
            "strongly connected components outnumber weakly connected components, "
            "which is expected for a network with one-way edges"
        )
    if isolated:
        warnings.append(f"{len(isolated)} node(s) have no incident edge")
    if node_count and largest_weak < node_count:
        warnings.append(
            f"the largest weakly connected component holds {largest_weak} of "
            f"{node_count} nodes; the graph is not weakly connected"
        )

    payload = section("connectivity", metrics, notes=notes, warnings=warnings)
    payload["weak_component_size_distribution"] = _component_size_distribution(weak)
    payload["strong_component_size_distribution"] = _component_size_distribution(strong)
    payload["isolated_node_ids"] = isolated[:50]
    payload["isolated_node_ids_truncated"] = len(isolated) > 50
    return payload


def reachability_from(
    graph: nx.MultiDiGraph,
    source: Any,
    *,
    limit: int = 50,
) -> dict[str, Any]:
    """Summarise directed reachability from one node.

    Returns the count of reachable nodes and a bounded preview. A missing source
    node is reported as NOT_AVAILABLE rather than an empty set, because an empty
    answer would be indistinguishable from an isolated node.
    """
    require_directed_multigraph(graph)
    if source not in graph:
        return {
            "status": STATUS_NOT_AVAILABLE,
            "metrics": {
                "reachable_node_count": MetricResult(
                    name="reachable_node_count",
                    value=None,
                    status=STATUS_NOT_AVAILABLE,
                    method=METHOD_NOT_COMPUTED,
                    note="the source node is not present, so nothing was traversed",
                ).as_dict()
            },
            "notes": [f"source node {source!r} is not present in the graph"],
            "warnings": [],
        }
    reachable = nx.descendants(graph, source)
    ordered = sorted(str(node) for node in reachable)
    return {
        "status": STATUS_WARNING if ordered else "OK",
        "reachable_node_count": len(reachable),
        "reachable_node_ids": ordered[:limit],
        "reachable_node_ids_truncated": len(ordered) > limit,
        "note": "directed reachability only; it is not a travel-time or capacity claim",
    }


__all__ = ["analyze_connectivity", "reachability_from"]
