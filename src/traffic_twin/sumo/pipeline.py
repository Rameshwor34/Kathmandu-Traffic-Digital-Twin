"""Compose the conversion stages into one auditable pipeline.

The stages stay separate so each can be tested alone; this module only wires them
in the one order that works and collects every warning into a single converted
network with provenance. It does not validate with SUMO and does not simulate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import networkx as nx

from traffic_twin.sumo.connections import ConnectionResult, build_connections
from traffic_twin.sumo.edges import DEFAULT_TARGET_CRS, EdgeConversion, build_edges
from traffic_twin.sumo.junctions import JunctionMapping, build_junctions
from traffic_twin.sumo.lane_policy import LaneSpeedPolicy
from traffic_twin.sumo.network_schema import ConversionWarning, SumoNetwork
from traffic_twin.sumo.signals import (
    SignalMapping,
    SignalProgram,
    build_traffic_lights,
    controlled_links_by_junction,
)

PIPELINE_STATEMENT = (
    "Converted from an OSM-derived road graph. Geometry and topology come from the "
    "source graph; lane counts and speeds are copied from tags where present and "
    "otherwise taken from a declared modelling policy; signal timings are not "
    "derived from OSM at all. Nothing here has been validated by SUMO."
)


@dataclass(frozen=True)
class ConversionResult:
    """Every intermediate produced by one conversion, plus the network."""

    network: SumoNetwork
    junctions: JunctionMapping
    edges: EdgeConversion
    connections: ConnectionResult
    signals: SignalMapping
    target_crs: str = DEFAULT_TARGET_CRS

    def summary(self) -> dict[str, Any]:
        counts = self.network.counts()
        counts.update(
            {
                "junctions_with_movements": self.connections.junctions_with_movements,
                "uturn_connection_count": self.connections.uturn_connection_count,
                "signal_junction_count": self.signals.signal_junction_count,
                "synthetic_program_count": self.signals.synthetic_program_count,
                "target_crs": self.target_crs,
                "warning_codes": self.network.warning_codes(),
            }
        )
        return counts


def convert_graph(
    graph: nx.MultiDiGraph,
    *,
    policy: LaneSpeedPolicy | None = None,
    program: SignalProgram | None = None,
    target_crs: str = DEFAULT_TARGET_CRS,
    include_uturns: bool = True,
) -> ConversionResult:
    """Convert a road graph into a SUMO-compatible network description."""
    junctions = build_junctions(graph, target_crs=target_crs)
    edges = build_edges(graph, junctions, policy=policy, target_crs=target_crs)
    connections = build_connections(edges, junctions, include_uturns=include_uturns)
    counts = controlled_links_by_junction(connections.connections, edges.edges)
    signals = build_traffic_lights(
        junctions, program=program, connections_by_junction=counts
    )

    warnings: tuple[ConversionWarning, ...] = (
        junctions.warnings + edges.warnings + connections.warnings + signals.warnings
    )

    provenance: Mapping[str, Any] = {
        "pipeline": PIPELINE_STATEMENT,
        "source_graph_nodes": graph.number_of_nodes(),
        "source_graph_edges": graph.number_of_edges(),
        "source_crs": str(graph.graph.get("crs") or ""),
        "target_crs": target_crs,
        "lane_speed_policy": (policy or LaneSpeedPolicy()).as_dict(),
        "synthetic_signal_program": program.program_id if program is not None else None,
        "converted_junctions": len(junctions.nodes),
        "converted_edges": len(edges.edges),
        "excluded_nodes": len(junctions.warnings),
    }

    network = SumoNetwork(
        nodes=junctions.nodes,
        edges=edges.edges,
        connections=connections.connections,
        traffic_lights=signals.traffic_lights,
        warnings=warnings,
        provenance=provenance,
    )

    return ConversionResult(
        network=network,
        junctions=junctions,
        edges=edges,
        connections=connections,
        signals=signals,
        target_crs=target_crs,
    )


__all__ = ["ConversionResult", "PIPELINE_STATEMENT", "convert_graph"]
