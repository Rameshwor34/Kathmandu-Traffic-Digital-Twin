"""Road and traffic-control attribute preservation.

Attributes are preserved **only where the source provides them**. Nothing here
manufactures a traffic signal, a speed limit, or a lane count; the module only
declares which source attributes matter, checks that they survived, and reports
how much of the graph actually carries them.

A missing value is reported as a count of ways *without* the tag. Reporting
"signal nodes: 0" without saying whether zero were found or zero were retained
would be ambiguous, so both counts are reported.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

import networkx as nx

#: OSM node tags that must survive graph construction. Traffic-control
#: semantics live on nodes, so losing these loses the signals themselves.
POLICY_NODE_TAGS = (
    "highway",
    "junction",
    "traffic_signals",
    "traffic_signals:direction",
    "crossing",
    "name",
    "name:ne",
    "public_transport",
    "designation",
)

#: Edge attributes every included edge must carry after a round trip.
REQUIRED_EDGE_ATTRIBUTES = ("osmid", "highway", "length", "traffic_twin_policy_id")

#: Edge attributes whose numeric value must be preserved exactly.
NUMERIC_EDGE_ATTRIBUTES = ("length",)

#: Optional edge attributes preserved when the source provides them.
OPTIONAL_EDGE_ATTRIBUTES = (
    "name",
    "lanes",
    "maxspeed",
    "oneway",
    "bridge",
    "tunnel",
    "ref",
    "geometry",
)

TRAFFIC_CONTROL_TAG = "highway"
TRAFFIC_SIGNAL_VALUE = "traffic_signals"
JUNCTION_TAG = "junction"
CROSSING_TAG = "crossing"


class AttributeError_(ValueError):
    """Raised when required preserved attributes are missing or malformed."""


def signal_node_ids(graph: nx.Graph) -> list[str]:
    """Return sorted traffic-signal node IDs found in the graph."""
    return sorted(
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if str(data.get(TRAFFIC_CONTROL_TAG, "")) == TRAFFIC_SIGNAL_VALUE
    )


def junction_node_ids(graph: nx.Graph) -> list[str]:
    """Return sorted nodes carrying an explicit OSM junction tag."""
    return sorted(
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if JUNCTION_TAG in data
    )


def crossing_node_ids(graph: nx.Graph) -> list[str]:
    """Return sorted nodes carrying an explicit OSM crossing tag."""
    return sorted(
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if CROSSING_TAG in data
    )


def edge_attributes(graph: nx.Graph) -> list[dict[str, Any]]:
    """Materialise edge attribute mappings in a stable order."""
    rows = []
    for u, v, key, data in sorted(
        graph.edges(keys=True, data=True),
        key=lambda item: (str(item[0]), str(item[1]), str(item[2])),
    ):
        rows.append({"u": str(u), "v": str(v), "key": str(key), "data": data})
    return rows


def assert_required_attributes(
    graph: nx.Graph,
    *,
    required: Iterable[str] = REQUIRED_EDGE_ATTRIBUTES,
) -> None:
    """Raise when any edge is missing a required preserved attribute.

    Only edges are checked: an empty graph raises too, because a road graph with
    no edges cannot have satisfied attribute preservation.
    """
    required_tuple = tuple(required)
    if graph.number_of_edges() == 0:
        raise AttributeError_(
            "graph has no edges; attribute preservation cannot be verified"
        )
    missing: list[str] = []
    for u, v, key in graph.edges(keys=True):
        data = graph.get_edge_data(u, v, key) or {}
        for attribute in required_tuple:
            if attribute not in data:
                missing.append(f"{u}->{v}#{key}:{attribute}")
                if len(missing) >= 10:
                    break
        if len(missing) >= 10:
            break
    if missing:
        raise AttributeError_(
            "required preserved edge attributes are missing: " + ", ".join(missing)
        )


def attribute_coverage(graph: nx.Graph) -> dict[str, int]:
    """Count edges carrying each preserved attribute, plus totals."""
    coverage = {
        f"edges_with_{name}": 0 for name in (*REQUIRED_EDGE_ATTRIBUTES, *OPTIONAL_EDGE_ATTRIBUTES)
    }
    edges = list(graph.edges(keys=True, data=True))
    for _, _, _, data in edges:
        for name in (*REQUIRED_EDGE_ATTRIBUTES, *OPTIONAL_EDGE_ATTRIBUTES):
            if name in data:
                coverage[f"edges_with_{name}"] += 1
    result = {"directed_edge_count": len(edges), **coverage}
    result["traffic_signal_node_count"] = len(signal_node_ids(graph))
    result["junction_node_count"] = len(junction_node_ids(graph))
    result["crossing_node_count"] = len(crossing_node_ids(graph))
    return result


def node_tag_coverage(graph: nx.Graph) -> dict[str, int]:
    """Count nodes carrying each preserved node tag."""
    nodes = list(graph.nodes(data=True))
    coverage = {"node_count": len(nodes)}
    for tag in POLICY_NODE_TAGS:
        coverage[f"nodes_with_{tag.replace(':', '_')}"] = sum(
            1 for _, data in nodes if tag in data
        )
    return coverage


def preserved_attribute_names(graph: nx.Graph) -> dict[str, list[str]]:
    """List the attribute names actually present on nodes and edges."""
    node_names: set[str] = set()
    for _, data in graph.nodes(data=True):
        node_names.update(str(key) for key in data)
    edge_names: set[str] = set()
    for _, _, _, data in graph.edges(keys=True, data=True):
        edge_names.update(str(key) for key in data)
    return {
        "node_attributes": sorted(node_names),
        "edge_attributes": sorted(edge_names),
    }


def numeric_attribute_is_finite(graph: nx.Graph, name: str) -> list[str]:
    """Return edge identities whose numeric attribute is non-finite."""
    import math

    offending: list[str] = []
    for u, v, key, data in graph.edges(keys=True, data=True):
        if name not in data:
            continue
        try:
            value = float(data[name])
        except (TypeError, ValueError):
            offending.append(f"{u}->{v}#{key}")
            continue
        if not math.isfinite(value):
            offending.append(f"{u}->{v}#{key}")
    return offending


def traffic_control_summary(graph: nx.Graph) -> Mapping[str, Any]:
    """Summarise preserved traffic-control infrastructure without overclaiming."""
    return {
        "traffic_signal_node_count": len(signal_node_ids(graph)),
        "traffic_signal_node_ids": signal_node_ids(graph),
        "junction_node_count": len(junction_node_ids(graph)),
        "crossing_node_count": len(crossing_node_ids(graph)),
        "completeness": "unknown",
        "completeness_note": (
            "OSM traffic-control tagging is community-maintained; this inventory "
            "records what the source contained and does not establish that every "
            "physical signal in the study area is present"
        ),
    }


__all__ = [
    "AttributeError_",
    "CROSSING_TAG",
    "JUNCTION_TAG",
    "NUMERIC_EDGE_ATTRIBUTES",
    "OPTIONAL_EDGE_ATTRIBUTES",
    "POLICY_NODE_TAGS",
    "REQUIRED_EDGE_ATTRIBUTES",
    "TRAFFIC_CONTROL_TAG",
    "TRAFFIC_SIGNAL_VALUE",
    "assert_required_attributes",
    "attribute_coverage",
    "crossing_node_ids",
    "edge_attributes",
    "junction_node_ids",
    "node_tag_coverage",
    "numeric_attribute_is_finite",
    "preserved_attribute_names",
    "signal_node_ids",
    "traffic_control_summary",
]
