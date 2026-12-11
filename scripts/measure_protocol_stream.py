"""Measure Traffic-Twin Protocol v1 loopback streaming of M7 recordings.

Usage:
  python scripts/measure_protocol_stream.py [--output-dir DIR]
      [--sample-frames PATH] [--sample-net PATH]
      [--full-frames PATH] [--full-net PATH]

For each dataset: starts the reference ProtocolServer in-process, connects
with the ReferenceClient, verifies HELLO/HELLO_ACK fields, streams every
recorded frame (checking monotonic seq, count, and an EPSG:32645
coordinate spot-check), exercises PING/PONG and RESYNC/SNAPSHOT
mid-stream, and measures wall time, payload/wire bytes and throughput.
Writes protocol_manifest.json under the output dir (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _payload_bytes(message: dict) -> int:
    return len(json.dumps(message, separators=(",", ":"), sort_keys=True).encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.protocol.client import ReferenceClient
    from traffic_twin.protocol.messages import convert_m7_frame
    from traffic_twin.protocol.server import ProtocolServer
    from traffic_twin.sumo.netconvert import parse_net_summary

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/generated/sumo/protocol_m8")
    parser.add_argument("--sample-frames", default="data/generated/sumo/traci_m7/sample/traci/frames.jsonl")
    parser.add_argument("--sample-net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--full-frames", default="data/generated/sumo/traci_m7/full_pilot/traci/frames.jsonl")
    parser.add_argument("--full-net", default="data/generated/sumo/kmc_pilot_m4/kmc_pilot.net.xml")
    parser.add_argument("--interval-s", type=float, default=0.01,
                        help="server send interval between frames (0 = unpaced)")
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    def run_dataset(label: str, frames_path: Path, net_path: Path) -> tuple[dict, bool]:
        offset = parse_net_summary(net_path)["net_offset_xy"]
        raw_frames = [
            json.loads(line) for line in frames_path.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        payloads = [
            {"type": "frame", **convert_m7_frame(frame, offset)} for frame in raw_frames
        ]
        eastings = [v["easting_m"] for p in payloads for v in p["vehicles"]]
        northings = [v["northing_m"] for p in payloads for v in p["vehicles"]]
        origin_e = (min(eastings) + max(eastings)) / 2.0 if eastings else 0.0
        origin_n = (min(northings) + max(northings)) / 2.0 if northings else 0.0

        def source_factory():
            yield from payloads

        ok = True
        notes: list[str] = []
        server = ProtocolServer(
            source_factory,
            origin_easting_m=origin_e,
            origin_northing_m=origin_n,
            net_offset_xy=offset,
            step_length_s=1.0,
            scenario_id=f"protocol_measure_{label}",
            synthetic_label="SYNTHETIC SEEDED DEMAND (M6/M7) recorded frames - not observed traffic",
            send_interval_s=args.interval_s,
        ).start()
        frames_seen: list[dict] = []
        seqs: list[int] = []
        payload_total = 0
        ping_ok = snapshot_ok = False
        started = time.perf_counter()
        try:
            with ReferenceClient("127.0.0.1", server.port) as client:
                ack = client.hello()
                if ack.get("crs") != "EPSG:32645" or ack.get("scenario_id") != f"protocol_measure_{label}":
                    ok = False
                    notes.append(f"unexpected HELLO_ACK: {ack}")
                ping_done = snapshot_done = False
                while True:
                    message = client.next_message()
                    if message["type"] == "bye":
                        break
                    if message["type"] == "frame":
                        frames_seen.append(message)
                        seqs.append(message["seq"])
                        payload_total += _payload_bytes(message)
                        if len(frames_seen) == 10 and not ping_done:
                            pong = client.ping("measure-1")
                            ping_ok = pong.get("nonce") == "measure-1"
                            ping_done = True
                        elif len(frames_seen) == 20 and not snapshot_done:
                            snap = client.request_snapshot()
                            ref = snap.get("snapshot_of_seq", -1)
                            snapshot_ok = (
                                isinstance(ref, int)
                                and 0 <= ref < len(payloads)
                                and snap.get("vehicles") == payloads[ref]["vehicles"]
                            )
                            snapshot_done = True
                    elif message["type"] == "event":
                        seqs.append(message["seq"])
                client.bye()
                bytes_on_socket = client.bytes_received
        finally:
            wall = time.perf_counter() - started
            server.stop()

        if seqs != sorted(seqs) or len(seqs) != len(set(seqs)):
            ok = False
            notes.append("seq not strictly increasing")
        if len(frames_seen) != len(payloads):
            ok = False
            notes.append(f"frame count {len(frames_seen)} != source {len(payloads)}")
        # Coordinate spot-check: first vehicle of first frame vs raw - offset.
        spot = None
        for raw_index, raw_frame in enumerate(raw_frames):
            if not raw_frame.get("vehicles"):
                continue
            raw = raw_frame["vehicles"][0]
            expected = (round(raw["x"] - offset[0], 3), round(raw["y"] - offset[1], 3))
            wire_frame = frames_seen[raw_index] if raw_index < len(frames_seen) else {}
            wire = wire_frame.get("vehicles", [{}])[0] if wire_frame.get("vehicles") else {}
            spot = {
                "vehicle_id": raw["id"],
                "raw_frame_index": raw_index,
                "expected_easting_m": expected[0],
                "expected_northing_m": expected[1],
                "wire_easting_m": wire.get("easting_m"),
                "wire_northing_m": wire.get("northing_m"),
                "match": (wire.get("easting_m"), wire.get("northing_m")) == expected,
            }
            break
        if spot is not None and not spot["match"]:
            ok = False
            notes.append("coordinate spot-check mismatch")
        wire_bytes = payload_total + 4 * len(frames_seen)
        entry = {
            "frames_path": str(frames_path),
            "net_path": str(net_path),
            "net_offset_xy": offset,
            "origin_easting_m": origin_e,
            "origin_northing_m": origin_n,
            "source_frames": len(payloads),
            "send_interval_s": args.interval_s,
            "frames_received": len(frames_seen),
            "ping_pong_ok": ping_ok,
            "resync_snapshot_ok": snapshot_ok,
            "wall_seconds": round(wall, 3),
            "payload_bytes_frames": payload_total,
            "wire_bytes_frames_est": wire_bytes,
            "socket_bytes_received": bytes_on_socket,
            "frames_per_second": round(len(frames_seen) / wall, 2) if wall > 0 else None,
            "coordinate_spot_check": spot,
            "notes": notes,
            "server_last_error": server.last_error,
        }
        return entry, ok and ping_ok and snapshot_ok

    output_dir = resolve(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"protocol_version": 1, "transport": "TCP loopback, length-prefixed JSON"}
    all_ok = True
    for label, frames_arg, net_arg in (
        ("sample", args.sample_frames, args.sample_net),
        ("full_pilot", args.full_frames, args.full_net),
    ):
        entry, ok = run_dataset(label, resolve(frames_arg), resolve(net_arg))
        manifest[label] = entry
        all_ok = all_ok and ok
        print(f"{label}: ok={ok} frames={entry['frames_received']}/{entry['source_frames']} "
              f"wall={entry['wall_seconds']}s payload={entry['payload_bytes_frames']}B "
              f"wire_est={entry['wire_bytes_frames_est']}B socket={entry['socket_bytes_received']}B "
              f"ping={entry['ping_pong_ok']} snapshot={entry['resync_snapshot_ok']} "
              f"spot_match={entry['coordinate_spot_check']['match'] if entry['coordinate_spot_check'] else None}")

    manifest_path = output_dir / "protocol_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest: {manifest_path}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
