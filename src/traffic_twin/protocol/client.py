"""Reference Traffic-Twin Protocol v1 client (M8).

Stdlib-only client used by tests and measurement scripts to probe a
protocol server. It is the conformance oracle for the Unity (C#) client
specified in ``protocol/README.md``: same handshake, same message
handling, same validation. Messages interleaved while awaiting a
PONG/SNAPSHOT are pushed back to the front of the inbox in their original
order, never dropped or reordered.
"""

from __future__ import annotations

import socket
from collections import deque
from typing import Any

from traffic_twin.protocol.codec import MessageDecoder, ProtocolCodecError, encode_message
from traffic_twin.protocol.messages import (
    DEFAULT_MAX_MESSAGE_BYTES,
    ProtocolValidationError,
    make_bye,
    make_hello,
    make_ping,
    make_resync,
    validate_message,
)


class ProtocolClientError(RuntimeError):
    """Raised when the peer violates the protocol or the connection fails."""


class ReferenceClient:
    def __init__(
        self,
        host: str,
        port: int,
        *,
        timeout_s: float = 30.0,
        max_message_bytes: int = DEFAULT_MAX_MESSAGE_BYTES,
        ssl_context: Any = None,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.timeout_s = float(timeout_s)
        self.max_message_bytes = int(max_message_bytes)
        self.ssl_context = ssl_context
        self._socket: socket.socket | None = None
        self._decoder = MessageDecoder(max_bytes=self.max_message_bytes)
        self._inbox: deque[dict[str, Any]] = deque()
        self.hello_ack: dict[str, Any] | None = None
        self.bytes_received = 0

    def connect(self) -> "ReferenceClient":
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout_s)
        if self.ssl_context is not None:
            sock = self.ssl_context.wrap_socket(sock, server_hostname=self.host)
        sock.settimeout(self.timeout_s)
        self._socket = sock
        return self

    def _require_socket(self) -> socket.socket:
        if self._socket is None:
            raise ProtocolClientError("client is not connected")
        return self._socket

    def _send(self, message: dict[str, Any]) -> None:
        validate_message(message)
        try:
            self._require_socket().sendall(
                encode_message(message, max_bytes=self.max_message_bytes)
            )
        except OSError as exc:
            raise ProtocolClientError(f"send failed: {exc}") from exc

    def _fill_inbox(self) -> None:
        sock = self._require_socket()
        try:
            chunk = sock.recv(65536)
        except OSError as exc:
            raise ProtocolClientError(f"receive failed: {exc}") from exc
        if not chunk:
            raise ProtocolClientError("connection closed by server")
        self.bytes_received += len(chunk)
        try:
            messages = self._decoder.feed(chunk)
        except ProtocolCodecError as exc:
            raise ProtocolClientError(str(exc)) from exc
        for message in messages:
            try:
                self._inbox.append(validate_message(message))
            except ProtocolValidationError as exc:
                raise ProtocolClientError(f"invalid message from server: {exc}") from exc

    def next_message(self) -> dict[str, Any]:
        """Return the next validated message in wire order."""
        while not self._inbox:
            self._fill_inbox()
        return self._inbox.popleft()

    def _await_matching(self, wanted_type: str, predicate: Any) -> dict[str, Any]:
        skipped: list[dict[str, Any]] = []
        try:
            for _ in range(100000):
                message = self.next_message()
                if message.get("type") == wanted_type and predicate(message):
                    return message
                if message.get("type") == "error":
                    raise ProtocolClientError(
                        f"server error while awaiting {wanted_type}: "
                        f"{message.get('code')}: {message.get('message')}"
                    )
                if message.get("type") == "bye":
                    raise ProtocolClientError(f"server sent BYE while awaiting {wanted_type}")
                skipped.append(message)
            raise ProtocolClientError(f"{wanted_type} not received")
        finally:
            # Restore skipped messages ahead of anything newer, in order.
            self._inbox.extendleft(reversed(skipped))

    def hello(
        self,
        *,
        version_min: int = 1,
        version_max: int = 1,
        client: str = "traffic-twin-reference-client",
        auth_token: str | None = None,
    ) -> dict[str, Any]:
        self._send(make_hello(
            version_min=version_min, version_max=version_max,
            client=client, auth_token=auth_token,
        ))
        message = self.next_message()
        if message.get("type") == "error":
            raise ProtocolClientError(
                f"server rejected HELLO: {message.get('code')}: {message.get('message')}"
            )
        if message.get("type") != "hello_ack":
            raise ProtocolClientError(f"expected hello_ack, got {message.get('type')!r}")
        self.hello_ack = message
        return message

    def ping(self, nonce: str | int = 1) -> dict[str, Any]:
        """Send PING and return the matching PONG (frames may interleave)."""
        self._send(make_ping(nonce))
        return self._await_matching("pong", lambda m: m.get("nonce") == nonce)

    def request_snapshot(self) -> dict[str, Any]:
        """Send RESYNC and return the SNAPSHOT (frames may interleave)."""
        self._send(make_resync())
        return self._await_matching("snapshot", lambda m: True)

    def bye(self) -> None:
        try:
            self._send(make_bye())
        except (ProtocolClientError, ProtocolValidationError):
            pass

    def close(self) -> None:
        if self._socket is not None:
            try:
                self._socket.close()
            finally:
                self._socket = None

    def __enter__(self) -> "ReferenceClient":
        return self.connect()

    def __exit__(self, *exc: Any) -> None:
        try:
            self.bye()
        except (ProtocolClientError, ProtocolValidationError, OSError):
            pass
        self.close()


__all__ = ["ProtocolClientError", "ReferenceClient"]
