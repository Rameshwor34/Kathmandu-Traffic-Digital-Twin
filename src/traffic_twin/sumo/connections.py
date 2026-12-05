"""Junction connection generation.

A connection is generated only from **graph topology**: an edge that ends at a
junction may continue onto an edge that starts there. Geometric proximity is never
used to invent a movement, because two roads can pass within metres without any
legal connection between them.

What this module deliberately does not do:

* it does not read OSM turn-restriction relations — the extraction does not carry
  them — so a generated connection is a *valid movement in the converted topology*,
  not a statement about legality;
* it does not model lane-level turning geometry, so every connection uses lane 0 of
  the source edge and lane 0 of the target edge and records that simplification.

The unsupported-restriction limitation is emitted as one warning per network, not
per connection, so the report stays readable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from traffic_twin.sumo.edges import EdgeConversion
from traffic_twin.sumo.junctions import JunctionMapping
from traffic_twin.sumo.network_schema import ConversionWarning, SumoConnection

TURN_RESTRICTION_STATEMENT = (
    "Connections are derived from graph topology only. OSM turn-restriction "
    "relations are not read by this extraction, so a generated connection is a "
    "possible movement in the converted network, not a verified legal turn."
)


class ConnectionError_(ValueError):
    """Raised when connections cannot be generated consistently."""


@dataclass(frozen=True)
class ConnectionResult:
    """Generated connections and the limitations attached to them."""

    connections: tuple[SumoConnection, ...]
    warnings: tuple[ConversionWarning, ...]
    junctions_with_movements: int
    uturn_connection_count: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "connection_count": len(self.connections),
            "junctions_with_movements": self.junctions_with_movements,
            "uturn_connection_count": self.uturn_connection_count,
        }


def build_connections(
    edge_conversion: EdgeConversion,
    junctions: JunctionMapping,
    *,
    include_uturns: bool = True,
) -> ConnectionResult:
    """Generate connections for every incoming/outgoing pair at each junction.

    Args:
        edge_conversion: converted edges, already validated.
        junctions: the junction mapping the edges were built against.
        include_uturns: keep movements whose target edge returns to the source
            junction. They are kept by default because a U-turn may be legal, and
            dropping one silently would be its own unsupported claim.
    """
    if not isinstance(edge_conversion, EdgeConversion):
        raise ConnectionError_("connection generation requires converted edges")

    incoming: dict[str, list[Any]] = {}
    outgoing: dict[str, list[Any]] = {}
    for edge in edge_conversion.edges:
        incoming.setdefault(edge.to_node, []).append(edge)
        outgoing.setdefault(edge.from_node, []).append(edge)

    connections: list[SumoConnection] = []
    junctions_with_movements = 0
    uturns = 0

    for junction in junctions.nodes:
        arrivals = sorted(incoming.get(junction.id, []), key=lambda item: item.id)
        departures = sorted(outgoing.get(junction.id, []), key=lambda item: item.id)
        if not arrivals or not departures:
            continue
        junctions_with_movements += 1
        for source in arrivals:
            for target in departures:
                if source.id == target.id:
                    continue
                is_uturn = target.to_node == source.from_node
                if is_uturn and not include_uturns:
                    continue
                if is_uturn:
                    uturns += 1
                connections.append(
                    SumoConnection(from_edge=source.id, to_edge=target.id)
                )

    warnings: list[ConversionWarning] = []
    if connections:
        warnings.append(
            ConversionWarning(
                code="turn_restrictions_unsupported",
                message=TURN_RESTRICTION_STATEMENT,
                context={
                    "connection_count": len(connections),
                    "lane_level_model": "lane 0 to lane 0",
                },
            )
        )

    return ConnectionResult(
        connections=tuple(connections),
        warnings=tuple(warnings),
        junctions_with_movements=junctions_with_movements,
        uturn_connection_count=uturns,
    )


__all__ = [
    "ConnectionError_",
    "ConnectionResult",
    "TURN_RESTRICTION_STATEMENT",
    "build_connections",
]
