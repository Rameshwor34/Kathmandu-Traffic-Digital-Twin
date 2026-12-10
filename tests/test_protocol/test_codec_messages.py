"""Unit tests for protocol codec + message validation/conversion (M8)."""

import json
import struct
from pathlib import Path

import pytest

from traffic_twin.protocol.codec import MessageDecoder, ProtocolCodecError, encode_message
from traffic_twin.protocol.messages import (
    ProtocolValidationError,
    convert_m7_frame,
    make_frame,
    make_hello,
    negotiate_version,
    net_coords_to_epsg32645,
    validate_message,
)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "protocol" / "frame.schema.json"

VEHICLE = {
    "id": "veh_0000", "type_id": "motorcycle", "edge": "-105069931", "lane": 0,
    "easting_m": 332769.82, "northing_m": 3066118.34, "speed_mps": 8.5, "heading_deg": 90.0,
}


def test_codec_roundtrip_single():
    message = {"type": "ping", "version": 1, "nonce": "abc"}
    decoder = MessageDecoder()
    assert decoder.feed(encode_message(message)) == [message]
    assert decoder.buffered_bytes == 0


def test_codec_coalesced_and_fragmented():
    first = {"type": "ping", "version": 1, "nonce": 1}
    second = {"type": "pong", "version": 1, "nonce": 1, "t_sim_s": 3.0}
    blob = encode_message(first) + encode_message(second)
    # Coalesced: everything at once.
    assert MessageDecoder().feed(blob) == [first, second]
    # Fragmented: one byte at a time.
    decoder = MessageDecoder()
    received = []
    for index in range(len(blob)):
        received.extend(decoder.feed(blob[index:index + 1]))
    assert received == [first, second]


def test_codec_rejects_oversize_and_garbage():
    with pytest.raises(ProtocolCodecError):
        encode_message({"type": "ping", "version": 1, "nonce": "x" * 100}, max_bytes=10)
    decoder = MessageDecoder(max_bytes=1024)
    with pytest.raises(ProtocolCodecError):
        decoder.feed(struct.pack("<I", 2048) + b"{}")
    decoder = MessageDecoder()
    payload = b"not json"
    with pytest.raises(ProtocolCodecError):
        decoder.feed(struct.pack("<I", len(payload)) + payload)
    decoder = MessageDecoder()
    payload = b"[1, 2, 3]"
    with pytest.raises(ProtocolCodecError):
        decoder.feed(struct.pack("<I", len(payload)) + payload)


def test_validate_good_messages():
    validate_message(make_hello())
    frame = make_frame(seq=0, t_sim_s=0.0, vehicles=[VEHICLE])
    assert validate_message(frame) == frame
    validate_message({"type": "error", "version": 1, "code": "internal_error", "message": "boom"})


def test_validate_rejects_bad_messages():
    bad_version = make_frame(seq=0, t_sim_s=0.0, vehicles=[])
    bad_version["version"] = 2
    with pytest.raises(ProtocolValidationError):
        validate_message(bad_version)

    missing_field = dict(VEHICLE)
    del missing_field["edge"]
    with pytest.raises(ProtocolValidationError):
        validate_message(make_frame(seq=0, t_sim_s=0.0, vehicles=[missing_field]))

    negative_speed = dict(VEHICLE, speed_mps=-1.0)
    with pytest.raises(ProtocolValidationError):
        validate_message(make_frame(seq=0, t_sim_s=0.0, vehicles=[negative_speed]))

    with pytest.raises(ProtocolValidationError):
        validate_message({"type": "nope", "version": 1})
    with pytest.raises(ProtocolValidationError):
        validate_message({"type": "event", "version": 1, "seq": 0, "t_sim_s": 0.0,
                          "kind": "teleported", "vehicle_id": "veh_0000"})
    with pytest.raises(ProtocolValidationError):
        validate_message({"type": "snapshot", "version": 1, "seq": 1, "t_sim_s": 0.0, "vehicles": []})


def test_negotiate_version():
    assert negotiate_version(1, 1) == 1
    assert negotiate_version(1, 5) == 1
    assert negotiate_version(2, 5) is None
    assert negotiate_version("1", 1) is None


def test_coordinate_conversion_known_point():
    # M4 sample centre junction: stored net coords - netOffset = EPSG:32645.
    easting, northing = net_coords_to_epsg32645(
        991.48, 819.30, [-331778.34, -3065299.04]
    )
    assert easting == pytest.approx(332769.82, abs=0.01)
    assert northing == pytest.approx(3066118.34, abs=0.01)


def test_convert_m7_frame():
    m7 = {
        "t": 12.0,
        "vehicles": [
            {"id": "veh_0000", "type": "motorcycle", "edge": "-105069931", "lane": 0,
             "x": 991.48, "y": 819.30, "speed": 8.5, "angle": 90.0}
        ],
    }
    payload = convert_m7_frame(m7, [-331778.34, -3065299.04])
    assert payload["t_sim_s"] == 12.0
    vehicle = payload["vehicles"][0]
    assert vehicle["id"] == "veh_0000"
    assert vehicle["type_id"] == "motorcycle"
    assert vehicle["easting_m"] == pytest.approx(332769.82, abs=0.01)
    assert vehicle["northing_m"] == pytest.approx(3066118.34, abs=0.01)
    assert vehicle["heading_deg"] == 90.0


def test_schema_file_matches_implementation():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"].endswith("2020-12/schema")
    assert schema["properties"]["version"]["const"] == 1
    assert set(schema["$defs"]) >= {"vehicle", "hello", "hello_ack", "frame", "event", "snapshot"}
    assert "session_id" in schema["$defs"]["hello_ack"]["required"]
    # Cross-check with the jsonschema library when it is available.
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(schema)
    frame = make_frame(seq=3, t_sim_s=3.0, vehicles=[VEHICLE])
    errors = list(validator.iter_errors(frame))
    assert errors == []
    bad = dict(frame, version=2)
    assert list(validator.iter_errors(bad)) != []
