"""Check that a declared signal corridor exists in a SUMO network (S5b)."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping

import networkx as nx
import yaml

from traffic_twin.sumo.net_audit import SumoNet, usable_edge_graph

POSITION_TOLERANCE_M = 30.0


class CorridorError(ValueError):
    """Raised when a corridor file is unusable."""


def load_corridor(path: str | Path) -> dict[str, Any]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    junctions = raw.get("junctions") if isinstance(raw, Mapping) else None
    if not raw or not raw.get("id") or not isinstance(junctions, list) or len(junctions) < 2:
        raise CorridorError(f"{path} needs an id and at least two junctions")
    ids = [j.get("id") for j in junctions]
    if any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
        raise CorridorError("junction ids must be unique strings")
    for junction in junctions:
        if junction.get("field_status") not in {"unverified", "operating", "not_operating"}:
            raise CorridorError(f"junction {junction['id']} has no valid field_status")
    return raw


def _leg_path(net: SumoNet, graph: nx.DiGraph, start: str, end: str) -> dict[str, Any] | None:
    """Shortest drivable edge sequence from one junction to another."""
    sources = [e for e in graph if net.edges[e].from_node == start]
    targets = {e for e in graph if net.edges[e].to_node == end}
    if not sources or not targets:
        return None
    lengths, paths = nx.multi_source_dijkstra(
        graph, set(sources), weight=lambda u, v, d: net.edges[v].length
    )
    best = min(
        (
            (lengths[t] + net.edges[paths[t][0]].length, paths[t])
            for t in targets
            if t in lengths
        ),
        default=None,
    )
    if best is None:
        return None
    return {"length_m": round(best[0], 1), "edges": best[1]}


def verify_corridor(
    net: SumoNet, corridor: Mapping[str, Any], *, vclass: str = "passenger"
) -> dict[str, Any]:
    """Describe the corridor in ``net``; ``problems`` is empty when it is usable."""
    from pyproj import Transformer

    if net.net_offset is None:
        raise CorridorError("network has no netOffset")
    project = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    graph = usable_edge_graph(net, vclass)
    problems: list[str] = []
    rows = []
    for item in corridor["junctions"]:
        junction = net.junctions.get(item["id"])
        if junction is None or item["id"] not in net.tl_logics:
            problems.append(f"{item['id']} is not a signalised junction in the network")
            continue
        usable = [net.edges[e] for e in graph]
        legs = {e.from_node for e in usable if e.to_node == junction.id} | {
            e.to_node for e in usable if e.from_node == junction.id
        }
        row: dict[str, Any] = {
            "id": junction.id,
            "legs": len(legs),
            "approach_lanes": sum(len(e.lanes) for e in usable if e.to_node == junction.id),
            "field_status": item["field_status"],
        }
        published = item.get("published")
        if published:
            x, y = project(published["lon"], published["lat"])
            offset = math.hypot(
                junction.x - net.net_offset[0] - x, junction.y - net.net_offset[1] - y
            )
            row["distance_to_published_m"] = round(offset, 1)
            if offset > POSITION_TOLERANCE_M:
                problems.append(f"{junction.id} is {offset:.0f} m from its published position")
        if len(legs) < 3:
            problems.append(f"{junction.id} has only {len(legs)} legs")
        rows.append(row)

    links = []
    ids = [item["id"] for item in corridor["junctions"]]
    signals = set(net.tl_logics)
    for first, second in zip(ids, ids[1:]):
        for start, end in ((first, second), (second, first)):
            path = _leg_path(net, graph, start, end)
            if path is None:
                problems.append(f"no drivable path {start} -> {end}")
                continue
            between = [net.edges[e].to_node for e in path["edges"][:-1]]
            stops = [n for n in between if n in signals]
            if stops:
                problems.append(f"path {start} -> {end} passes other signals: {stops}")
            links.append({"from": start, "to": end, **path})
    return {"id": corridor["id"], "junctions": rows, "links": links, "problems": problems}


__all__ = ["CorridorError", "load_corridor", "verify_corridor"]
