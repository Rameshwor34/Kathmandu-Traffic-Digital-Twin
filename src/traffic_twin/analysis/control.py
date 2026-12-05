"""Traffic-signal and control-node inventory analysis.

This module inventories what the *source graph* contains. It cannot establish
that the inventory is complete: OSM traffic-control tagging is community
maintained, and a missing signal tag is indistinguishable from a junction without
a signal.

Signal *locations* are one thing; signal *programs*, phases and timings are
another. OSM rarely carries the latter, and nothing here invents them. Any
simulation timing used later must be labelled synthetic.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

import networkx as nx

from traffic_twin.analysis.contracts import (
    STATUS_NOT_AVAILABLE,
    STATUS_WARNING,
    METHOD_NOT_COMPUTED,
    MetricResult,
    require_directed_multigraph,
    section,
)

SIGNAL_TAG = "highway"
SIGNAL_VALUE = "traffic_signals"
SIGNAL_PARAMETER_TAGS = (
    "traffic_signals",
    "traffic_signals:direction",
    "traffic_signals:countdown",
)

COMPLETENESS_STATEMENT = (
    "The number of traffic signals recorded here is what the source data "
    "contained. It is not evidence that every physical signal in the study area "
    "is present, and no signal program, phase or timing is derived from it."
)


def _signal_nodes(graph: nx.MultiDiGraph) -> list[Any]:
    return sorted(
        (node for node, data in graph.nodes(data=True)
         if str(data.get(SIGNAL_TAG, "")) == SIGNAL_VALUE),
        key=str,
    )


def analyze_control_nodes(
    graph: nx.MultiDiGraph,
    *,
    reloaded: nx.MultiDiGraph | None = None,
) -> dict[str, Any]:
    """Inventory traffic-control nodes, optionally checking GraphML retention.

    Args:
        graph: the authoritative graph.
        reloaded: an optional graph loaded back from GraphML. When supplied, the
            signal inventory is compared so a serialization loss becomes visible.
    """
    require_directed_multigraph(graph)

    signals = _signal_nodes(graph)
    node_count = graph.number_of_nodes()

    connected_edges = 0
    for node in signals:
        connected_edges += graph.in_degree(node) + graph.out_degree(node)

    parameter_counts = Counter()
    for node in signals:
        for tag in SIGNAL_PARAMETER_TAGS[1:]:
            if tag in graph.nodes[node]:
                parameter_counts[tag] += 1

    missing_parameter_count = sum(
        1 for node in signals if not any(tag in graph.nodes[node] for tag in SIGNAL_PARAMETER_TAGS[1:])
    )

    xs: list[float] = []
    ys: list[float] = []
    for node in signals:
        data = graph.nodes[node]
        try:
            lon = float(data["x"])
            lat = float(data["y"])
        except (KeyError, TypeError, ValueError):
            continue
        if math.isfinite(lon) and math.isfinite(lat):
            xs.append(lon)
            ys.append(lat)

    signal_fraction = (len(signals) / node_count) if node_count else 0.0

    metrics: dict[str, MetricResult] = {
        "traffic_signal_node_count": MetricResult(
            name="traffic_signal_node_count",
            value=len(signals),
            unit="nodes",
            status=STATUS_WARNING,
            note=COMPLETENESS_STATEMENT,
        ),
        "traffic_signal_node_fraction": MetricResult(
            name="traffic_signal_node_fraction",
            value=signal_fraction,
            unit="fraction of nodes",
        ),
        "signal_connected_edge_count": MetricResult(
            name="signal_connected_edge_count",
            value=connected_edges,
            unit="edges",
            note="incoming plus outgoing edges at signal nodes",
        ),
        "signals_without_parameter_tags": MetricResult(
            name="signals_without_parameter_tags",
            value=missing_parameter_count,
            unit="nodes",
            note="signals with no direction, countdown or type sub-tag",
        ),
        "signal_program_available": MetricResult(
            name="signal_program_available",
            value=None,
            status=STATUS_NOT_AVAILABLE,
            method=METHOD_NOT_COMPUTED,
            note=(
                "signal programs, phases and timings are not present in this source "
                "and are never inferred; synthetic programs must be labelled"
            ),
        ),
    }

    if reloaded is not None:
        reloaded_signals = _signal_nodes(reloaded)
        retained = len(set(map(str, signals)) & set(map(str, reloaded_signals)))
        metrics["signals_retained_after_reload"] = MetricResult(
            name="signals_retained_after_reload",
            value=retained,
            unit="nodes",
            status=(
                STATUS_WARNING if retained != len(signals) else "OK"
            ),
            note="GraphML retention check for the traffic-control inventory",
        )

    payload = section(
        "control_nodes",
        metrics,
        notes=[
            COMPLETENESS_STATEMENT,
            "Signal locations are not signal timings: no program is derived here.",
        ],
        warnings=(
            [
                f"{len(signals)} signal node(s) found; completeness of this inventory "
                "is unknown"
            ]
            if signals
            else ["no traffic-signal nodes were found in this graph"]
        ),
    )
    payload["traffic_signal_node_ids"] = [str(node) for node in signals][:100]
    payload["traffic_signal_node_ids_truncated"] = len(signals) > 100
    payload["signal_parameter_tag_counts"] = dict(sorted(parameter_counts.items()))
    payload["signal_spatial_bounds"] = (
        [min(xs), min(ys), max(xs), max(ys)] if xs and ys else None
    )
    payload["completeness"] = "unknown"
    return payload


__all__ = [
    "COMPLETENESS_STATEMENT",
    "SIGNAL_PARAMETER_TAGS",
    "SIGNAL_TAG",
    "SIGNAL_VALUE",
    "analyze_control_nodes",
]
