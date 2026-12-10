"""Serve recorded M7 frames over Traffic-Twin Protocol v1 (TCP).

Usage:
  python scripts/stream_frames.py [--frames PATH] [--net PATH]
      [--host 127.0.0.1] [--port INT] [--interval-s FLOAT]
      [--scenario-id ID] [--synthetic-label TEXT]

Reads an M7 TraCI frames JSONL file (raw SUMO net coordinates), converts
coordinates to EPSG:32645 using the net's netOffset (M4 ADR), and streams
them to protocol clients. The session origin sent in HELLO_ACK is the
centroid of the recorded vehicle positions (advisory: clients subtract it
before float32 rendering). Runs until Ctrl-C; each connection replays the
recording from the start.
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


def _bounds_centroid(frames_path: Path, offset: list[float]) -> tuple[float, float]:
    min_e = min_n = float("inf")
    max_e = max_n = float("-inf")
    with frames_path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            frame = json.loads(line)
            for vehicle in frame.get("vehicles", []):
                easting = float(vehicle["x"]) - offset[0]
                northing = float(vehicle["y"]) - offset[1]
                min_e, max_e = min(min_e, easting), max(max_e, easting)
                min_n, max_n = min(min_n, northing), max(max_n, northing)
    if min_e == float("inf"):
        return 0.0, 0.0
    return (min_e + max_e) / 2.0, (min_n + max_n) / 2.0


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.protocol.messages import convert_m7_frame
    from traffic_twin.protocol.server import ProtocolServer
    from traffic_twin.sumo.netconvert import parse_net_summary

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", default="data/generated/sumo/traci_m7/sample/traci/frames.jsonl")
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=17654)
    parser.add_argument("--interval-s", type=float, default=0.05)
    parser.add_argument("--scenario-id", default="m7_sample_replay")
    parser.add_argument(
        "--synthetic-label",
        default="SYNTHETIC SEEDED DEMAND (M6/M7) recorded frames - not observed Kathmandu traffic",
    )
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    frames_path = resolve(args.frames)
    net_path = resolve(args.net)
    if not frames_path.is_file():
        print(f"frames file not found: {frames_path}", file=sys.stderr)
        return 2
    if not net_path.is_file():
        print(f"net file not found: {net_path}", file=sys.stderr)
        return 2
    offset = parse_net_summary(net_path)["net_offset_xy"]
    if offset is None:
        print(f"net file carries no netOffset: {net_path}", file=sys.stderr)
        return 2
    origin_e, origin_n = _bounds_centroid(frames_path, offset)

    def source_factory():
        with frames_path.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                yield {"type": "frame", **convert_m7_frame(json.loads(line), offset)}

    server = ProtocolServer(
        source_factory,
        host=args.host,
        port=args.port,
        origin_easting_m=origin_e,
        origin_northing_m=origin_n,
        net_offset_xy=offset,
        step_length_s=1.0,
        scenario_id=args.scenario_id,
        synthetic_label=args.synthetic_label,
        send_interval_s=args.interval_s,
    ).start()
    print(f"protocol v1 listening on {args.host}:{server.port} "
          f"(Ctrl-C to stop; frames={frames_path})", flush=True)
    try:
        while True:
            time.sleep(0.5)
            if server.last_error:
                print(f"server error: {server.last_error}", file=sys.stderr)
                server.last_error = None
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
