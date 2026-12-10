"""M4 sample-district SUMO conversion via netconvert (left-hand).

Usage:
  python scripts/convert_sample_sumo.py [--osm-xml PATH]
      [--center-lon 85.3038438] [--center-lat 27.708997] [--half-deg 0.004]
      [--output-dir data/generated/sumo/sample_m4]

Clips the real pilot policy OSM XML to a small bbox around a signalised
junction, converts with netconvert --lefthand --proj.utm, and also builds
a right-hand control conversion so the structural difference is measured,
not asserted. Writes conversion_manifest.json (git-ignored output dir).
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


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.sumo.netconvert import (
        NetconvertError,
        clip_osm_xml,
        find_netconvert,
        parse_net_summary,
        run_netconvert,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--osm-xml",
        default="data/generated/osm/kmc_pilot_m2u2_20261210/pilot.policy.osm.xml",
    )
    parser.add_argument("--center-lon", type=float, default=85.3038438)
    parser.add_argument("--center-lat", type=float, default=27.708997)
    parser.add_argument("--half-deg", type=float, default=0.004)
    parser.add_argument("--output-dir", default="data/generated/sumo/sample_m4")
    args = parser.parse_args(argv)

    osm_path = Path(args.osm_xml)
    if not osm_path.is_absolute():
        osm_path = ROOT / osm_path
    executable = find_netconvert()
    if executable is None:
        print("netconvert not found; install eclipse-sumo into .venv (see docs/DECISIONS.md)", file=sys.stderr)
        return 2
    if not osm_path.is_file():
        print(f"osm xml not found: {osm_path}", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    bbox = (
        args.center_lon - args.half_deg,
        args.center_lat - args.half_deg,
        args.center_lon + args.half_deg,
        args.center_lat + args.half_deg,
    )
    clip_path = output_dir / "sample.osm.xml"
    clip_counts = clip_osm_xml(osm_path, clip_path, bbox=bbox)

    left_net = output_dir / "sample.lefthand.net.xml"
    right_net = output_dir / "sample.righthand.net.xml"
    try:
        left_run = run_netconvert(clip_path, left_net, lefthand=True)
        right_run = run_netconvert(clip_path, right_net, lefthand=False)
    except NetconvertError as exc:
        print(f"netconvert failed: {exc}", file=sys.stderr)
        return 1

    manifest = {
        "netconvert": str(executable),
        "source_osm_xml": str(osm_path),
        "bbox_minlon_minlat_maxlon_maxlat": list(bbox),
        "center_lon_lat": [args.center_lon, args.center_lat],
        "clip": clip_counts,
        "lefthand": {**parse_net_summary(left_net), "command": left_run["command"]},
        "righthand_control": {**parse_net_summary(right_net), "command": right_run["command"]},
        "structural_diff": {
            "connections_delta_left_minus_right": (
                parse_net_summary(left_net)["connections"] - parse_net_summary(right_net)["connections"]
            ),
            "note": "Left-hand conversion mirrors lane side/connections vs control; "
                    "counts may match while connection lane mapping differs per-junction.",
        },
    }
    manifest_path = output_dir / "conversion_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"netconvert: {executable}")
    print(f"clip: nodes={clip_counts['nodes_written']} ways={clip_counts['ways_written']}")
    print(f"lefthand: junctions={manifest['lefthand']['junctions']} edges={manifest['lefthand']['edges']} "
          f"connections={manifest['lefthand']['connections']} tl_logics={manifest['lefthand']['tl_logics']} "
          f"net_offset={manifest['lefthand']['net_offset_xy']} proj={manifest['lefthand']['proj_parameter']}")
    print(f"righthand_control: junctions={manifest['righthand_control']['junctions']} "
          f"edges={manifest['righthand_control']['edges']} connections={manifest['righthand_control']['connections']}")
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
