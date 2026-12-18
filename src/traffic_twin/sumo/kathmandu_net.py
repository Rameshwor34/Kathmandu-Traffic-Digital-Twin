"""Kathmandu-specific preparation of the SUMO network input (S5b).

netconvert's defaults describe European roads: 100 km/h on primary roads, service
roads closed to cars, and ``access=private`` ignored. This module applies the
decisions declared in ``configs/sumo/kathmandu_net.yaml`` to a COPY of the
policy-filtered OSM XML, and renders the matching type map and junction joins.

Every changed tag keeps its original value in a ``ktdt:original_*`` tag, so
observed OSM data can always be told apart from a modelling decision.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import yaml

from traffic_twin.sumo.lane_policy import parse_speed_kmh
from traffic_twin.sumo.net_audit import SumoNet

_MEMBER_TYPE = {"n": "node", "w": "way", "r": "relation"}
_ID = re.compile(r"^[A-Za-z0-9_]+$")


class KathmanduNetError(ValueError):
    """Raised when the configuration or an input cannot be used."""


@dataclass(frozen=True)
class SignalJoin:
    id: str
    nodes: tuple[str, ...]
    source: str


@dataclass(frozen=True)
class LaneUse:
    """The complete set of connections leaving one approach edge."""

    from_edge: str
    connections: tuple[tuple[int, str, int], ...]  # from lane, to edge, to lane


@dataclass(frozen=True)
class NetPolicy:
    cap_kmh: float
    default_kmh: Mapping[str, float]
    service_allow: tuple[str, ...]
    access_keys: tuple[str, ...]
    closed_values: frozenset[str]
    turn_restrictions: bool
    signal_joins: tuple[SignalJoin, ...]
    lane_use: tuple[LaneUse, ...] = ()


def load_policy(path: str | Path) -> NetPolicy:
    """Load and validate ``kathmandu_net.yaml``."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        speed, access = raw["speed"], raw["access"]
        policy = NetPolicy(
            cap_kmh=float(speed["cap_kmh"]),
            default_kmh={str(k): float(v) for k, v in speed["default_kmh_by_class"].items()},
            service_allow=tuple(sorted(raw["service_roads"]["allow"])),
            access_keys=tuple(access["keys"]),
            closed_values=frozenset(access["closed_values"]),
            turn_restrictions=raw["turn_restrictions"],
            signal_joins=tuple(
                SignalJoin(j["id"], tuple(j["nodes"]), str(j["source"]).strip())
                for j in raw.get("signal_joins") or ()
            ),
            lane_use=tuple(
                LaneUse(u["from"], tuple((int(a), str(b), int(c)) for a, b, c in u["connections"]))
                for u in raw.get("lane_use") or ()
            ),
        )
    except (KeyError, TypeError, AttributeError) as exc:
        raise KathmanduNetError(f"incomplete network policy in {path}: {exc!r}") from exc
    if not all(isinstance(v, str) for v in policy.closed_values):
        raise KathmanduNetError('closed_values must be strings; quote "no" in YAML')
    if not isinstance(policy.turn_restrictions, bool):
        raise KathmanduNetError("turn_restrictions must be true or false")
    for name, value in policy.default_kmh.items():
        if not 0 < value <= policy.cap_kmh:
            raise KathmanduNetError(f"default speed for {name} must be in (0, {policy.cap_kmh:g}]")
    for join in policy.signal_joins:
        if not _ID.match(join.id) or len(set(join.nodes)) < 2 or not join.source:
            raise KathmanduNetError(f"signal join {join.id!r} needs an id, 2+ nodes and a source")
    return policy


def render_typemap(policy: NetPolicy) -> str:
    """Type-map overrides; load after SUMO's ``osmNetconvert.typ.xml``."""
    root = ET.Element("types")
    for name, kmh in sorted(policy.default_kmh.items()):
        attributes = {"id": f"highway.{name}", "speed": f"{kmh / 3.6:.4f}"}
        if name == "service":
            attributes["allow"] = " ".join(policy.service_allow)
        ET.SubElement(root, "type", attributes)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def render_joins(policy: NetPolicy, net: SumoNet) -> str:
    """Node file that merges each declared group into one signalised junction.

    The centre is given explicitly, in network coordinates: without one
    netconvert 1.29.0 places the merged junction at the origin.
    """
    root = ET.Element("nodes")
    for join in policy.signal_joins:
        missing = [n for n in join.nodes if n not in net.junctions]
        if missing:
            raise KathmanduNetError(f"signal join {join.id}: nodes not in the network: {missing}")
        members = [net.junctions[n] for n in join.nodes]
        ET.SubElement(
            root,
            "join",
            {
                "id": join.id,
                "type": "traffic_light",
                "x": f"{sum(m.x for m in members) / len(members):.2f}",
                "y": f"{sum(m.y for m in members) / len(members):.2f}",
                "nodes": " ".join(join.nodes),
            },
        )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def render_lane_use(policy: NetPolicy, net: SumoNet) -> str:
    """Connection file that replaces every connection of the declared approaches."""
    root = ET.Element("connections")
    for use in policy.lane_use:
        source = net.edges.get(use.from_edge)
        if source is None:
            raise KathmanduNetError(f"lane use: edge {use.from_edge} is not in the network")
        current = {c.to_edge for c in net.connections if c.from_edge == use.from_edge}
        if current != {to for _, to, _ in use.connections}:
            raise KathmanduNetError(
                f"lane use of {use.from_edge} must keep the same movements: {sorted(current)}"
            )
        if {lane for lane, _, _ in use.connections} != set(range(len(source.lanes))):
            raise KathmanduNetError(f"lane use of {use.from_edge} must use every lane")
        for target in sorted(current):
            ET.SubElement(root, "delete", {"from": use.from_edge, "to": target})
        for from_lane, target, to_lane in use.connections:
            ET.SubElement(
                root,
                "connection",
                {"from": use.from_edge, "to": target, "fromLane": str(from_lane),
                 "toLane": str(to_lane)},
            )
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def lane_use_problems(policy: NetPolicy, before: SumoNet, after: SumoNet) -> list[str]:
    """The declared approaches must match exactly, and every other one be untouched."""

    def by_edge(net: SumoNet) -> dict[str, set[tuple[int, str, int]]]:
        result: dict[str, set[tuple[int, str, int]]] = {}
        for c in net.connections:
            result.setdefault(c.from_edge, set()).add((c.from_lane, c.to_edge, c.to_lane))
        return result

    old, new = by_edge(before), by_edge(after)
    wanted = {**old, **{u.from_edge: set(u.connections) for u in policy.lane_use}}
    return [
        f"connections of {edge} differ from the declared lane use"
        for edge in sorted(set(wanted) | set(new))
        if wanted.get(edge) != new.get(edge)
    ]


def access_decision(tags: Mapping[str, str], policy: NetPolicy) -> str:
    """``open``, ``closed``, or ``motorcycle_only`` for general traffic."""
    value = next((tags[k] for k in policy.access_keys if k in tags), None)
    if value not in policy.closed_values:
        return "open"
    if tags.get("motorcycle") in {"yes", "designated", "permissive"}:
        return "motorcycle_only"
    return "closed"


CLOSED_ALLOW = ("authority", "bicycle", "emergency", "pedestrian")


def render_closures(
    net: SumoNet, way_tags: Mapping[str, Mapping[str, str]]
) -> tuple[str, dict[str, int]]:
    """Edge file that sets permissions on closed ways.

    Tags alone are not enough: for ``access=no`` netconvert 1.29.0 keeps buses
    and ignores ``motorcycle=yes``. ``way_tags`` come from the prepared XML.
    """
    root = ET.Element("edges")
    counts = {"closed": 0, "motorcycle_only": 0}
    for edge_id in sorted(net.edges):
        tags = way_tags.get(net.edges[edge_id].way_id or "", {})
        state = tags.get("ktdt:access")
        if state is None:
            continue
        allow = CLOSED_ALLOW + (("moped", "motorcycle") if state == "motorcycle_only" else ())
        ET.SubElement(root, "edge", {"id": edge_id, "allow": " ".join(sorted(allow))})
        counts[state] += 1
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n", counts


def load_restrictions(path: str | Path) -> list[dict[str, Any]]:
    """Read ``scripts/extract_turn_restrictions.py`` output."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(document["restrictions"])


def restriction_turn(relation: Mapping[str, Any]) -> tuple[str, str, str, str] | None:
    """(kind, from way, via node, to way), or None when the relation is unusable."""
    kind = relation["tags"].get("restriction", "")
    roles: dict[str, list[tuple[str, str]]] = {}
    for member in relation["members"]:
        roles.setdefault(member["role"], []).append((member["type"], str(member["ref"])))
    if [len(roles.get(r, ())) for r in ("from", "via", "to")] != [1, 1, 1]:
        return None
    (from_type, from_id), (via_type, via_id), (to_type, to_id) = (
        roles["from"][0], roles["via"][0], roles["to"][0],
    )
    if (from_type, via_type, to_type) != ("w", "n", "w"):
        return None
    if not kind.startswith(("no_", "only_")):
        return None
    return kind, from_id, via_id, to_id


def prepare_osm(
    source: str | Path,
    destination: str | Path,
    policy: NetPolicy,
    restrictions: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Write the adjusted OSM XML copy and report every change made."""
    tree = ET.parse(source)
    root = tree.getroot()
    if root.tag != "osm":
        raise KathmanduNetError(f"not an OSM XML file: {source}")
    if root.find("relation") is not None:
        raise KathmanduNetError("the source already contains relations; refusing to add more")
    access: Counter[str] = Counter()
    capped: list[str] = []
    way_ids: set[str] = set()

    def set_tag(way: ET.Element, key: str, value: str) -> None:
        for tag in way.findall("tag"):
            if tag.get("k") == key:
                tag.set("v", value)
                return
        ET.SubElement(way, "tag", {"k": key, "v": value})

    for way in root.iter("way"):
        way_id = way.get("id", "")
        way_ids.add(way_id)
        tags = {t.get("k", ""): t.get("v", "") for t in way.findall("tag")}
        speed = parse_speed_kmh(tags.get("maxspeed"))
        if speed is not None and speed > policy.cap_kmh:
            set_tag(way, "ktdt:original_maxspeed", tags["maxspeed"])
            set_tag(way, "maxspeed", f"{policy.cap_kmh:g}")
            capped.append(way_id)
        decision = access_decision(tags, policy)
        access[decision] += 1
        if decision != "open":
            for key in policy.access_keys:
                if key in tags:
                    set_tag(way, f"ktdt:original_{key}", tags[key])
                    for tag in way.findall("tag"):
                        if tag.get("k") == key:
                            way.remove(tag)
            set_tag(way, "access", "no")
            set_tag(way, "ktdt:access", decision)

    added = unusable = 0
    for relation in restrictions if policy.turn_restrictions else ():
        turn = restriction_turn(relation)
        if turn is None or turn[1] not in way_ids or turn[3] not in way_ids:
            unusable += 1
            continue
        element = ET.SubElement(root, "relation", {"id": str(relation["id"]), "version": "1"})
        for member in relation["members"]:
            ET.SubElement(
                element,
                "member",
                {"type": _MEMBER_TYPE[member["type"]], "ref": str(member["ref"]), "role": member["role"]},
            )
        for key, value in sorted(relation["tags"].items()):
            ET.SubElement(element, "tag", {"k": key, "v": value})
        added += 1

    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target, encoding="utf-8", xml_declaration=True)
    return {
        "ways": len(way_ids),
        "ways_speed_capped": len(capped),
        "ways_closed_to_general_traffic": access["closed"],
        "ways_motorcycle_only": access["motorcycle_only"],
        "turn_restrictions_added": added,
        "turn_restrictions_unusable": unusable,
    }


def forbidden_turns(net: SumoNet, relations: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Count turns the net still offers although a restriction bans them.

    Turns at a junction merged by a signal join cannot be located by node id and
    are reported as ``not_locatable``, never as satisfied.
    """
    by_turn: Counter[tuple[str | None, str, str | None]] = Counter()
    leaving: dict[tuple[str | None, str], Counter[str | None]] = {}
    for conn in net.connections:
        source, target = net.edges[conn.from_edge], net.edges[conn.to_edge]
        by_turn[(source.way_id, source.to_node, target.way_id)] += 1
        leaving.setdefault((source.way_id, source.to_node), Counter())[target.way_id] += 1
    checked = not_locatable = 0
    violated: list[dict[str, Any]] = []
    for relation in relations:
        turn = restriction_turn(relation)
        if turn is None:
            continue
        kind, from_way, via, to_way = turn
        if via not in net.junctions:
            not_locatable += 1
            continue
        checked += 1
        if kind.startswith("no_"):
            count = by_turn[(from_way, via, to_way)]
        else:
            exits = leaving.get((from_way, via), Counter())
            count = sum(n for way, n in exits.items() if way != to_way)
        if count:
            violated.append({"relation": relation["id"], "kind": kind, "connections": count})
    return {"checked": checked, "not_locatable": not_locatable, "violated": violated}


__all__ = [
    "KathmanduNetError",
    "LaneUse",
    "NetPolicy",
    "SignalJoin",
    "access_decision",
    "forbidden_turns",
    "lane_use_problems",
    "load_policy",
    "load_restrictions",
    "prepare_osm",
    "render_closures",
    "render_joins",
    "render_lane_use",
    "render_typemap",
    "restriction_turn",
]
