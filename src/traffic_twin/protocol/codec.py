"""Length-prefixed JSON codec for Traffic-Twin Protocol v1 (M8).

Wire layout per message: 4-byte unsigned little-endian payload length,
followed by exactly that many bytes of UTF-8 JSON (compact separators,
sorted keys, so encoding is deterministic for a given message). The
decoder tolerates arbitrary TCP fragmentation/coalescing: feed it bytes
in any chunking and it yields complete messages.
"""

from __future__ import annotations

import json
import struct
from typing import Any

from traffic_twin.protocol.messages import DEFAULT_MAX_MESSAGE_BYTES

_HEADER = struct.Struct("<I")
HEADER_BYTES = _HEADER.size


class ProtocolCodecError(RuntimeError):
    """Raised when framing/decoding fails (terminal for the connection)."""


def encode_message(message: dict[str, Any], *, max_bytes: int = DEFAULT_MAX_MESSAGE_BYTES) -> bytes:
    payload = json.dumps(message, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if len(payload) > max_bytes:
        raise ProtocolCodecError(
            f"encoded message is {len(payload)} bytes, exceeding the {max_bytes}-byte limit"
        )
    return _HEADER.pack(len(payload)) + payload


class MessageDecoder:
    """Incremental decoder: feed() bytes, get back complete messages."""

    def __init__(self, *, max_bytes: int = DEFAULT_MAX_MESSAGE_BYTES) -> None:
        self._buffer = bytearray()
        self._max_bytes = max_bytes

    def feed(self, data: bytes) -> list[dict[str, Any]]:
        if data:
            self._buffer.extend(data)
        messages: list[dict[str, Any]] = []
        while len(self._buffer) >= HEADER_BYTES:
            (length,) = _HEADER.unpack_from(self._buffer, 0)
            if length > self._max_bytes:
                raise ProtocolCodecError(
                    f"declared message length {length} exceeds the {self._max_bytes}-byte limit"
                )
            if len(self._buffer) < HEADER_BYTES + length:
                break
            payload = bytes(self._buffer[HEADER_BYTES:HEADER_BYTES + length])
            del self._buffer[:HEADER_BYTES + length]
            try:
                decoded = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProtocolCodecError(f"payload is not valid UTF-8 JSON: {exc}") from exc
            if not isinstance(decoded, dict):
                raise ProtocolCodecError("message payload must be a JSON object")
            messages.append(decoded)
        return messages

    @property
    def buffered_bytes(self) -> int:
        return len(self._buffer)


__all__ = [
    "HEADER_BYTES",
    "MessageDecoder",
    "ProtocolCodecError",
    "encode_message",
]
