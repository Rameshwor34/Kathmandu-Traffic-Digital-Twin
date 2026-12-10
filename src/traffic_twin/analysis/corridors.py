"""L2 corridor candidate selection from edge betweenness centrality (M2-U2).

Method (documented in the returned payload): edge betweenness on the simple
undirected projection (see ``traffic_twin.analysis.contracts``); exact when
the graph is small, otherwise estimated from ``sample_size`` seeded sources
(the same convention as ``traffic_twin.analysis.centrality``). The
``top_edges`` highest-betweenness edges are grouped into connected
components; components with at least ``min_component_edges`` edges become
corridor candidates, scored by sum(betweenness * length_m) over their top
edges (lengths in metres from the ``length`` edge attribute, 0.0 when
absent/unparseable). Centrality ranks graph position, NOT traffic volume:
candidates are hypotheses for L2 study, not measured corridors.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import require_directed_multigraph, simple_undirected

DEFAULT_SAMPLE_SIZE = 256
DEFAULT_TOP_EDGES = 200
DEFAULT_MIN_COMPONENT_EDGES = 3
DEFAULT_MAX_CORRIDORS = 20


def _length_m(graph: nx.MultiDiGraph, u: Any, v: Any) -> float:
    """Longest directed edge length (metres) between u and v, 0.0 if unknown."""
    best = 0.0
    for key in graph.get_edge_data(u, v) or {}:
        data = graph[u][v][key]
        try:
            best = max(best, float(data.get("length", 0.0)))
        except (TypeError, ValueError):
            continue
    return best


def select_corridor_candidates(
    graph: nx.MultiDiGraph,
    *,
    seed: int = 42,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    top_edges: int = DEFAULT_TOP_EDGES,
    min_component_edges: int = DEFAULT_MIN_COMPONENT_EDGES,
    max_corridors: int = DEFAULT_MAX_CORRIDORS,
) -> dict[str, Any]:
    """Select L2 corridor candidates from a directed road multigraph.

    Returns a JSON-serialisable dict with method parameters (including
    whether betweenness was exact or estimated), graph counts, the top
    edges, and ranked corridor candidates with deterministic ids
    ``L2-C001``, ``L2-C002``, ... in score order.
    """
    require_directed_multigraph(graph)
    if sample_size <= 0 or top_edges <= 0 or min_component_edges <= 0 or max_corridors <= 0:
        raise ValueError("sample_size, top_edges, min_component_edges and max_corridors must be positive")

    projection = simple_undirected(graph)
    node_count = graph.number_of_nodes()
    directed_edge_count = graph.number_of_edges()
    estimated = node_count > sample_size
    if estimated:
        betweenness = nx.edge_betweenness_centrality(
            projection, k=sample_size, normalized=True, seed=seed
        )
    else:
        betweenness = nx.edge_betweenness_centrality(projection, normalized=True)

    ranked = sorted(
        betweenness.items(),
        key=lambda item: (-item[1], str(item[0][0]), str(item[0][1])),
    )
    top = ranked[:top_edges]

    top_graph = nx.Graph()
    top_graph.add_nodes_from(projection.nodes())
    for (u, v), _score in top:
        top_graph.add_edge(u, v)

    candidates: list[dict[str, Any]] = []
    for component in nx.connected_components(top_graph):
        if len(component) < 2:
            continue
        comp_edges = [
            (u, v, score)
            for (u, v), score in top
            if u in component and v in component
        ]
        if len(comp_edges) < min_component_edges:
            continue
        total_length_m = sum(_length_m(graph, u, v) for u, v, _s in comp_edges)
        directed_in_component = sum(
            1
            for u, v in graph.edges()
            if u in component and v in component
        )
        candidates.append(
            {
                "score": round(
                    sum(score * _length_m(graph, u, v) for u, v, score in comp_edges), 9
                ),
                "betweenness_sum": round(sum(s for _u, _v, s in comp_edges), 9),
                "edge_count": len(comp_edges),
                "directed_edge_count": directed_in_component,
                "node_count": len(component),
                "total_length_m": round(total_length_m, 3),
                "edges": [
                    {"u": str(u), "v": str(v), "betweenness": round(float(s), 9)}
                    for u, v, s in sorted(comp_edges, key=lambda e: (-e[2], str(e[0]), str(e[1])))
                ],
            }
        )

    candidates.sort(key=lambda c: (-c["score"], -c["betweenness_sum"], c["edges"][0]["u"]))
    corridors = [
        {"corridor_id": f"L2-C{index:03d}", **candidate}
        for index, candidate in enumerate(candidates[:max_corridors], start=1)
    ]

    return {
        "method": {
            "metric": "edge_betweenness_centrality",
            "projection": "simple_undirected",
            "estimated": estimated,
            "sample_size": sample_size if estimated else None,
            "seed": seed if estimated else None,
            "top_edges": top_edges,
            "min_component_edges": min_component_edges,
            "score": "sum(betweenness * length_m) over component top edges",
            "note": "Centrality ranks graph position, not traffic volume.",
        },
        "graph": {
            "node_count": node_count,
            "directed_edge_count": directed_edge_count,
            "projection_edge_count": projection.number_of_edges(),
        },
        "top_edges": [
            {"u": str(u), "v": str(v), "betweenness": round(float(s), 9)}
            for (u, v), s in top[:10]
        ],
        "corridors": corridors,
    }


def review_corridor_shortlist(
    payload: dict[str, Any],
    *,
    signal_node_ids: Any = (),
    max_shortlisted: int = 5,
    min_total_length_m: float = 1000.0,
) -> dict[str, Any]:
    """Review ranked corridor candidates into an L2 shortlist (M2-U3).

    Criteria, applied in the payload's existing rank order: a candidate is
    shortlist-eligible when ``total_length_m >= min_total_length_m``. The
    first ``max_shortlisted`` eligible candidates are shortlisted; the rest
    are deferred with a machine-readable reason. Each shortlisted corridor
    is annotated with the signal nodes (from ``signal_node_ids``) it
    touches, so L2 corridors intersecting L3 signalised junctions are
    visible without recomputing centrality. Deterministic.
    """
    if max_shortlisted <= 0:
        raise ValueError("max_shortlisted must be positive")
    if min_total_length_m < 0:
        raise ValueError("min_total_length_m must be non-negative")
    signal_set = {str(node) for node in signal_node_ids}

    shortlisted: list[dict[str, Any]] = []
    deferred: list[dict[str, Any]] = []
    for candidate in payload.get("corridors") or []:
        corridor_id = str(candidate.get("corridor_id", ""))
        length_m = float(candidate.get("total_length_m") or 0.0)
        if length_m < min_total_length_m:
            deferred.append({"corridor_id": corridor_id, "reason": "below_min_length"})
            continue
        if len(shortlisted) >= max_shortlisted:
            deferred.append({"corridor_id": corridor_id, "reason": "beyond_max_shortlisted"})
            continue
        touched = sorted(
            {
                endpoint
                for edge in candidate.get("edges") or []
                for endpoint in (str(edge.get("u", "")), str(edge.get("v", "")))
                if endpoint in signal_set
            }
        )
        shortlisted.append(
            {
                **candidate,
                "signal_intersects": bool(touched),
                "signal_node_ids": touched,
            }
        )

    return {
        "criteria": {
            "max_shortlisted": max_shortlisted,
            "min_total_length_m": min_total_length_m,
            "source_rank": "payload order (score=sum(betweenness*length_m), sampled betweenness)",
            "signal_node_count": len(signal_set),
        },
        "shortlisted": shortlisted,
        "deferred": deferred,
        "note": "Shortlist = L2 study hypotheses intersecting graph position; not measured traffic corridors.",
    }


__all__ = [
    "DEFAULT_MAX_CORRIDORS",
    "DEFAULT_MIN_COMPONENT_EDGES",
    "DEFAULT_SAMPLE_SIZE",
    "DEFAULT_TOP_EDGES",
    "review_corridor_shortlist",
    "select_corridor_candidates",
]
