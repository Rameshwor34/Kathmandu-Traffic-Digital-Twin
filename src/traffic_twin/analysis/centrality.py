"""Centrality metrics with explicit exact/estimated labelling.

Betweenness centrality is cubic in the node count and is therefore computed
exactly only below a documented threshold. Above it, the module samples a fixed
number of source nodes with a fixed seed and reports the result as
``estimated`` with its sampling parameters attached.

PageRank is implemented here as an explicit power iteration rather than by
delegating to a solver that needs SciPy: SciPy is not a dependency of this
project, and a road graph of this size does not require it. The iteration
parameters and its convergence criterion are part of the metric's record.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import (
    METHOD_ESTIMATED,
    METHOD_EXACT,
    STATUS_WARNING,
    AnalysisError,
    MetricResult,
    require_directed_multigraph,
    section,
    simple_undirected,
)

#: Above this node count, betweenness is estimated from a sample of sources.
EXACT_BETWEENNESS_LIMIT = 1000

DEFAULT_SAMPLE_SIZE = 256
DEFAULT_SEED = 20261205
DEFAULT_TOP_K = 20

PAGERANK_ALPHA = 0.85
PAGERANK_MAX_ITER = 200
PAGERANK_TOLERANCE = 1.0e-10


def pagerank(
    graph: nx.MultiDiGraph,
    *,
    alpha: float = PAGERANK_ALPHA,
    max_iter: int = PAGERANK_MAX_ITER,
    tol: float = PAGERANK_TOLERANCE,
) -> dict[Any, float]:
    """PageRank by power iteration on the directed graph.

    Direction matters: mass flows along edge direction. Dangling nodes (no
    outgoing edge) redistribute their mass uniformly, which is the standard
    treatment and is stated here because it affects the result.

    Raises:
        AnalysisError: the graph is empty, parameters are invalid, or the
            iteration does not converge within ``max_iter``.
    """
    node_count = graph.number_of_nodes()
    if node_count == 0:
        raise AnalysisError("PageRank requires a non-empty graph")
    if not 0.0 < alpha < 1.0:
        raise AnalysisError("alpha must be strictly between 0 and 1")
    if max_iter <= 0:
        raise AnalysisError("max_iter must be positive")
    if tol <= 0:
        raise AnalysisError("tol must be positive")

    nodes = list(graph.nodes())
    scores = {node: 1.0 / node_count for node in nodes}
    out_degree = {node: graph.out_degree(node) for node in nodes}
    successors = {node: [target for target in graph.successors(node)] for node in nodes}

    for _ in range(max_iter):
        dangling_mass = sum(
            scores[node] for node in nodes if out_degree[node] == 0
        )
        base = (1.0 - alpha) / node_count + alpha * dangling_mass / node_count
        updated = {node: base for node in nodes}
        for node in nodes:
            degree = out_degree[node]
            if degree == 0:
                continue
            contribution = alpha * scores[node] / degree
            for target in successors[node]:
                updated[target] += contribution
        error = max(abs(updated[node] - scores[node]) for node in nodes)
        scores = updated
        if error < tol:
            return scores

    raise AnalysisError(
        f"PageRank did not converge within {max_iter} iterations at tolerance {tol}"
    )


def _top_nodes(scores: dict[Any, float], k: int) -> list[dict[str, Any]]:
    ranked = sorted(scores.items(), key=lambda item: (-item[1], str(item[0])))
    return [
        {"node_id": str(node), "score": round(float(score), 9)}
        for node, score in ranked[:k]
    ]


def analyze_centrality(
    graph: nx.MultiDiGraph,
    *,
    exact_betweenness_limit: int = EXACT_BETWEENNESS_LIMIT,
    sample_size: int = DEFAULT_SAMPLE_SIZE,
    seed: int = DEFAULT_SEED,
    top_k: int = DEFAULT_TOP_K,
) -> dict[str, Any]:
    """Compute degree, betweenness and PageRank centrality."""
    require_directed_multigraph(graph)
    if exact_betweenness_limit < 0:
        raise AnalysisError("exact_betweenness_limit must not be negative")
    if sample_size <= 0:
        raise AnalysisError("sample_size must be positive")
    if top_k <= 0:
        raise AnalysisError("top_k must be positive")

    projection = simple_undirected(graph)
    degree_scores = nx.degree_centrality(projection)

    node_count = graph.number_of_nodes()
    exact = node_count <= exact_betweenness_limit

    if exact:
        betweenness = nx.betweenness_centrality(projection, normalized=True)
        betweenness_metric = MetricResult(
            name="max_betweenness_centrality",
            value=max(betweenness.values(), default=0.0),
            method=METHOD_EXACT,
            note="normalized betweenness on the simple undirected projection",
            parameters={"projection": "simple_undirected", "node_count": node_count},
        )
    else:
        sources = min(sample_size, node_count)
        betweenness = nx.betweenness_centrality(
            projection,
            k=sources,
            normalized=True,
            seed=seed,
        )
        betweenness_metric = MetricResult(
            name="max_betweenness_centrality",
            value=max(betweenness.values(), default=0.0),
            method=METHOD_ESTIMATED,
            status=STATUS_WARNING,
            note="sampled betweenness; treat as an estimate, not a measurement",
            parameters={
                "approximation": f"k={sources} sampled sources",
                "sample_size": sources,
                "seed": seed,
                "projection": "simple_undirected",
                "exact_limit": exact_betweenness_limit,
                "node_count": node_count,
            },
        )

    rank = pagerank(graph)

    metrics: dict[str, MetricResult] = {
        "degree_centrality_is_exact": MetricResult(
            name="degree_centrality_is_exact", value=True
        ),
        "max_degree_centrality": MetricResult(
            name="max_degree_centrality",
            value=max(degree_scores.values(), default=0.0),
            method=METHOD_EXACT,
            parameters={"projection": "simple_undirected"},
        ),
        "betweenness_computed_exactly": MetricResult(
            name="betweenness_computed_exactly", value=exact
        ),
        "max_betweenness_centrality": betweenness_metric,
        "max_pagerank": MetricResult(
            name="max_pagerank",
            value=max(rank.values(), default=0.0),
            method=METHOD_EXACT,
            note=(
                "PageRank by power iteration on the directed graph, so direction "
                "affects the result; dangling-node mass is redistributed uniformly"
            ),
            parameters={
                "alpha": PAGERANK_ALPHA,
                "max_iter": PAGERANK_MAX_ITER,
                "tolerance": PAGERANK_TOLERANCE,
                "implementation": "power_iteration",
            },
        ),
    }

    payload = section(
        "centrality",
        metrics,
        notes=[
            "Centrality ranks position in the graph, not traffic volume or importance "
            "to travellers.",
            "Betweenness uses the undirected projection; PageRank uses directed edges.",
        ],
        warnings=(
            [
                "betweenness was estimated from a sample because the graph exceeds "
                f"the exact limit of {exact_betweenness_limit} nodes"
            ]
            if not exact
            else []
        ),
    )
    payload["top_degree_centrality"] = _top_nodes(degree_scores, top_k)
    payload["top_betweenness_centrality"] = _top_nodes(betweenness, top_k)
    payload["top_pagerank"] = _top_nodes(rank, top_k)
    payload["sampling"] = {
        "exact": exact,
        "sample_size": None if exact else min(sample_size, node_count),
        "seed": None if exact else seed,
        "exact_limit": exact_betweenness_limit,
    }
    return payload


__all__ = [
    "DEFAULT_SAMPLE_SIZE",
    "DEFAULT_SEED",
    "DEFAULT_TOP_K",
    "EXACT_BETWEENNESS_LIMIT",
    "PAGERANK_ALPHA",
    "PAGERANK_MAX_ITER",
    "PAGERANK_TOLERANCE",
    "analyze_centrality",
    "pagerank",
]
