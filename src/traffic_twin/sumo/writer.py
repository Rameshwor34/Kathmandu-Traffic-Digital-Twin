"""Deterministic SUMO XML serialization.

The writer is deliberately boring: sorted element order, fixed numeric precision,
attributes escaped by the XML library rather than by hand, and an atomic rename so
a failed write never leaves a truncated network behind.

Element order follows what netconvert emits closely enough to read: location, edges,
junctions, signal programs, connections. This is **not** a substitute for
`netconvert --sumo-net-file` validation, which cannot run without SUMO installed.
"""

from __future__ import annotations

import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Iterable

from traffic_twin.sumo.network_schema import SchemaError, SumoNetwork

NET_VERSION = "1.20"
PROJ_PARAMETER = "!"


class SerializationError(RuntimeError):
    """Raised when a network cannot be written safely."""


def _format(value: float, digits: int = 3) -> str:
    text = f"{float(value):.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _shape_attribute(shape: Iterable[tuple[float, float]]) -> str:
    return " ".join(f"{_format(x)},{_format(y)}" for x, y in shape)


def atomic_write_text(path: Path, text: str, *, overwrite: bool = False) -> Path:
    """Write text to ``path`` via a sibling temporary file and a rename."""
    destination = Path(path)
    if destination.exists() and not overwrite:
        raise SerializationError(
            f"refusing to overwrite existing file: {destination}"
        )
    if not destination.parent.is_dir():
        raise SerializationError(
            f"output directory does not exist: {destination.parent}"
        )

    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
        delete=False,
    )
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    except OSError as exc:
        temporary.unlink(missing_ok=True)
        raise SerializationError(f"could not write {destination}: {exc}") from exc
    return destination


def _bounds(network: SumoNetwork) -> tuple[float, float, float, float]:
    xs = [node.x for node in network.nodes]
    ys = [node.y for node in network.nodes]
    return min(xs), min(ys), max(xs), max(ys)


def render_network_xml(network: SumoNetwork) -> str:
    """Render a converted network as SUMO network XML."""
    network.validate()

    root = ET.Element("net", {"version": NET_VERSION})
    min_x, min_y, max_x, max_y = _bounds(network)
    ET.SubElement(
        root,
        "location",
        {
            "netOffset": "0,0",
            "convBoundary": ",".join(
                _format(value) for value in (min_x, min_y, max_x, max_y)
            ),
            "origBoundary": ",".join(
                _format(value) for value in (min_x, min_y, max_x, max_y)
            ),
            "projParameter": PROJ_PARAMETER,
        },
    )

    for edge in sorted(network.edges, key=lambda item: item.id):
        element = ET.SubElement(
            root,
            "edge",
            {
                "id": edge.id,
                "from": edge.from_node,
                "to": edge.to_node,
                "priority": str(edge.priority),
                "numLanes": str(len(edge.lanes)),
                "speed": _format(edge.lanes[0].speed),
                "shape": _shape_attribute(edge.shape),
            },
        )
        if edge.highway:
            element.set("type", f"highway.{edge.highway}")
        for lane in edge.lanes:
            attributes = {
                "id": f"{edge.id}_{lane.index}",
                "index": str(lane.index),
                "speed": _format(lane.speed),
                "length": _format(lane.length),
            }
            if lane.allow is not None:
                attributes["allow"] = lane.allow
            ET.SubElement(element, "lane", attributes)

    incoming: dict[str, list[str]] = {}
    for edge in network.edges:
        incoming.setdefault(edge.to_node, []).append(edge.id)

    for node in sorted(network.nodes, key=lambda item: item.id):
        lanes = sorted(
            f"{edge.id}_{lane.index}"
            for edge in network.edges
            if edge.to_node == node.id
            for lane in edge.lanes
        )
        ET.SubElement(
            root,
            "junction",
            {
                "id": node.id,
                "type": node.type,
                "x": _format(node.x),
                "y": _format(node.y),
                "incLanes": " ".join(lanes),
                "intLanes": "",
            },
        )

    for light in sorted(network.traffic_lights, key=lambda item: item.id):
        logic = ET.SubElement(
            root,
            "tlLogic",
            {
                "id": light.node_id,
                "type": "static",
                "programID": light.program_id,
                "offset": "0",
            },
        )
        for phase in light.phases:
            ET.SubElement(
                logic,
                "phase",
                {
                    "duration": _format(float(phase["duration"])),
                    "state": str(phase["state"]),
                },
            )

    for connection in sorted(network.connections, key=lambda item: (item.from_edge, item.to_edge)):
        ET.SubElement(
            root,
            "connection",
            {
                "from": connection.from_edge,
                "to": connection.to_edge,
                "fromLane": str(connection.from_lane),
                "toLane": str(connection.to_lane),
            },
        )

    ET.indent(root, space="    ")
    return ET.tostring(root, encoding="unicode") + "\n"


def write_network(network: SumoNetwork, path: Path, *, overwrite: bool = False) -> Path:
    """Serialize a network and publish it atomically."""
    if network.counts()["edge_count"] == 0:
        raise SchemaError("refusing to write a network with no edges")
    return atomic_write_text(Path(path), render_network_xml(network), overwrite=overwrite)


__all__ = [
    "NET_VERSION",
    "PROJ_PARAMETER",
    "SerializationError",
    "atomic_write_text",
    "render_network_xml",
    "write_network",
]
