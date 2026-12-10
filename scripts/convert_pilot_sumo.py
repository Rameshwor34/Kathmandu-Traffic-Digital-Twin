"""Convert the full pilot policy OSM XML to a SUMO network via netconvert (M4).

Usage:
  python scripts/convert_pilot_sumo.py [--osm-xml PATH] [--output-dir DIR]

Left-hand traffic (--lefthand) + --proj.utm, matching the sample conversion.
Writes <output-dir>/kmc_pilot.net.xml and conversion_manifest.json.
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
        find_netconvert,
        parse_net_summary,
        run_netconvert,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--osm-xml",
        default="data/generated/osm/kmc_pilot_m2u2_20261210/pilot.policy.osm.xml",
    )
    parser.add_argument("--output-dir", default="data/generated/sumo/kmc_pilot_m4")
    args = parser.parse_args(argv)

    osm_path = Path(args.osm_xml)
    if not osm_path.is_absolute():
        osm_path = ROOT / osm_path
    executable = find_netconvert()
    if executable is None:
        print("netconvert not found; install eclipse-sumo into .venv", file=sys.stderr)
        return 2
    if not osm_path.is_file():
        print(f"osm xml not found: {osm_path}", file=sys.stderr)
        return 2

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    net_path = output_dir / "kmc_pilot.net.xml"
    try:
        run = run_netconvert(osm_path, net_path, lefthand=True)
    except NetconvertError as exc:
        print(f"netconvert failed: {exc}", file=sys.stderr)
        return 1

    summary = parse_net_summary(net_path)
    manifest = {
        "netconvert": str(executable),
        "source_osm_xml": str(osm_path),
        "command": run["command"],
        "lefthand": True,
        "net_xml": str(net_path),
        "size_bytes": net_path.stat().st_size,
        **summary,
    }
    manifest_path = output_dir / "conversion_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"netconvert: {executable}")
    print(f"junctions={summary['junctions']} edges={summary['edges']} "
          f"connections={summary['connections']} tl_logics={summary['tl_logics']} "
          f"lefthand={summary['lefthand']} net_offset={summary['net_offset_xy']}")
    print(f"size_bytes={manifest['size_bytes']} manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
