"""SUMO conversion and simulation foundation.

The package is split so that conversion and simulation cannot be confused:

* ``compatibility`` probes the environment and never installs anything,
* ``network_schema`` defines the converted data and refuses contradictory objects,
* ``junctions``, ``edges``, ``lane_policy``, ``connections`` and ``signals`` convert,
* ``writer`` serializes deterministically and atomically,
* ``validation`` checks the produced XML structurally (not with SUMO),
* ``demand`` and ``simulation_config`` describe synthetic, reproducible scenarios,
* ``runner`` executes SUMO only when it is actually available and otherwise records
  ``NOT_RUN``.

Nothing here claims a simulation ran. Only ``runner.run_simulation`` can produce a
``COMPLETED`` result, and only when the binary is present.
"""

from traffic_twin.sumo.compatibility import (
    SimulatorCompatibility,
    SimulatorUnavailable,
    ToolAvailability,
    probe_environment,
    probe_tool,
    require_simulation_available,
)
from traffic_twin.sumo.connections import (
    ConnectionResult,
    TURN_RESTRICTION_STATEMENT,
    build_connections,
)
from traffic_twin.sumo.demand import (
    DemandError,
    DemandScenario,
    VehicleRoute,
    VehicleType,
    render_routes_xml,
    write_routes,
)
from traffic_twin.sumo.edges import EdgeConversion, EdgeConversionError, build_edges
from traffic_twin.sumo.junctions import (
    JunctionMapping,
    JunctionMappingError,
    build_junctions,
)
from traffic_twin.sumo.lane_policy import (
    LaneSpeedDecision,
    LaneSpeedPolicy,
    decide_lane_and_speed,
    parse_lanes,
    parse_speed_kmh,
)
from traffic_twin.sumo.network_schema import (
    ConversionWarning,
    SchemaError,
    SumoConnection,
    SumoEdge,
    SumoLane,
    SumoNetwork,
    SumoNode,
    SumoTrafficLight,
)
from traffic_twin.sumo.runner import (
    RunnerError,
    SimulationResult,
    ingest_tripinfo,
    run_simulation,
)
from traffic_twin.sumo.signals import (
    SignalMapping,
    SignalMappingError,
    SignalProgram,
    build_traffic_lights,
)
from traffic_twin.sumo.simulation_config import SimulationConfig, SimulationConfigError
from traffic_twin.sumo.validation import (
    ValidationReport,
    validate_network_xml,
)
from traffic_twin.sumo.writer import (
    SerializationError,
    render_network_xml,
    write_network,
)

__all__ = [
    "ConnectionResult",
    "ConversionWarning",
    "DemandError",
    "DemandScenario",
    "EdgeConversion",
    "EdgeConversionError",
    "JunctionMapping",
    "JunctionMappingError",
    "LaneSpeedDecision",
    "LaneSpeedPolicy",
    "RunnerError",
    "SchemaError",
    "SerializationError",
    "SignalMapping",
    "SignalMappingError",
    "SignalProgram",
    "SimulationConfig",
    "SimulationConfigError",
    "SimulationResult",
    "SimulatorCompatibility",
    "SimulatorUnavailable",
    "SumoConnection",
    "SumoEdge",
    "SumoLane",
    "SumoNetwork",
    "SumoNode",
    "SumoTrafficLight",
    "TURN_RESTRICTION_STATEMENT",
    "ToolAvailability",
    "ValidationReport",
    "VehicleRoute",
    "VehicleType",
    "build_connections",
    "build_edges",
    "build_junctions",
    "build_traffic_lights",
    "decide_lane_and_speed",
    "ingest_tripinfo",
    "parse_lanes",
    "parse_speed_kmh",
    "probe_environment",
    "probe_tool",
    "render_network_xml",
    "render_routes_xml",
    "require_simulation_available",
    "run_simulation",
    "validate_network_xml",
    "write_network",
    "write_routes",
]
