"""Generate cross-language protocol golden fixtures (directive §8.7, M10).

Writes deterministic binary fixtures + JSON expectations under
tests/fixtures/protocol_v1/:
  - hello.bin / hello.json          (HELLO with auth token, v1)
  - frame.bin / frame.json          (FRAME, 2 vehicles, EPSG:32645 coords)
  - snapshot.bin / snapshot.json    (SNAPSHOT referencing frame)
  - ping.bin / ping.json            (PING)
Each .bin is exactly codec.encode_message(...) output (4-byte LE length +
compact sorted JSON). Expectations JSON = the decoded message dict.

Consumers: Python tests (tests/test_protocol/test_goldens.py), the pure-C#
KtdtProtocol `dotnet test` suite, and later Unity EditMode tests — all must
decode the same bytes to the same messages.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

OUT_DIR = ROOT / "tests" / "fixtures" / "protocol_v1"

VEHICLES = [
    {"id": "veh_0001", "type_id": "motorcycle", "edge": "e1", "lane": 0,
     "easting_m": 332500.125, "northing_m": 3066100.5, "speed_mps": 8.25, "heading_deg": 90.0},
    {"id": "veh_0002", "type_id": "passenger_car", "edge": "e2", "lane": 1,
     "easting_m": 332600.0, "northing_m": 3066200.25, "speed_mps": 0.0, "heading_deg": 180.0},
]


def golden_messages() -> dict[str, dict]:
    from traffic_twin.protocol.messages import (
        make_frame, make_hello, make_ping, make_snapshot,
    )

    return {
        "hello": make_hello(client="traffic-twin-golden", auth_token="golden-token"),
        "frame": make_frame(seq=7, t_sim_s=42.5, vehicles=VEHICLES),
        "snapshot": make_snapshot(seq=8, snapshot_of_seq=7, t_sim_s=42.5, vehicles=VEHICLES),
        "ping": make_ping("golden-1"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    args = parser.parse_args(argv)
    from traffic_twin.protocol.codec import encode_message
    from traffic_twin.protocol.messages import validate_message

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, message in sorted(golden_messages().items()):
        validate_message(message)
        (out_dir / f"{name}.bin").write_bytes(encode_message(message))
        (out_dir / f"{name}.json").write_text(
            json.dumps(message, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"golden {name}: {(out_dir / f'{name}.bin').stat().st_size} B")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
