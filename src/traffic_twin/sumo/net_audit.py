"""Structural audit of a converted SUMO network (S5, audit finding A7).

Answers, from the ``.net.xml`` itself and the OSM XML it was built from:

* how many junctions and edges are real, and how many are SUMO's internal
  (within-junction) elements,
* which share of the network each vehicle class can actually use,
* whether that usable network is strongly connected, and what is cut off,
* which traffic-light programs exist, which OSM signal each one came from, and
  whether it sits at a real intersection or on a plain stretch of road,
* which lane speeds and lane counts came from an OSM tag and which are
  netconvert type-map defaults.

Connectivity is computed on the **edge graph**: a vertex is a normal edge, and
an arc is a ``<connection>`` whose from-lane, to-lane and via-lane all admit the
class. Lane changing inside an edge is assumed possible, so the result is an
upper bound on reachability. Signal programs written by netconvert are
placeholders, not field timings, and nothing here is observed traffic.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import networkx as nx

DEFAULT_VCLASSES: tuple[str, ...] = ("passenger", "motorcycle", "bus", "truck")
SIGNAL_CLUSTER_RADIUS_M = 60.0
_WAY_ID = re.compile(r"^-?(\d+)(?:#.*)?$")


class NetAuditError(ValueError):
    """Raised when a network or OSM file cannot be audited."""


def permission_allows(allow: str | None, disallow: str | None, vclass: str) -> bool:
    """SUMO lane permission rule: ``allow`` is exclusive, else ``disallow`` applies."""
    if allow is not None and allow.strip():
        names = allow.split()
        return "all" in names or vclass in names
    names = (disallow or "").split()
    return "all" not in names and vclass not in names


@dataclass(frozen=True)
class Lane:
    speed: float
    length: float
    allow: str | None
    disallow: str | None

    def allows(self, vclass: str) -> bool:
        return permission_allows(self.allow, self.disallow, vclass)


@dataclass(frozen=True)
class Edge:
    id: str
    from_node: str
    to_node: str
    type: str
    lanes: tuple[Lane, ...]

    @property
    def length(self) -> float:
        return max((lane.length for lane in self.lanes), default=0.0)

    def allows(self, vclass: str) -> bool:
        return any(lane.allows(vclass) for lane in self.lanes)

    @property
    def way_id(self) -> str | None:
        """OSM way id encoded in a netconvert edge id (``-123#4`` -> ``123``)."""
        match = _WAY_ID.match(self.id)
        return match.group(1) if match else None


@dataclass(frozen=True)
class Junction:
    id: str
    type: str
    x: float
    y: float


@dataclass(frozen=True)
class Connection:
    from_edge: str
    to_edge: str
    from_lane: int
    to_lane: int
    via: str | None
    direction: str
    tl: str | None


@dataclass
class SumoNet:
    """The parts of a ``.net.xml`` the audit needs."""

    junctions: dict[str, Junction] = field(default_factory=dict)
    edges: dict[str, Edge] = field(default_factory=dict)
    connections: list[Connection] = field(default_factory=list)
    internal_lanes: dict[str, Lane] = field(default_factory=dict)
    tl_logics: dict[str, dict[str, Any]] = field(default_factory=dict)
    edge_functions: Counter[str] = field(default_factory=Counter)
    junction_types: Counter[str] = field(default_factory=Counter)
    internal_connection_count: int = 0
    type_speeds: dict[str, float] = field(default_factory=dict)
    net_offset: tuple[float, float] | None = None
    lefthand: bool = False


def _lanes(elem: ET.Element) -> list[tuple[str, Lane]]:
    return [
        (
            lane.get("id", ""),
            Lane(
                speed=float(lane.get("speed", "nan")),
                length=float(lane.get("length", "nan")),
                allow=lane.get("allow"),
                disallow=lane.get("disallow"),
            ),
        )
        for lane in elem.findall("lane")
    ]


def parse_sumo_net(path: str | Path) -> SumoNet:
    """Stream a ``.net.xml`` (the valley net is ~214 MB) into a :class:`SumoNet`."""
    net = SumoNet()
    root: ET.Element | None = None
    for event, elem in ET.iterparse(path, events=("start", "end")):
        if root is None:
            root = elem
            if elem.tag != "net":
                raise NetAuditError(f"not a SUMO network (root <{elem.tag}>): {path}")
            net.lefthand = (elem.get("lefthand") or "").lower() == "true"
            continue
        if event != "end":
            continue
        tag = elem.tag
        if tag == "edge":
            edge_id = elem.get("id", "")
            function = elem.get("function") or "normal"
            net.edge_functions[function] += 1
            lanes = _lanes(elem)
            if function == "internal" or edge_id.startswith(":"):
                net.internal_lanes.update(lanes)
            else:
                net.edges[edge_id] = Edge(
                    id=edge_id,
                    from_node=elem.get("from", ""),
                    to_node=elem.get("to", ""),
                    type=elem.get("type") or "(none)",
                    lanes=tuple(lane for _, lane in lanes),
                )
        elif tag == "junction":
            junction_id = elem.get("id", "")
            kind = elem.get("type", "?")
            net.junction_types[kind] += 1
            if kind != "internal":
                net.junctions[junction_id] = Junction(
                    junction_id, kind, float(elem.get("x", "nan")), float(elem.get("y", "nan"))
                )
        elif tag == "connection":
            source = elem.get("from", "")
            if source.startswith(":"):
                net.internal_connection_count += 1
            else:
                net.connections.append(
                    Connection(
                        source,
                        elem.get("to", ""),
                        int(elem.get("fromLane", "0")),
                        int(elem.get("toLane", "0")),
                        elem.get("via"),
                        elem.get("dir", ""),
                        elem.get("tl"),
                    )
                )
        elif tag == "tlLogic":
            phases = [
                (float(phase.get("duration", "nan")), phase.get("state", ""))
                for phase in elem.findall("phase")
            ]
            net.tl_logics[elem.get("id", "")] = {"type": elem.get("type"), "phases": phases}
        elif tag == "type":
            if elem.get("speed"):
                net.type_speeds[elem.get("id", "")] = float(elem.get("speed", "nan"))
        elif tag == "location":
            raw = (elem.get("netOffset") or "").split(",")
            if len(raw) == 2:
                net.net_offset = (float(raw[0]), float(raw[1]))
        elif tag in {"lane", "phase", "param", "request", "neigh"}:
            continue  # read through the parent element
        elem.clear()
        root.clear()
    if not net.edges:
        raise NetAuditError(f"network has no normal edges: {path}")
    return net


def _share(part: float, whole: float) -> float | None:
    return round(part / whole, 6) if whole else None


def usable_edge_graph(net: SumoNet, vclass: str) -> nx.DiGraph:
    """Edge graph for one class (see module docstring for the arc rule)."""
    graph = nx.DiGraph()
    graph.add_nodes_from(edge_id for edge_id, edge in net.edges.items() if edge.allows(vclass))
    for conn in net.connections:
        source, target = net.edges.get(conn.from_edge), net.edges.get(conn.to_edge)
        if source is None or target is None:
            continue
        if conn.from_lane >= len(source.lanes) or conn.to_lane >= len(target.lanes):
            raise NetAuditError(f"connection {conn.from_edge}->{conn.to_edge} names a missing lane")
        if not source.lanes[conn.from_lane].allows(vclass):
            continue
        if not target.lanes[conn.to_lane].allows(vclass):
            continue
        if conn.via is not None:
            via = net.internal_lanes.get(conn.via)
            if via is not None and not via.allows(vclass):
                continue
        graph.add_edge(conn.from_edge, conn.to_edge)
    return graph


def _closure(graph: nx.DiGraph, seeds: Iterable[str], *, reverse: bool) -> set[str]:
    step = graph.predecessors if reverse else graph.successors
    seen = set(seeds)
    stack = list(seen)
    while stack:
        for nxt in step(stack.pop()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def largest_scc(graph: nx.DiGraph) -> set[str]:
    """Largest strongly connected component; ties go to the smallest edge id."""
    best: set[str] = set()
    for component in nx.strongly_connected_components(graph):
        if len(component) > len(best) or (
            len(component) == len(best) and min(component) < min(best)
        ):
            best = component
    return best


def connectivity_report(net: SumoNet, vclass: str) -> dict[str, Any]:
    """Permissions, dead ends, SCCs and reachability for one vehicle class."""
    graph = usable_edge_graph(net, vclass)
    all_km = sum(edge.length for edge in net.edges.values()) / 1000.0

    def km(ids: Iterable[str]) -> float:
        return sum(net.edges[i].length for i in ids) / 1000.0

    usable = set(graph)
    usable_km = km(usable)
    sizes = sorted((len(c) for c in nx.strongly_connected_components(graph)), reverse=True)
    core = largest_scc(graph)
    reachable = _closure(graph, core, reverse=False)
    reaching = _closure(graph, core, reverse=True)

    def part(ids: set[str]) -> dict[str, Any]:
        length = km(ids)
        return {
            "edges": len(ids),
            "share_of_usable_edges": _share(len(ids), len(usable)),
            "length_km": round(length, 3),
            "share_of_usable_length": _share(length, usable_km),
        }

    no_successor = {e for e in usable if graph.out_degree(e) == 0}
    no_predecessor = {e for e in usable if graph.in_degree(e) == 0}
    turnaround_only = {
        e
        for e in usable - no_successor
        if all(
            net.edges[s].from_node == net.edges[e].to_node
            and net.edges[s].to_node == net.edges[e].from_node
            for s in graph.successors(e)
        )
    }
    return {
        "usable_edges": len(usable),
        "share_of_all_edges": _share(len(usable), len(net.edges)),
        "usable_length_km": round(usable_km, 3),
        "share_of_all_length": _share(usable_km, all_km),
        "edge_graph_arcs": graph.number_of_edges(),
        "edges_without_successor": len(no_successor),
        "edges_without_predecessor": len(no_predecessor),
        "edges_with_turnaround_only": len(turnaround_only),
        "scc_count": len(sizes),
        "scc_singletons": sum(1 for size in sizes if size == 1),
        "scc_largest_sizes": sizes[:10],
        "largest_scc": part(core),
        "reachable_from_largest_scc": part(reachable),
        "can_reach_largest_scc": part(reaching),
        "outside_largest_scc": part(usable - core),
        "disconnected_from_largest_scc": part(usable - reachable - reaching),
    }


def junction_report(net: SumoNet) -> dict[str, Any]:
    """Counts with and without internal elements, and topological dead ends."""
    neighbours: dict[str, set[str]] = defaultdict(set)
    for edge in net.edges.values():
        neighbours[edge.from_node].add(edge.to_node)
        neighbours[edge.to_node].add(edge.from_node)
    degree = Counter(min(len(neighbours.get(j, ())), 5) for j in net.junctions)
    internal_edges = net.edge_functions.get("internal", 0)
    internal_junctions = net.junction_types.get("internal", 0)
    return {
        "junctions_total": sum(net.junction_types.values()),
        "junctions_internal": internal_junctions,
        "junctions_real": len(net.junctions),
        "junction_types": dict(sorted(net.junction_types.items())),
        "edges_total": sum(net.edge_functions.values()),
        "edges_internal": internal_edges,
        "edges_real": len(net.edges),
        "edge_functions": dict(sorted(net.edge_functions.items())),
        "connections_between_real_edges": len(net.connections),
        "connections_internal": net.internal_connection_count,
        "real_edge_length_km": round(sum(e.length for e in net.edges.values()) / 1000.0, 3),
        "junction_neighbour_degree": {
            ("5+" if k == 5 else str(k)): degree[k] for k in sorted(degree)
        },
        "cul_de_sac_junctions": degree[1],
        "isolated_junctions": degree[0],
    }


@dataclass(frozen=True)
class OsmTags:
    """Way tags and signal nodes read from the OSM XML the net was built from."""

    way_tags: Mapping[str, Mapping[str, str]]
    signal_nodes: Mapping[str, tuple[float, float]]  # id -> (lon, lat)
    signal_tags: Mapping[str, Mapping[str, str]]
    relation_count: int
    restriction_count: int


def read_osm_tags(path: str | Path) -> OsmTags:
    ways: dict[str, dict[str, str]] = {}
    signals: dict[str, tuple[float, float]] = {}
    signal_tags: dict[str, dict[str, str]] = {}
    relations = restrictions = 0
    root: ET.Element | None = None
    for event, elem in ET.iterparse(path, events=("start", "end")):
        if root is None:
            root = elem
            if elem.tag != "osm":
                raise NetAuditError(f"not an OSM XML file (root <{elem.tag}>): {path}")
            continue
        if event != "end" or elem.tag not in {"node", "way", "relation"}:
            continue
        tags = {t.get("k", ""): t.get("v", "") for t in elem.findall("tag")}
        if elem.tag == "way":
            ways[elem.get("id", "")] = tags
        elif elem.tag == "node":
            if tags.get("highway") == "traffic_signals":
                node_id = elem.get("id", "")
                signals[node_id] = (float(elem.get("lon", "nan")), float(elem.get("lat", "nan")))
                signal_tags[node_id] = tags
        else:
            relations += 1
            restrictions += int(tags.get("type", "").startswith("restriction"))
        root.clear()
    return OsmTags(ways, signals, signal_tags, relations, restrictions)


def _clusters(points: Sequence[tuple[str, float, float]], radius: float) -> list[list[str]]:
    """Single-linkage clusters: points closer than ``radius`` share a cluster."""
    graph = nx.Graph()
    graph.add_nodes_from(p[0] for p in points)
    for i, (id_a, xa, ya) in enumerate(points):
        for id_b, xb, yb in points[i + 1 :]:
            if math.hypot(xa - xb, ya - yb) < radius:
                graph.add_edge(id_a, id_b)
    return sorted((sorted(c) for c in nx.connected_components(graph)), key=lambda c: (-len(c), c))


def signal_report(
    net: SumoNet,
    osm: OsmTags,
    *,
    vclass: str = "passenger",
    cluster_radius_m: float = SIGNAL_CLUSTER_RADIUS_M,
) -> dict[str, Any]:
    """Match tlLogics to OSM signal nodes and describe what each one controls.

    ``legs`` is the number of neighbouring junctions reachable over edges the
    class may use. A signal with two legs or fewer is on a plain stretch of road
    (a pedestrian crossing, or a stop-line node of a larger intersection), so it
    is not by itself an intersection that a controller study can use.
    """
    incoming: dict[str, list[str]] = defaultdict(list)
    legs: dict[str, set[str]] = defaultdict(set)
    for edge in net.edges.values():
        if edge.allows(vclass):
            incoming[edge.to_node].append(edge.id)
            legs[edge.to_node].add(edge.from_node)
            legs[edge.from_node].add(edge.to_node)
    links = Counter(conn.tl for conn in net.connections if conn.tl)

    rows: list[dict[str, Any]] = []
    for tl_id in sorted(net.tl_logics):
        logic = net.tl_logics[tl_id]
        junction = net.junctions.get(tl_id)
        approaches = sorted(incoming.get(tl_id, ()))
        leg_count = len(legs.get(tl_id, ()))
        names = sorted(
            {
                name
                for edge_id in approaches
                if (name := osm.way_tags.get(net.edges[edge_id].way_id or "", {}).get("name"))
            }
        )
        rows.append(
            {
                "tl_id": tl_id,
                "osm_signal_node": tl_id in osm.signal_nodes,
                "lon_lat": list(osm.signal_nodes[tl_id]) if tl_id in osm.signal_nodes else None,
                "xy": [junction.x, junction.y] if junction else None,
                "legs": leg_count,
                "approach_edges": len(approaches),
                "approach_types": dict(
                    sorted(Counter(net.edges[e].type for e in approaches).items())
                ),
                "approach_names": names,
                "controlled_links": links.get(tl_id, 0),
                "phases": len(logic["phases"]),
                "placeholder_cycle_s": round(sum(d for d, _ in logic["phases"]), 3),
                "is_intersection": leg_count >= 3,
            }
        )
    points = [(r["tl_id"], r["xy"][0], r["xy"][1]) for r in rows if r["xy"]]
    clusters = _clusters(points, cluster_radius_m)
    by_id = {r["tl_id"]: r for r in rows}
    osm_ids, tl_ids = set(osm.signal_nodes), set(net.tl_logics)
    return {
        "tl_logics": len(tl_ids),
        "traffic_light_junctions": net.junction_types.get("traffic_light", 0),
        "osm_signal_nodes": len(osm_ids),
        "matched_by_id": len(osm_ids & tl_ids),
        "osm_signals_without_tl": sorted(osm_ids - tl_ids),
        "tl_without_osm_signal": sorted(tl_ids - osm_ids),
        "legs_distribution": {
            str(k): v for k, v in sorted(Counter(r["legs"] for r in rows).items())
        },
        "at_intersections": sum(r["is_intersection"] for r in rows),
        "not_at_intersections": sum(not r["is_intersection"] for r in rows),
        "cluster_radius_m": cluster_radius_m,
        "cluster_count": len(clusters),
        "multi_signal_clusters": [c for c in clusters if len(c) > 1],
        "clusters_containing_an_intersection": sum(
            any(by_id[i]["is_intersection"] for i in c) for c in clusters
        ),
        "timings": "netconvert placeholders; no observed cycle, split or offset exists",
        "signals": rows,
    }


def attribute_origin_report(net: SumoNet, osm: OsmTags) -> dict[str, Any]:
    """Split lane speeds and lane counts into OSM-tagged and type-map default.

    An edge counts as tagged when its OSM way carries ``maxspeed`` (any
    variant) or ``lanes``. The tag's value may still have been unusable for
    netconvert, so "tagged" is an upper bound on observed values.
    """
    buckets: dict[str, dict[str, Any]] = {}
    unmatched = 0
    total_km = speed_tag_km = lanes_tag_km = 0.0
    speed_tagged = lanes_tagged = 0
    for edge in net.edges.values():
        tags = osm.way_tags.get(edge.way_id or "")
        if tags is None:
            unmatched += 1
            tags = {}
        has_speed = any(k == "maxspeed" or k.startswith("maxspeed:") for k in tags)
        has_lanes = any(k == "lanes" or k.startswith("lanes:") for k in tags)
        length = edge.length / 1000.0
        total_km += length
        speed_tag_km += length * has_speed
        lanes_tag_km += length * has_lanes
        speed_tagged += has_speed
        lanes_tagged += has_lanes
        bucket = buckets.setdefault(
            edge.type, {"edges": 0, "km": 0.0, "tagged_km": 0.0, "speed_km": Counter()}
        )
        bucket["edges"] += 1
        bucket["km"] += length
        bucket["tagged_km"] += length * has_speed
        for speed in {round(lane.speed * 3.6, 1) for lane in edge.lanes}:
            bucket["speed_km"][speed] += length
    by_type = {}
    for name in sorted(buckets):
        bucket = buckets[name]
        default = net.type_speeds.get(name)
        dominant = min(bucket["speed_km"].items(), key=lambda kv: (-kv[1], kv[0]))[0]
        by_type[name] = {
            "edges": bucket["edges"],
            "length_km": round(bucket["km"], 3),
            "typemap_default_kmh": None if default is None else round(default * 3.6, 1),
            "dominant_speed_kmh": dominant,
            "share_of_length_with_osm_maxspeed": _share(bucket["tagged_km"], bucket["km"]),
        }
    return {
        "edges_without_matching_way": unmatched,
        "edges_with_osm_maxspeed": speed_tagged,
        "edges_with_osm_lanes": lanes_tagged,
        "share_of_length_with_osm_maxspeed": _share(speed_tag_km, total_km),
        "share_of_length_with_osm_lanes": _share(lanes_tag_km, total_km),
        "by_type": by_type,
    }


def audit_network(
    net: SumoNet, osm: OsmTags, *, vclasses: Sequence[str] = DEFAULT_VCLASSES
) -> dict[str, Any]:
    """Full structural audit as a JSON-serialisable mapping."""
    if not vclasses:
        raise NetAuditError("at least one vehicle class is required")
    return {
        "lefthand": net.lefthand,
        "counts": junction_report(net),
        "connectivity": {vclass: connectivity_report(net, vclass) for vclass in vclasses},
        "signals": signal_report(net, osm, vclass=vclasses[0]),
        "attribute_origin": attribute_origin_report(net, osm),
        "turn_restrictions": {
            "osm_relations": osm.relation_count,
            "osm_restriction_relations": osm.restriction_count,
        },
    }


__all__ = [
    "Connection",
    "DEFAULT_VCLASSES",
    "Edge",
    "Junction",
    "Lane",
    "NetAuditError",
    "OsmTags",
    "SIGNAL_CLUSTER_RADIUS_M",
    "SumoNet",
    "attribute_origin_report",
    "audit_network",
    "connectivity_report",
    "junction_report",
    "largest_scc",
    "parse_sumo_net",
    "permission_allows",
    "read_osm_tags",
    "signal_report",
    "usable_edge_graph",
]
