"""L3 junction inventory over an extracted drivable graph (M2-U3).

Classifies every node by signal status and incident-arm count (distinct
neighbours in the directed multigraph). Signal detection uses
``highway=traffic_signals`` (the key present in OSM); nodes carrying only
that highway value, without a literal ``traffic_signals`` key, are flagged
``signal_missing_signals_key`` - on the real pilot graph 7 of 29 signal
nodes are in this state, so downstream SUMO signal reconstruction MUST key
on the highway value. Signals with fewer than 3 arms are flagged
``signal_low_degree`` for review (possible mid-block signals or mapping
gaps). Flags document gaps; nothing is imputed. Coordinates are degrees
(EPSG:4326 storage CRS); degrees are counts of distinct neighbouring nodes.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

import networkx as nx

SIGNAL_HIGHWAY_VALUE = "traffic_signals"
CROSSING_HIGHWAY_VALUE = "crossing"

FLAG_MISSING_SIGNALS_KEY = "signal_missing_signals_key"
FLAG_LOW_DEGREE = "signal_low_degree"
FLAG_MISSING_COORDS = "missing_coordinates"
FLAG_CROSSING = "crossing"


@dataclass(frozen=True)
class JunctionRecord:
    """One inventoried node."""

    node_id: str
    x: float | None  # longitude, degrees EPSG:4326
    y: float | None  # latitude, degrees EPSG:4326
    undirected_degree: int  # distinct neighbours
    in_degree: int  # directed incident edges (parallel edges counted)
    out_degree: int
    is_signal: bool
    has_signals_key: bool
    is_crossing: bool
    junction_class: str  # signal | multiway | standard | dead_end | isolated
    flags: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "x": self.x,
            "y": self.y,
            "undirected_degree": self.undirected_degree,
            "in_degree": self.in_degree,
            "out_degree": self.out_degree,
            "is_signal": self.is_signal,
            "has_signals_key": self.has_signals_key,
            "is_crossing": self.is_crossing,
            "junction_class": self.junction_class,
            "flags": list(self.flags),
        }


def _float_or_none(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def classify_junction(*, is_signal: bool, undirected_degree: int) -> str:
    """Junction class from signal status and distinct-neighbour count."""
    if is_signal:
        return "signal"
    if undirected_degree == 0:
        return "isolated"
    if undirected_degree == 1:
        return "dead_end"
    if undirected_degree >= 4:
        return "multiway"
    return "standard"


def inventory_junctions(graph: nx.MultiDiGraph) -> dict[str, Any]:
    """Inventory all nodes of a directed road multigraph. Does not mutate it."""
    records: list[JunctionRecord] = []
    for node_id, data in graph.nodes(data=True):
        neighbours = set(graph.successors(node_id)) | set(graph.predecessors(node_id))
        degree = len(neighbours)
        highway = str(data.get("highway", ""))
        is_signal = highway == SIGNAL_HIGHWAY_VALUE
        has_key = "traffic_signals" in data
        is_crossing = highway == CROSSING_HIGHWAY_VALUE
        x = _float_or_none(data.get("x"))
        y = _float_or_none(data.get("y"))
        flags: list[str] = []
        if is_signal and not has_key:
            flags.append(FLAG_MISSING_SIGNALS_KEY)
        if is_signal and degree < 3:
            flags.append(FLAG_LOW_DEGREE)
        if is_crossing:
            flags.append(FLAG_CROSSING)
        if x is None or y is None:
            flags.append(FLAG_MISSING_COORDS)
        records.append(
            JunctionRecord(
                node_id=str(node_id),
                x=x,
                y=y,
                undirected_degree=degree,
                in_degree=graph.in_degree(node_id),
                out_degree=graph.out_degree(node_id),
                is_signal=is_signal,
                has_signals_key=has_key,
                is_crossing=is_crossing,
                junction_class=classify_junction(is_signal=is_signal, undirected_degree=degree),
                flags=tuple(flags),
            )
        )

    signals_first = sorted(
        records,
        key=lambda r: (0 if r.is_signal else 1, -r.undirected_degree, r.node_id),
    )
    counts = {
        "total": len(records),
        "signal": sum(1 for r in records if r.is_signal),
        "signal_missing_signals_key": sum(1 for r in records if FLAG_MISSING_SIGNALS_KEY in r.flags),
        "signal_low_degree": sum(1 for r in records if FLAG_LOW_DEGREE in r.flags),
        "crossing": sum(1 for r in records if r.is_crossing),
        "multiway": sum(1 for r in records if r.junction_class == "multiway"),
        "standard": sum(1 for r in records if r.junction_class == "standard"),
        "dead_end": sum(1 for r in records if r.junction_class == "dead_end"),
        "isolated": sum(1 for r in records if r.junction_class == "isolated"),
    }
    return {
        "definitions": {
            "signal": "highway == 'traffic_signals'",
            "undirected_degree": "distinct neighbouring nodes (successors union predecessors)",
            "classes": "signal | multiway(>=4 arms) | standard(2-3) | dead_end(1) | isolated(0)",
        },
        "graph": {
            "node_count": graph.number_of_nodes(),
            "directed_edge_count": graph.number_of_edges(),
        },
        "counts": counts,
        "signal_node_ids": sorted(r.node_id for r in records if r.is_signal),
        "junctions": [r.as_dict() for r in signals_first],
    }


JUNCTION_CSV_COLUMNS: tuple[str, ...] = (
    "node_id",
    "x",
    "y",
    "undirected_degree",
    "in_degree",
    "out_degree",
    "is_signal",
    "has_signals_key",
    "is_crossing",
    "junction_class",
    "flags",
)


def write_junctions_csv(payload: Mapping[str, Any], path: str | Path) -> Path:
    """Write the junction inventory as CSV (UTF-8, '\\n' line endings)."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(JUNCTION_CSV_COLUMNS), lineterminator="\n")
        writer.writeheader()
        for record in payload.get("junctions") or []:
            row = {column: record.get(column, "") for column in JUNCTION_CSV_COLUMNS}
            row["flags"] = ";".join(record.get("flags") or [])
            writer.writerow(row)
    return destination


__all__ = [
    "CROSSING_HIGHWAY_VALUE",
    "FLAG_CROSSING",
    "FLAG_LOW_DEGREE",
    "FLAG_MISSING_COORDS",
    "FLAG_MISSING_SIGNALS_KEY",
    "JUNCTION_CSV_COLUMNS",
    "SIGNAL_HIGHWAY_VALUE",
    "JunctionRecord",
    "classify_junction",
    "inventory_junctions",
    "write_junctions_csv",
]
