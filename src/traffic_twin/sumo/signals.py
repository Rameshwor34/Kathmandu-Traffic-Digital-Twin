"""Traffic-signal mapping foundation.

OpenStreetMap can tell us that a node is signal-controlled. It cannot tell us the
cycle length, the phase split, the offsets or the number of stages, because those
are operator data that OSM does not carry.

So this module converts the two facts that exist — signal location and
signal-controlled junction — and refuses to invent the rest. A signal program can
be supplied explicitly (by a test or a documented scenario), and anything supplied
that way is labelled synthetic and validated against the number of connections at
that junction.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from traffic_twin.sumo.junctions import JunctionMapping
from traffic_twin.sumo.network_schema import (
    NODE_TYPE_TRAFFIC_LIGHT,
    ConversionWarning,
    SumoTrafficLight,
)

TIMING_STATEMENT = (
    "OSM records that a junction is signal-controlled, not its timings. No cycle "
    "length, phase split or offset is derived from OSM, and no default program is "
    "invented for a converted network."
)


class SignalMappingError(ValueError):
    """Raised when a supplied signal program is inconsistent with the junction."""


@dataclass(frozen=True)
class SignalProgram:
    """An explicitly supplied, synthetic signal program."""

    program_id: str
    phases: tuple[Mapping[str, Any], ...]
    source: str = "synthetic"

    def __post_init__(self) -> None:
        if not self.program_id:
            raise SignalMappingError("a signal program needs an id")
        if not self.phases:
            raise SignalMappingError("a signal program needs at least one phase")
        if self.source != "synthetic":
            raise SignalMappingError(
                "only synthetic signal programs may be supplied; OSM carries no timings"
            )
        for phase in self.phases:
            duration = phase.get("duration")
            state = phase.get("state")
            if not isinstance(duration, (int, float)) or duration <= 0:
                raise SignalMappingError("phase durations must be positive numbers")
            if not isinstance(state, str) or not state:
                raise SignalMappingError("phase states must be non-empty strings")


@dataclass(frozen=True)
class SignalMapping:
    """Signal-controlled junctions with whatever program could be attached."""

    traffic_lights: tuple[SumoTrafficLight, ...]
    warnings: tuple[ConversionWarning, ...]
    signal_junction_count: int
    synthetic_program_count: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "signal_junction_count": self.signal_junction_count,
            "synthetic_program_count": self.synthetic_program_count,
            "traffic_light_count": len(self.traffic_lights),
        }


def signal_junctions(junctions: JunctionMapping) -> tuple[str, ...]:
    """Ids of junctions the graph marked as signal-controlled."""
    return tuple(
        node.id for node in junctions.nodes if node.type == NODE_TYPE_TRAFFIC_LIGHT
    )


def build_traffic_lights(
    junctions: JunctionMapping,
    *,
    program: SignalProgram | None = None,
    connections_by_junction: Mapping[str, int] | None = None,
) -> SignalMapping:
    """Attach a traffic light to every signal-controlled junction.

    Args:
        junctions: converted junctions, already carrying the signal node type.
        program: an explicitly synthetic program to attach to every signal.
        connections_by_junction: number of connections entering each junction; a
            phase state must have exactly one character per controlled link. Without
            it a supplied program cannot be checked, so it is rejected.
    """
    junction_ids = signal_junctions(junctions)
    if not junction_ids:
        return SignalMapping(
            traffic_lights=(), warnings=(), signal_junction_count=0, synthetic_program_count=0
        )

    if program is not None and connections_by_junction is None:
        raise SignalMappingError(
            "a synthetic program requires connections_by_junction so its state "
            "length can be validated"
        )

    source_of = {node.id: node.source_osm_node for node in junctions.nodes}

    lights: list[SumoTrafficLight] = []
    for junction_id in junction_ids:
        phases: tuple[Mapping[str, Any], ...] = ()
        if program is not None:
            expected = int(connections_by_junction.get(junction_id, 0))
            if expected <= 0:
                raise SignalMappingError(
                    f"junction {junction_id} has no connections to control"
                )
            for phase in program.phases:
                state = str(phase["state"])
                if len(state) != expected:
                    raise SignalMappingError(
                        f"phase state length {len(state)} does not match the "
                        f"{expected} controlled links at {junction_id}"
                    )
            phases = program.phases
        lights.append(
            SumoTrafficLight(
                id=f"tl_{junction_id}",
                node_id=junction_id,
                program_id=program.program_id if program else "unavailable",
                phases=phases,
                synthetic=program is not None,
                source_osm_node=source_of.get(junction_id),
            )
        )

    warnings: list[ConversionWarning] = []
    if program is None:
        warnings.append(
            ConversionWarning(
                code="signal_program_unavailable",
                message=TIMING_STATEMENT,
                context={"signal_junction_count": len(lights)},
            )
        )
    else:
        warnings.append(
            ConversionWarning(
                code="invented_signal_program",
                message=(
                    "a synthetic signal program was attached; its timings are not "
                    "observations of Kathmandu signal operation"
                ),
                context={
                    "program_id": program.program_id,
                    "signal_junction_count": len(lights),
                },
            )
        )

    return SignalMapping(
        traffic_lights=tuple(lights),
        warnings=tuple(warnings),
        signal_junction_count=len(lights),
        synthetic_program_count=len(lights) if program is not None else 0,
    )


def controlled_links_by_junction(
    connections: Sequence[Any],
    edges: Sequence[Any],
) -> dict[str, int]:
    """Count connections arriving at each junction's incoming edges."""
    to_node = {edge.id: edge.to_node for edge in edges}
    counts: dict[str, int] = {}
    for connection in connections:
        node = to_node.get(connection.from_edge)
        if node is None:
            continue
        counts[node] = counts.get(node, 0) + 1
    return counts


__all__ = [
    "TIMING_STATEMENT",
    "SignalMapping",
    "SignalMappingError",
    "SignalProgram",
    "build_traffic_lights",
    "controlled_links_by_junction",
    "signal_junctions",
]
