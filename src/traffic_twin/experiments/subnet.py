"""Cut the experiment corridor out of the valley network and prove the cut (S6)."""

from __future__ import annotations

import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from traffic_twin.sumo.net_audit import Edge, SumoNet
from traffic_twin.sumo.netconvert import (
    NetconvertError,
    _tool_environment,
    find_netconvert,
    strip_generation_header,
)


@dataclass(frozen=True)
class Gateway:
    """An edge through which traffic enters or leaves the subnetwork."""

    edge: str
    direction: str  # "in" or "out"
    side: str  # north, south, east, west
    road_class: str
    lanes: int


def cut_subnet(
    parent: str | Path, bounds: Sequence[float], output: str | Path, *, timeout_s: int = 600
) -> None:
    """Keep edges touching ``bounds`` (xmin, ymin, xmax, ymax, net coordinates)."""
    executable = find_netconvert()
    if executable is None:
        raise NetconvertError("netconvert not found (install eclipse-sumo)")
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    done = subprocess.run(
        [
            str(executable), "--sumo-net-file", str(parent),
            "--keep-edges.in-boundary", ",".join(f"{b:g}" for b in bounds),
            "--keep-edges.components", "1",
            "--offset.disable-normalization", "true", "-o", str(destination),
        ],
        capture_output=True, text=True, timeout=timeout_s, check=False,
        env=_tool_environment(executable),
    )
    if done.returncode != 0 or not destination.is_file():
        raise NetconvertError(f"netconvert failed rc={done.returncode}: {done.stderr[-500:]}")
    strip_generation_header(destination)


def subnet_problems(parent: SumoNet, subnet: SumoNet, signals: Sequence[str]) -> list[str]:
    """Differences that would make results on the subnet unrepresentative."""
    problems = []
    if parent.net_offset != subnet.net_offset:
        problems.append("the network offset changed")
    if set(subnet.tl_logics) != set(signals):
        problems.append(f"signals differ from the corridor: {sorted(subnet.tl_logics)}")
    for signal in signals:
        if signal not in subnet.tl_logics or signal not in parent.tl_logics:
            continue
        if parent.tl_logics[signal] != subnet.tl_logics[signal]:
            problems.append(f"{signal}: signal program changed")

        def links(net: SumoNet) -> Counter:
            return Counter(
                (c.from_edge, c.from_lane, c.to_edge, c.to_lane, c.direction)
                for c in net.connections
                if c.tl == signal
            )

        if links(parent) != links(subnet):
            problems.append(f"{signal}: controlled connections changed")
    cut = cut_junctions(parent, subnet)
    for edge_id, edge in subnet.edges.items():
        original = parent.edges.get(edge_id)
        if original is None:
            problems.append(f"edge {edge_id} is not in the parent network")
            continue

        def rules(item: Edge) -> list:
            return [(lane.speed, lane.allow, lane.disallow) for lane in item.lanes]

        if rules(original) != rules(edge):
            problems.append(f"edge {edge_id}: lanes, speeds or permissions changed")
        # A junction that lost roads gets a new shape, which moves its stop lines.
        at_cut = edge.from_node in cut or edge.to_node in cut
        if not at_cut and abs(original.length - edge.length) > 0.01:
            problems.append(f"edge {edge_id}: length changed away from the cut")
    return problems


def cut_junctions(parent: SumoNet, subnet: SumoNet) -> set[str]:
    """Junctions of the subnetwork that lost at least one road."""

    def degrees(net: SumoNet) -> Counter:
        count: Counter = Counter()
        for edge in net.edges.values():
            count[edge.from_node] += 1
            count[edge.to_node] += 1
        return count

    before, after = degrees(parent), degrees(subnet)
    return {n for n in subnet.junctions if before[n] != after[n]}


def find_gateways(
    parent: SumoNet, subnet: SumoNet, road_classes: Sequence[str], *, vclass: str = "passenger"
) -> list[Gateway]:
    """Edges at junctions where the cut removed roads, for the given classes."""

    cut = cut_junctions(parent, subnet)
    xs = [subnet.junctions[n].x for n in cut]
    ys = [subnet.junctions[n].y for n in cut]
    if not cut:
        return []
    limits = {"west": min(xs), "east": max(xs), "south": min(ys), "north": max(ys)}

    def side(node: str) -> str:
        point = subnet.junctions[node]
        return min(
            limits,
            key=lambda s: abs((point.x if s in ("west", "east") else point.y) - limits[s]),
        )

    found = []
    for edge in subnet.edges.values():
        road_class = edge.type.removeprefix("highway.")
        if road_class not in road_classes or not edge.allows(vclass):
            continue
        if edge.from_node in cut:
            found.append(Gateway(edge.id, "in", side(edge.from_node), road_class, len(edge.lanes)))
        if edge.to_node in cut:
            found.append(Gateway(edge.id, "out", side(edge.to_node), road_class, len(edge.lanes)))
    return sorted(found, key=lambda g: (g.direction, g.edge))


__all__ = ["Gateway", "cut_junctions", "cut_subnet", "find_gateways", "subnet_problems"]
