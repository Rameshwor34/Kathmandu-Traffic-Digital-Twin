"""Reference Traffic-Twin Protocol v1 server (M8).

Threaded TCP server (stdlib ``socketserver``), localhost by default.
Session flow: client must send HELLO first (version negotiation); the
server replies HELLO_ACK, then streams source payloads as FRAME/EVENT
messages with monotonic ``seq`` while a reader thread services client
PING (->PONG) and RESYNC (->SNAPSHOT of the latest sent frame). Source
payloads are dicts shaped like protocol messages minus envelope fields
(``type``/``t_sim_s``/``vehicles`` or event fields); the server assigns
``seq``, validates every outgoing message, and sends BYE at stream end.
Sending is blocking (TCP backpressure): v1 never silently drops frames,
so ``dropped_since_last`` is always 0 from this server.
"""

from __future__ import annotations

import hmac
import queue
import socketserver
import threading
import time
import uuid
from typing import Any, Callable, Iterator

from traffic_twin.protocol.codec import MessageDecoder, ProtocolCodecError, encode_message
from traffic_twin.protocol.messages import (
    PROTOCOL_VERSION,
    ProtocolValidationError,
    make_bye,
    make_error,
    make_event,
    make_frame,
    make_hello_ack,
    make_pong,
    make_snapshot,
    negotiate_version,
    validate_message,
)

_EOF = object()


class _Handler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: ProtocolServer = self.server  # type: ignore[assignment]
        decoder = MessageDecoder(max_bytes=server.max_message_bytes)
        incoming: queue.Queue[Any] = queue.Queue()
        reader_errors: list[BaseException] = []

        def _send(message: dict[str, Any]) -> bool:
            try:
                validate_message(message)
                self.request.sendall(encode_message(message, max_bytes=server.max_message_bytes))
                return True
            except (ProtocolValidationError, ProtocolCodecError, OSError) as exc:
                reader_errors.append(exc)
                return False

        def _reader() -> None:
            try:
                while True:
                    try:
                        chunk = self.request.recv(65536)
                    except TimeoutError:
                        continue
                    if not chunk:
                        break
                    for message in decoder.feed(chunk):
                        incoming.put(message)
            except (OSError, ProtocolCodecError) as exc:
                reader_errors.append(exc)
            finally:
                incoming.put(_EOF)

        # --- HELLO phase (bounded wait; the socket itself stays blocking,
        # the deadline is enforced on the queue below) ---
        reader = threading.Thread(target=_reader, name="protocol-reader", daemon=True)
        reader.start()
        deadline = time.monotonic() + server.hello_timeout_s
        hello: Any = None
        while time.monotonic() < deadline:
            try:
                item = incoming.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is _EOF:
                return
            hello = item
            break
        if hello is None:
            _send(make_error("malformed_message", "no HELLO received within timeout"))
            return
        try:
            validate_message(hello)
        except ProtocolValidationError as exc:
            _send(make_error("malformed_message", f"HELLO failed validation: {exc}"))
            return
        if hello.get("type") != "hello":
            _send(make_error("malformed_message", f"expected HELLO first, got {hello.get('type')!r}"))
            return
        if server.auth_token is not None:
            presented = hello.get("auth_token")
            if not isinstance(presented, str) or not hmac.compare_digest(
                presented, server.auth_token
            ):
                _send(make_error("unauthorized", "missing or incorrect auth_token"))
                return
        negotiated = negotiate_version(hello.get("version_min"), hello.get("version_max"))
        if negotiated is None:
            _send(make_error(
                "unsupported_version",
                f"no common protocol version (client {hello.get('version_min')}..{hello.get('version_max')}, "
                f"server {PROTOCOL_VERSION})",
            ))
            return

        ack = make_hello_ack(
            session_id=uuid.uuid4().hex,
            version=negotiated,
            crs=server.crs,
            origin_easting_m=server.origin_easting_m,
            origin_northing_m=server.origin_northing_m,
            net_offset_xy=server.net_offset_xy,
            step_length_s=server.step_length_s,
            scenario_id=server.scenario_id,
            synthetic_label=server.synthetic_label,
        )
        if not _send(ack):
            return

        # --- Streaming phase ---
        seq = 0
        latest_frame: dict[str, Any] | None = None
        latest_seq = -1
        stop = False
        try:
            for payload in server.source_factory():
                # Service control messages between frames.
                while True:
                    try:
                        item = incoming.get_nowait()
                    except queue.Empty:
                        break
                    if item is _EOF:
                        stop = True
                        break
                    if item.get("type") == "ping":
                        _send(make_pong(item.get("nonce"), t_sim_s=latest_frame["t_sim_s"] if latest_frame else 0.0))
                    elif item.get("type") == "resync":
                        if latest_frame is None:
                            _send(make_error("resync_unavailable", "no frame has been sent yet"))
                        else:
                            _send(make_snapshot(
                                seq=seq,
                                snapshot_of_seq=latest_seq,
                                t_sim_s=latest_frame["t_sim_s"],
                                vehicles=latest_frame["vehicles"],
                            ))
                            seq += 1
                    elif item.get("type") == "bye":
                        stop = True
                        break
                if stop:
                    break

                payload_type = payload.get("type")
                if payload_type == "frame":
                    message = make_frame(
                        seq=seq,
                        t_sim_s=float(payload["t_sim_s"]),
                        vehicles=payload["vehicles"],
                    )
                    latest_frame = {"t_sim_s": float(payload["t_sim_s"]), "vehicles": payload["vehicles"]}
                    latest_seq = seq
                elif payload_type == "event":
                    message = make_event(
                        seq=seq,
                        t_sim_s=float(payload["t_sim_s"]),
                        kind=str(payload["kind"]),
                        vehicle_id=str(payload["vehicle_id"]),
                        type_id=str(payload.get("type_id", "")),
                    )
                else:
                    _send(make_error("internal_error", f"source yielded unknown payload type {payload_type!r}"))
                    return
                seq += 1
                if not _send(message):
                    return
                if server.send_interval_s > 0:
                    time.sleep(server.send_interval_s)
                if server.stop_event.is_set():
                    break
        except Exception as exc:  # source errors must not hang the session
            server.last_error = f"streaming failed: {exc}"
            _send(make_error("internal_error", f"streaming failed: {exc}"))
            return
        # Grace drain: answer control messages that arrive just as the
        # source ends (e.g. a client PING after the last frame) before BYE.
        if not stop:
            drain_deadline = time.monotonic() + 1.0
            while time.monotonic() < drain_deadline:
                try:
                    item = incoming.get(timeout=0.1)
                except queue.Empty:
                    continue
                if item is _EOF or item.get("type") == "bye":
                    break
                if item.get("type") == "ping":
                    _send(make_pong(item.get("nonce"), t_sim_s=latest_frame["t_sim_s"] if latest_frame else 0.0))
                elif item.get("type") == "resync" and latest_frame is not None:
                    _send(make_snapshot(
                        seq=seq,
                        snapshot_of_seq=latest_seq,
                        t_sim_s=latest_frame["t_sim_s"],
                        vehicles=latest_frame["vehicles"],
                    ))
                    seq += 1
        _send(make_bye())


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


class ProtocolServer:
    """Reference protocol server over a payload source factory."""

    def __init__(
        self,
        source_factory: Callable[[], Iterator[dict[str, Any]]],
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        origin_easting_m: float = 0.0,
        origin_northing_m: float = 0.0,
        net_offset_xy: Any = None,
        crs: str = "EPSG:32645",
        step_length_s: float = 1.0,
        scenario_id: str = "",
        synthetic_label: str = "",
        send_interval_s: float = 0.0,
        hello_timeout_s: float = 10.0,
        max_message_bytes: int = 16 * 1024 * 1024,
        auth_token: str | None = None,
        tls_context: Any = None,
    ) -> None:
        self.source_factory = source_factory
        self.host = host
        self.requested_port = port
        self.origin_easting_m = float(origin_easting_m)
        self.origin_northing_m = float(origin_northing_m)
        self.net_offset_xy = net_offset_xy
        self.crs = crs
        self.step_length_s = float(step_length_s)
        self.scenario_id = scenario_id
        self.synthetic_label = synthetic_label
        self.send_interval_s = float(send_interval_s)
        self.hello_timeout_s = float(hello_timeout_s)
        self.max_message_bytes = int(max_message_bytes)
        self.auth_token = auth_token
        self.tls_context = tls_context
        self.port: int | None = None
        self.last_error: str | None = None
        self.stop_event = threading.Event()
        self._httpd: _Server | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> "ProtocolServer":
        httpd = _Server((self.host, self.requested_port), _Handler)
        if self.tls_context is not None:
            httpd.socket = self.tls_context.wrap_socket(httpd.socket, server_side=True)
        # socketserver stores the handler class; expose this config on it.
        httpd.source_factory = self.source_factory  # type: ignore[attr-defined]
        httpd.origin_easting_m = self.origin_easting_m  # type: ignore[attr-defined]
        httpd.origin_northing_m = self.origin_northing_m  # type: ignore[attr-defined]
        httpd.net_offset_xy = self.net_offset_xy  # type: ignore[attr-defined]
        httpd.crs = self.crs  # type: ignore[attr-defined]
        httpd.step_length_s = self.step_length_s  # type: ignore[attr-defined]
        httpd.scenario_id = self.scenario_id  # type: ignore[attr-defined]
        httpd.synthetic_label = self.synthetic_label  # type: ignore[attr-defined]
        httpd.send_interval_s = self.send_interval_s  # type: ignore[attr-defined]
        httpd.hello_timeout_s = self.hello_timeout_s  # type: ignore[attr-defined]
        httpd.max_message_bytes = self.max_message_bytes  # type: ignore[attr-defined]
        httpd.auth_token = self.auth_token  # type: ignore[attr-defined]
        httpd.stop_event = self.stop_event  # type: ignore[attr-defined]
        httpd.last_error = None  # type: ignore[attr-defined]
        self._httpd = httpd
        self.port = int(httpd.server_address[1])
        self._thread = threading.Thread(
            target=httpd.serve_forever, kwargs={"poll_interval": 0.05},
            name="protocol-server", daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        self.stop_event.set()
        if self._httpd is not None:
            self.last_error = getattr(self._httpd, "last_error", None) or self.last_error
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=10)
            self._thread = None

    def __enter__(self) -> "ProtocolServer":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()


__all__ = ["ProtocolServer"]
