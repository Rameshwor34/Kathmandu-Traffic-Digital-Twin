"""Traffic-Twin Protocol v1: SUMO (via Python/TraCI) -> Unity rendering.

See ``protocol/README.md`` in the repository root for the full design.
This package is the Python reference implementation: message builders and
validators (``messages``), length-prefixed framing (``codec``), the
reference server (``server``) and the reference client (``client``) used
as the conformance oracle for the Unity C# client specified at M9.
"""

from traffic_twin.protocol.client import ProtocolClientError, ReferenceClient
from traffic_twin.protocol.codec import MessageDecoder, ProtocolCodecError, encode_message
from traffic_twin.protocol.live_source import live_payloads, live_source_factory
from traffic_twin.protocol.messages import (
    PROTOCOL_NAME,
    PROTOCOL_VERSION,
    ProtocolValidationError,
    convert_m7_frame,
    net_coords_to_epsg32645,
    validate_message,
)
from traffic_twin.protocol.server import ProtocolServer

__all__ = [
    "PROTOCOL_NAME",
    "PROTOCOL_VERSION",
    "MessageDecoder",
    "ProtocolClientError",
    "ProtocolCodecError",
    "ProtocolServer",
    "ProtocolValidationError",
    "ReferenceClient",
    "convert_m7_frame",
    "encode_message",
    "live_payloads",
    "live_source_factory",
    "net_coords_to_epsg32645",
    "validate_message",
]
