"""Loopback integration tests for Protocol v1 server/client (M8)."""

import pytest

from traffic_twin.protocol.client import ProtocolClientError, ReferenceClient
from traffic_twin.protocol.messages import make_frame, make_hello_ack
from traffic_twin.protocol.server import ProtocolServer

VEHICLE = {
    "id": "veh_0000", "type_id": "motorcycle", "edge": "e1", "lane": 0,
    "easting_m": 332769.82, "northing_m": 3066118.34, "speed_mps": 8.5, "heading_deg": 90.0,
}


def _payloads(count=12):
    return [
        {"type": "frame", "t_sim_s": float(i), "vehicles": [dict(VEHICLE, id=f"veh_{i:04d}")]}
        for i in range(count)
    ]


def _server(payloads, **overrides):
    kwargs = dict(
        origin_easting_m=332000.0,
        origin_northing_m=3066000.0,
        scenario_id="loopback_test",
        synthetic_label="SYNTHETIC test frames",
        send_interval_s=0.05,
    )
    kwargs.update(overrides)
    return ProtocolServer(lambda: iter(payloads), **kwargs)


def test_loopback_hello_frames_ping_resync_bye():
    payloads = _payloads(12)
    with _server(payloads) as server:
        frames = []
        with ReferenceClient("127.0.0.1", server.port, timeout_s=10.0) as client:
            ack = client.hello()
            assert ack["type"] == "hello_ack"
            assert ack["crs"] == "EPSG:32645"
            assert ack["origin_easting_m"] == 332000.0
            assert ack["scenario_id"] == "loopback_test"
            assert ack["session_id"]

            pong = None
            snapshot = None
            while True:
                message = client.next_message()
                if message["type"] == "bye":
                    break
                assert message["type"] == "frame"
                frames.append(message)
                if len(frames) == 2 and pong is None:
                    pong = client.ping("nonce-1")
                    assert pong["nonce"] == "nonce-1"
                if len(frames) == 5 and snapshot is None:
                    snapshot = client.request_snapshot()
                    # SNAPSHOT echoes the latest frame the server had sent;
                    # it must match that source payload exactly.
                    assert snapshot["vehicles"] == payloads[snapshot["snapshot_of_seq"]]["vehicles"]
                    assert snapshot["seq"] > snapshot["snapshot_of_seq"]

            assert len(frames) == 12
            # seq is a shared session sequence (frame/event/snapshot): the
            # snapshot consumed one seq, leaving exactly one gap in frames.
            seqs = [f["seq"] for f in frames]
            assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
            assert set(range(max(seqs) + 1)) - set(seqs) == {snapshot["seq"]}
            assert pong is not None and snapshot is not None
        assert server.last_error is None


def test_loopback_version_mismatch_rejected():
    with _server(_payloads(2)) as server:
        with ReferenceClient("127.0.0.1", server.port, timeout_s=10.0) as client:
            with pytest.raises(ProtocolClientError, match="unsupported_version"):
                client.hello(version_min=2, version_max=3)


def test_loopback_non_hello_first_rejected():
    with _server(_payloads(2)) as server:
        client = ReferenceClient("127.0.0.1", server.port, timeout_s=10.0).connect()
        try:
            # Send a FRAME before HELLO: the server must answer ERROR.
            from traffic_twin.protocol.codec import encode_message

            client._socket.sendall(encode_message(make_frame(seq=0, t_sim_s=0.0, vehicles=[])))
            message = client.next_message()
            assert message["type"] == "error"
            assert message["code"] == "malformed_message"
        finally:
            client.close()


def test_hello_ack_message_validates():
    from traffic_twin.protocol.messages import validate_message

    ack = make_hello_ack(session_id="s1", origin_easting_m=1.0, origin_northing_m=2.0)
    assert validate_message(ack)["session_id"] == "s1"


def test_loopback_auth_token_accept_and_reject():
    payloads = _payloads(3)
    with _server(payloads, auth_token="s3cret-token") as server:
        # Correct token: session proceeds.
        with ReferenceClient("127.0.0.1", server.port, timeout_s=10.0) as client:
            ack = client.hello(auth_token="s3cret-token")
            assert ack["type"] == "hello_ack"
        # Wrong token and missing token: unauthorized, connection closed.
        for bad_token in ("wrong-token", None):
            client = ReferenceClient("127.0.0.1", server.port, timeout_s=10.0).connect()
            try:
                with pytest.raises(ProtocolClientError, match="unauthorized"):
                    client.hello(auth_token=bad_token)
            finally:
                client.close()
