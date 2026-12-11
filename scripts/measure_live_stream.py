"""Measure LIVE TraCI -> Protocol v1 streaming (unpaced, M9).

Usage:
  python scripts/measure_live_stream.py [--net PATH] [--output-dir DIR]
      [--vehicles N] [--seed INT] [--end SECONDS] [--stride STEPS]
      [--auth-token TOKEN]

Generates the M6 seeded scenario on the sample net, serves it from a LIVE
TraCI run (no recording file: SUMO steps under TraCI, frames convert and
stream as produced), and consumes it with the ReferenceClient — verifying
HELLO, monotonic seq, mid-stream PING/PONG and RESYNC/SNAPSHOT, and
measuring unpaced streaming throughput (frames/s from HELLO_ACK to BYE,
plus total wall including SUMO load/stepping). Writes live_manifest.json
under the output dir (git-ignored). Demand is SYNTHETIC throughout.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _payload_bytes(message: dict) -> int:
    return len(json.dumps(message, separators=(",", ":"), sort_keys=True).encode("utf-8"))


def _net_centre_epsg(net_path: Path, offset: list[float]) -> tuple[float, float]:
    root = ET.parse(net_path).getroot()
    location = root.find("location")
    boundary = ((location.get("convBoundary") or "") if location is not None else "")
    parts = [float(v) for v in boundary.replace(",", " ").split()]
    if len(parts) == 4:
        centre_x = (parts[0] + parts[2]) / 2.0 - offset[0]
        centre_y = (parts[1] + parts[3]) / 2.0 - offset[1]
        return centre_x, centre_y
    return 0.0, 0.0


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.protocol.client import ReferenceClient
    from traffic_twin.protocol.live_source import live_source_factory
    from traffic_twin.protocol.server import ProtocolServer
    from traffic_twin.sumo.demand import write_routes
    from traffic_twin.sumo.demand_scenarios import generate_scenario
    from traffic_twin.sumo.netconvert import parse_net_summary
    from traffic_twin.sumo.smoke import SmokeError, find_sumo_executable

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--output-dir", default="data/generated/sumo/protocol_m8")
    parser.add_argument("--vehicles", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=float, default=600.0)
    parser.add_argument("--stride", type=int, default=5)
    parser.add_argument("--auth-token", default=None,
                        help="if set, the server requires this token in HELLO")
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    try:
        executable = find_sumo_executable()
    except SmokeError as exc:
        print(f"sumo not found: {exc}", file=sys.stderr)
        return 2

    net_path = resolve(args.net)
    output_dir = resolve(args.output_dir)
    live_dir = output_dir / "live"
    live_dir.mkdir(parents=True, exist_ok=True)

    offset = parse_net_summary(net_path)["net_offset_xy"]
    if offset is None:
        print(f"net file carries no netOffset: {net_path}", file=sys.stderr)
        return 2
    origin_e, origin_n = _net_centre_epsg(net_path, offset)

    scenario = generate_scenario(
        net_path, n_vehicles=args.vehicles, seed=args.seed,
        begin=0.0, end=args.end, scenario_id="m9_live_measure",
    )
    routes_path = live_dir / "demand.rou.xml"
    write_routes(scenario, routes_path, overwrite=True)

    stats: dict = {}
    factory = live_source_factory(
        sumo_executable=executable,
        network_path=net_path,
        routes_path=routes_path,
        net_offset_xy=offset,
        tripinfo_path=live_dir / "tripinfo.xml",
        begin=0.0,
        end=args.end,
        step_length=1.0,
        seed=args.seed,
        frame_stride_steps=args.stride,
        stats=stats,
    )
    server = ProtocolServer(
        factory,
        origin_easting_m=origin_e,
        origin_northing_m=origin_n,
        net_offset_xy=offset,
        step_length_s=1.0,
        scenario_id="m9_live_measure",
        synthetic_label="SYNTHETIC SEEDED DEMAND (M6) streamed LIVE via TraCI (M9) - not observed traffic",
        send_interval_s=0.0,
        auth_token=args.auth_token,
    ).start()

    frames_seen = 0
    seqs: list[int] = []
    payload_total = 0
    ping_ok = snapshot_ok = False
    ok = True
    notes: list[str] = []
    try:
        with ReferenceClient("127.0.0.1", server.port, timeout_s=120.0) as client:
            ack = client.hello(auth_token=args.auth_token)
            if ack.get("crs") != "EPSG:32645":
                ok = False
                notes.append(f"unexpected HELLO_ACK crs: {ack.get('crs')}")
            stream_started = time.perf_counter()
            last_seq = -1
            while True:
                message = client.next_message()
                if message["type"] == "bye":
                    break
                if message["type"] != "frame":
                    notes.append(f"unexpected message type: {message['type']}")
                    continue
                frames_seen += 1
                seqs.append(message["seq"])
                last_seq = message["seq"]
                payload_total += _payload_bytes(message)
                if frames_seen == 10 and not ping_ok:
                    pong = client.ping("live-1")
                    ping_ok = pong.get("nonce") == "live-1"
                elif frames_seen == 20 and not snapshot_ok:
                    snap = client.request_snapshot()
                    snapshot_ok = (
                        snap.get("snapshot_of_seq", -1) >= last_seq
                        and isinstance(snap.get("vehicles"), list)
                    )
            stream_wall = time.perf_counter() - stream_started
            client.bye()
    finally:
        server.stop()

    if seqs != sorted(seqs) or len(seqs) != len(set(seqs)):
        ok = False
        notes.append("seq not strictly increasing")
    if frames_seen == 0 or stats.get("frames_written") != frames_seen:
        ok = False
        notes.append(f"frame count mismatch: client {frames_seen} vs traci stats {stats.get('frames_written')}")
    if stats.get("arrived_count") != 59 and args.vehicles == 60:
        notes.append(f"arrived_count={stats.get('arrived_count')} (M6 batch completed=59 for identical scenario)")

    entry = {
        "label": "LIVE TraCI -> protocol stream (unpaced) - SYNTHETIC demand, not observed traffic",
        "net_path": str(net_path),
        "net_offset_xy": offset,
        "origin_easting_m": origin_e,
        "origin_northing_m": origin_n,
        "auth_token_configured": args.auth_token is not None,
        "frames_received": frames_seen,
        "seq_first": seqs[0] if seqs else None,
        "seq_last": seqs[-1] if seqs else None,
        "ping_pong_ok": ping_ok,
        "resync_snapshot_ok": snapshot_ok,
        "stream_wall_seconds": round(stream_wall, 3),
        "stream_frames_per_second": round(frames_seen / stream_wall, 2) if stream_wall > 0 else None,
        "payload_bytes_frames": payload_total,
        "wire_bytes_frames_est": payload_total + 4 * frames_seen,
        "traci_stats": {
            "wall_seconds_incl_load": stats.get("wall_seconds"),
            "steps": stats.get("steps"),
            "steps_per_second": stats.get("steps_per_second"),
            "arrived_count": stats.get("arrived_count"),
            "returncode": stats.get("returncode"),
            "peak_working_set_bytes": stats.get("peak_working_set_bytes"),
        },
        "notes": notes,
        "server_last_error": server.last_error,
    }
    manifest_path = output_dir / "live_manifest.json"
    manifest_path.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
    print(f"live: ok={ok and ping_ok and snapshot_ok} frames={frames_seen} "
          f"stream_wall={entry['stream_wall_seconds']}s "
          f"fps={entry['stream_frames_per_second']} payload={payload_total}B "
          f"ping={ping_ok} snapshot={snapshot_ok}")
    print(f"traci stats: {entry['traci_stats']}")
    print(f"manifest: {manifest_path}")
    return 0 if (ok and ping_ok and snapshot_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
