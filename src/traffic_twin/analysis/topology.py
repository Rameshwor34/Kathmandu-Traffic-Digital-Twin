"""Node-level topology: degree, junctions and dead ends.

A high graph degree is **not** the same thing as a physical intersection:

* OSMnx simplification merges consecutive degree-2 nodes, so one graph node can
  represent a stretch of road, and two nearby junctions can collapse into one
  node with many incident edges.
* A real intersection may be represented by several nodes connected by short
  internal ways.
* A dual-carriageway junction can appear as two separate one-way nodes.

This module therefore reports *intersection candidates* with that caveat
attached, and never calls a node an intersection outright.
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

#: A node is a *candidate* junction when at least this many distinct neighbours
#: meet there. Three is the smallest number that cannot be a simple through-way.
JUNCTION_CANDIDATE_MIN_NEIGHBOURS = 3

JUNCTION_CAVEAT = (
    "A graph node with several incident edges is an intersection candidate, not a "
    "verified physical intersection: simplification, dual carriageways and short "
    "internal ways can all change how junctions appear in the graph."
)


def _degree_profile(graph: nx.MultiDiGraph) -> dict[int, int]:
    # `graph.degree()` yields (node, degree) pairs, so the degree itself must be
    # selected rather than the tuple.
    counts: Counter[int] = Counter(degree for _, degree in graph.degree())
    return {int(degree): count for degree, count in sorted(counts.items())}


def analyze_topology(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Compute degree and junction-candidate statistics."""
    require_directed_multigraph(graph)

    undirected = nx.Graph()
    undirected.add_nodes_from(graph.nodes)
    undirected.add_edges_from((u, v) for u, v in graph.edges())

    in_degrees = dict(graph.in_degree())
    out_degrees = dict(graph.out_degree())
    neighbour_counts = {node: undirected.degree(node) for node in graph.nodes}

    candidates = sorted(
        str(node)
        for node, count in neighbour_counts.items()
        if count >= JUNCTION_CANDIDATE_MIN_NEIGHBOURS
    )
    dead_ends = sorted(
        str(node) for node, count in neighbour_counts.items() if count == 1
    )
    self_loops = sorted(
        str(node) for node in graph.nodes if graph.has_edge(node, node)
    )

    parallel_pairs = 0
    seen: set[tuple[Any, Any]] = set()
    for u, v in graph.edges():
        if (u, v) in seen:
            continue
        seen.add((u, v))
        if graph.number_of_edges(u, v) > 1:
            parallel_pairs += 1

    metrics: dict[str, MetricResult] = {
        "node_count": MetricResult(name="node_count", value=graph.number_of_nodes()),
        "mean_total_degree": MetricResult(
            name="mean_total_degree",
            value=(
                sum(degree for _, degree in graph.degree())
                / graph.number_of_nodes()
                if graph.number_of_nodes()
                else 0.0
            ),
            unit="edges per node",
        ),
        "max_in_degree": MetricResult(
            name="max_in_degree", value=max(in_degrees.values(), default=0)
        ),
        "max_out_degree": MetricResult(
            name="max_out_degree", value=max(out_degrees.values(), default=0)
        ),
        "junction_candidate_count": MetricResult(
            name="junction_candidate_count",
            value=len(candidates),
            unit="nodes",
            status=STATUS_WARNING,
            note=JUNCTION_CAVEAT,
            parameters={
                "min_distinct_neighbours": JUNCTION_CANDIDATE_MIN_NEIGHBOURS
            },
        ),
        "dead_end_node_count": MetricResult(
            name="dead_end_node_count",
            value=len(dead_ends),
            unit="nodes",
            note="nodes with exactly one distinct neighbour in the graph",
        ),
        "self_loop_node_count": MetricResult(
            name="self_loop_node_count", value=len(self_loops), unit="nodes"
        ),
        "parallel_edge_pair_count": MetricResult(
            name="parallel_edge_pair_count",
            value=parallel_pairs,
            unit="node pairs",
            note="unordered node pairs carrying more than one directed edge",
        ),
        "single_approach_node_count": MetricResult(
            name="single_approach_node_count",
            value=sum(
                1
                for node in graph.nodes
                if in_degrees[node] == 0 or out_degrees[node] == 0
            ),
            unit="nodes",
            note="nodes with no incoming or no outgoing edge",
        ),
    }

    payload = section(
        "topology",
        metrics,
        notes=[
            JUNCTION_CAVEAT,
            "Degrees count graph edges, which may merge or split real junction geometry.",
        ],
        warnings=(
            ["dead ends are a graph property; they may be boundary artefacts"]
            if dead_ends
            else []
        ),
    )
    payload["degree_distribution"] = _degree_profile(graph)
    payload["junction_candidate_ids"] = candidates[:50]
    payload["junction_candidate_ids_truncated"] = len(candidates) > 50
    payload["dead_end_node_ids"] = dead_ends[:50]
    payload["dead_end_node_ids_truncated"] = len(dead_ends) > 50
    payload["self_loop_node_ids"] = self_loops[:50]
    return payload


__all__ = [
    "JUNCTION_CANDIDATE_MIN_NEIGHBOURS",
    "JUNCTION_CAVEAT",
    "analyze_topology",
]
