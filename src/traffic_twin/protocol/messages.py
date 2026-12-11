"""Traffic-Twin Protocol v1 messages (M8).

Wire format: one JSON object per message, UTF-8, carried length-prefixed
(see ``traffic_twin.protocol.codec``). Every message is an envelope
``{"type": <str>, "version": 1, ...}``. Coordinates on the wire are
EPSG:32645 metres (easting/northing); heading is the SUMO angle in degrees
clockwise from north, which maps to Unity yaw by identity under the
project convention in ``traffic_twin.coords``
(``sumo_angle_to_unity_yaw``). This module is transport-independent: the
server, the reference client, validators and tests all share it.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

PROTOCOL_NAME = "traffic-twin"
PROTOCOL_VERSION = 1
SUPPORTED_VERSIONS = (1,)
DEFAULT_CRS = "EPSG:32645"
DEFAULT_MAX_MESSAGE_BYTES = 16 * 1024 * 1024

MESSAGE_TYPES = (
    "hello",
    "hello_ack",
    "frame",
    "event",
    "snapshot",
    "ping",
    "pong",
    "resync",
    "error",
    "bye",
)

ERROR_CODES = (
    "unsupported_version",
    "malformed_message",
    "invalid_frame",
    "resync_unavailable",
    "unauthorized",
    "internal_error",
)

EVENT_KINDS = ("arrived", "departed")


class ProtocolValidationError(ValueError):
    """Raised when a protocol message fails validation."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProtocolValidationError(message)


def _finite_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def negotiate_version(client_min: Any, client_max: Any) -> int | None:
    """Highest mutually supported protocol version, or None if disjoint."""
    if not isinstance(client_min, int) or not isinstance(client_max, int):
        return None
    if isinstance(client_min, bool) or isinstance(client_max, bool):
        return None
    overlap = [v for v in SUPPORTED_VERSIONS if client_min <= v <= client_max]
    return max(overlap) if overlap else None


def net_coords_to_epsg32645(
    x: float, y: float, net_offset_xy: Sequence[float]
) -> tuple[float, float]:
    """SUMO net coords -> EPSG:32645 metres (absolute = stored - netOffset, M4 ADR)."""
    if len(net_offset_xy) != 2:
        raise ProtocolValidationError("net_offset_xy must have exactly two components")
    return float(x) - float(net_offset_xy[0]), float(y) - float(net_offset_xy[1])


def convert_m7_vehicle(vehicle: Mapping[str, Any], net_offset_xy: Sequence[float]) -> dict[str, Any]:
    """Convert one M7 v0 frame vehicle (raw net coords) to a wire vehicle."""
    easting, northing = net_coords_to_epsg32645(
        float(vehicle["x"]), float(vehicle["y"]), net_offset_xy
    )
    return {
        "id": str(vehicle["id"]),
        "type_id": str(vehicle["type"]),
        "edge": str(vehicle["edge"]),
        "lane": int(vehicle["lane"]),
        "easting_m": round(easting, 3),
        "northing_m": round(northing, 3),
        "speed_mps": round(float(vehicle["speed"]), 3),
        "heading_deg": round(float(vehicle["angle"]), 3),
    }


def convert_m7_frame(frame: Mapping[str, Any], net_offset_xy: Sequence[float]) -> dict[str, Any]:
    """Convert one M7 v0 frame dict to a protocol frame payload (no seq yet)."""
    return {
        "t_sim_s": float(frame["t"]),
        "vehicles": [convert_m7_vehicle(v, net_offset_xy) for v in frame.get("vehicles", [])],
    }


def make_hello(
    *,
    version_min: int = PROTOCOL_VERSION,
    version_max: int = PROTOCOL_VERSION,
    client: str = "traffic-twin-reference-client",
    auth_token: str | None = None,
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "type": "hello",
        "version": PROTOCOL_VERSION,
        "protocol": PROTOCOL_NAME,
        "version_min": version_min,
        "version_max": version_max,
        "client": client,
    }
    if auth_token is not None:
        message["auth_token"] = auth_token
    return message


def make_hello_ack(
    *,
    session_id: str,
    version: int = PROTOCOL_VERSION,
    server: str = "traffic-twin-python",
    crs: str = DEFAULT_CRS,
    origin_easting_m: float = 0.0,
    origin_northing_m: float = 0.0,
    net_offset_xy: Sequence[float] | None = None,
    step_length_s: float = 1.0,
    scenario_id: str = "",
    synthetic_label: str = "",
) -> dict[str, Any]:
    message: dict[str, Any] = {
        "type": "hello_ack",
        "version": version,
        "protocol": PROTOCOL_NAME,
        "server": server,
        "session_id": session_id,
        "crs": crs,
        "origin_easting_m": float(origin_easting_m),
        "origin_northing_m": float(origin_northing_m),
        "step_length_s": float(step_length_s),
        "scenario_id": scenario_id,
        "synthetic_label": synthetic_label,
    }
    if net_offset_xy is not None:
        message["net_offset_xy"] = [float(net_offset_xy[0]), float(net_offset_xy[1])]
    return message


def make_frame(
    *,
    seq: int,
    t_sim_s: float,
    vehicles: Sequence[Mapping[str, Any]],
    dropped_since_last: int = 0,
) -> dict[str, Any]:
    return {
        "type": "frame",
        "version": PROTOCOL_VERSION,
        "seq": int(seq),
        "t_sim_s": float(t_sim_s),
        "vehicles": [dict(v) for v in vehicles],
        "dropped_since_last": int(dropped_since_last),
    }


def make_snapshot(
    *,
    seq: int,
    snapshot_of_seq: int,
    t_sim_s: float,
    vehicles: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "type": "snapshot",
        "version": PROTOCOL_VERSION,
        "seq": int(seq),
        "snapshot_of_seq": int(snapshot_of_seq),
        "t_sim_s": float(t_sim_s),
        "vehicles": [dict(v) for v in vehicles],
    }


def make_event(
    *,
    seq: int,
    t_sim_s: float,
    kind: str,
    vehicle_id: str,
    type_id: str = "",
) -> dict[str, Any]:
    return {
        "type": "event",
        "version": PROTOCOL_VERSION,
        "seq": int(seq),
        "t_sim_s": float(t_sim_s),
        "kind": kind,
        "vehicle_id": vehicle_id,
        "type_id": type_id,
    }


def make_ping(nonce: str | int) -> dict[str, Any]:
    return {"type": "ping", "version": PROTOCOL_VERSION, "nonce": nonce}


def make_pong(nonce: str | int, *, t_sim_s: float = 0.0) -> dict[str, Any]:
    return {"type": "pong", "version": PROTOCOL_VERSION, "nonce": nonce, "t_sim_s": float(t_sim_s)}


def make_resync() -> dict[str, Any]:
    return {"type": "resync", "version": PROTOCOL_VERSION}


def make_error(code: str, message: str) -> dict[str, Any]:
    return {
        "type": "error",
        "version": PROTOCOL_VERSION,
        "code": code,
        "message": message,
    }


def make_bye() -> dict[str, Any]:
    return {"type": "bye", "version": PROTOCOL_VERSION}


def _validate_vehicle(vehicle: Any, where: str) -> None:
    _require(isinstance(vehicle, Mapping), f"{where}: vehicle must be an object")
    for field in ("id", "type_id", "edge"):
        _require(
            isinstance(vehicle.get(field), str) and vehicle[field] != "",
            f"{where}: vehicle.{field} must be a non-empty string",
        )
    lane = vehicle.get("lane")
    _require(isinstance(lane, int) and not isinstance(lane, bool) and lane >= 0,
             f"{where}: vehicle.lane must be an integer >= 0")
    for field in ("easting_m", "northing_m", "speed_mps", "heading_deg"):
        _require(_finite_number(vehicle.get(field)),
                 f"{where}: vehicle.{field} must be a finite number")
    _require(float(vehicle["speed_mps"]) >= 0.0, f"{where}: vehicle.speed_mps must be >= 0")


def validate_message(message: Any) -> dict[str, Any]:
    """Validate one decoded message against protocol v1 rules.

    Unknown extra fields are allowed (additive evolution within a major
    version). Returns the message unchanged on success.
    """
    _require(isinstance(message, Mapping), "message must be a JSON object")
    msg_type = message.get("type")
    _require(msg_type in MESSAGE_TYPES, f"unknown message type: {msg_type!r}")
    _require(message.get("version") == PROTOCOL_VERSION,
             f"unsupported protocol version: {message.get('version')!r} (expected {PROTOCOL_VERSION})")

    if msg_type == "hello":
        _require(message.get("protocol") == PROTOCOL_NAME,
                 f"hello.protocol must be {PROTOCOL_NAME!r}")
        _require(isinstance(message.get("version_min"), int)
                 and isinstance(message.get("version_max"), int),
                 "hello.version_min/version_max must be integers")
        if "auth_token" in message:
            _require(isinstance(message["auth_token"], str),
                     "hello.auth_token must be a string")
    elif msg_type == "hello_ack":
        _require(message.get("protocol") == PROTOCOL_NAME,
                 f"hello_ack.protocol must be {PROTOCOL_NAME!r}")
        for field in ("session_id", "crs"):
            _require(isinstance(message.get(field), str) and message[field] != "",
                     f"hello_ack.{field} must be a non-empty string")
        for field in ("origin_easting_m", "origin_northing_m", "step_length_s"):
            _require(_finite_number(message.get(field)),
                     f"hello_ack.{field} must be a finite number")
    elif msg_type in ("frame", "snapshot"):
        seq = message.get("seq")
        _require(isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0,
                 f"{msg_type}.seq must be an integer >= 0")
        if msg_type == "snapshot":
            ref = message.get("snapshot_of_seq")
            _require(isinstance(ref, int) and not isinstance(ref, bool) and ref >= 0,
                     "snapshot.snapshot_of_seq must be an integer >= 0")
        _require(_finite_number(message.get("t_sim_s")) and float(message["t_sim_s"]) >= 0,
                 f"{msg_type}.t_sim_s must be a finite number >= 0")
        vehicles = message.get("vehicles")
        _require(isinstance(vehicles, list), f"{msg_type}.vehicles must be a list")
        for index, vehicle in enumerate(vehicles):
            _validate_vehicle(vehicle, f"{msg_type}.vehicles[{index}]")
        if msg_type == "frame" and "dropped_since_last" in message:
            dropped = message["dropped_since_last"]
            _require(isinstance(dropped, int) and not isinstance(dropped, bool) and dropped >= 0,
                     "frame.dropped_since_last must be an integer >= 0")
    elif msg_type == "event":
        seq = message.get("seq")
        _require(isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0,
                 "event.seq must be an integer >= 0")
        _require(_finite_number(message.get("t_sim_s")) and float(message["t_sim_s"]) >= 0,
                 "event.t_sim_s must be a finite number >= 0")
        _require(message.get("kind") in EVENT_KINDS,
                 f"event.kind must be one of {EVENT_KINDS}")
        _require(isinstance(message.get("vehicle_id"), str) and message["vehicle_id"] != "",
                 "event.vehicle_id must be a non-empty string")
    elif msg_type == "ping":
        _require("nonce" in message, "ping.nonce is required")
    elif msg_type == "pong":
        _require("nonce" in message, "pong.nonce is required")
        if "t_sim_s" in message:
            _require(_finite_number(message["t_sim_s"]), "pong.t_sim_s must be a finite number")
    elif msg_type == "error":
        _require(message.get("code") in ERROR_CODES,
                 f"error.code must be one of {ERROR_CODES}")
        _require(isinstance(message.get("message"), str), "error.message must be a string")
    return dict(message)


__all__ = [
    "DEFAULT_CRS",
    "DEFAULT_MAX_MESSAGE_BYTES",
    "ERROR_CODES",
    "EVENT_KINDS",
    "MESSAGE_TYPES",
    "PROTOCOL_NAME",
    "PROTOCOL_VERSION",
    "SUPPORTED_VERSIONS",
    "ProtocolValidationError",
    "convert_m7_frame",
    "convert_m7_vehicle",
    "make_bye",
    "make_error",
    "make_event",
    "make_frame",
    "make_hello",
    "make_hello_ack",
    "make_ping",
    "make_pong",
    "make_resync",
    "make_snapshot",
    "negotiate_version",
    "net_coords_to_epsg32645",
    "validate_message",
]
