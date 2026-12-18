"""Audit a converted SUMO network and optionally smoke-test it (S5, finding A7).

Usage:
  python scripts/audit_sumo_net.py [--net PATH] [--osm PATH] [--metadata PATH]
      [--build-manifest PATH]
      [--boundary PATH] [--output-dir DIR] [--work-dir DIR]
      [--smoke-trips N ...] [--seed INT]

Writes <output-dir>/sumo_net_audit.json. With --smoke-trips it also runs SUMO on
N synthetic trips per value, each between random edges of the largest strongly
connected component. Run files go to <work-dir>/smoke_<N>/, outside the counted
data roots; only the report is kept. Exit codes: 0 done,
1 a smoke run did not complete, 2 an input is missing or does not belong to the
network being audited.

The report describes the network model. It holds no observed traffic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_revision() -> str | None:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return done.stdout.strip() or None


def boundary_report(net, signals: list[dict[str, Any]], boundary: Path, metadata: dict) -> dict:
    """Compare the extraction boundary with the pinned one and locate the net in it."""
    import numpy as np
    import shapely
    from pyproj import Transformer

    from traffic_twin.valley_boundary import METRIC_CRS, SOURCE_SHA256, load_pinned

    pinned, _ = load_pinned(boundary)
    transform = Transformer.from_crs("EPSG:4326", METRIC_CRS, always_xy=True).transform
    metric = shapely.transform(pinned, transform, interleaved=False)
    buffer = metadata["buffer"]
    buffered = metric.buffer(float(buffer["buffer_metres_used"]))
    if net.net_offset is None:
        raise ValueError("network has no netOffset, so it cannot be georeferenced")
    off_x, off_y = net.net_offset
    ids = sorted(net.junctions)
    xs = np.array([net.junctions[i].x - off_x for i in ids])
    ys = np.array([net.junctions[i].y - off_y for i in ids])
    in_core = shapely.contains_xy(metric, xs, ys)
    in_buffer = shapely.contains_xy(buffered, xs, ys)
    inside = {i for i, flag in zip(ids, in_core) if flag}
    for row in signals:
        row["inside_study_boundary"] = row["tl_id"] in inside
    return {
        "source_file_sha256_matches": metadata["boundary"]["sha256"] == SOURCE_SHA256,
        "pinned_area_km2": round(metric.area / 1e6, 6),
        "extraction_area_km2": buffer["core_polygon_area_km2_epsg32645"],
        "pinned_buffered_area_km2": round(buffered.area / 1e6, 6),
        "extraction_buffered_area_km2": buffer["buffered_polygon_area_km2_epsg32645"],
        "junctions_inside_boundary": int(in_core.sum()),
        "junctions_in_buffer_ring": int((in_buffer & ~in_core).sum()),
        "junctions_beyond_buffer": int((~in_buffer).sum()),
        "signals_inside_boundary": sum(r["inside_study_boundary"] for r in signals),
        "signal_intersections_inside_boundary": sum(
            r["inside_study_boundary"] and r["is_intersection"] for r in signals
        ),
    }


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.proj_env import isolate_proj_environment
    from traffic_twin.sumo.net_audit import audit_network, parse_sumo_net, read_osm_tags

    isolate_proj_environment()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--net", default="data/derived/valley_sumonet/valley.net.xml")
    parser.add_argument("--osm", default="data/derived/valley_network/pilot.policy.osm.xml")
    parser.add_argument(
        "--build-manifest",
        help="build_manifest.json of a net whose OSM XML was derived from the extraction",
    )
    parser.add_argument("--metadata", default="data/derived/valley_network/metadata.json")
    parser.add_argument("--boundary", default="configs/boundaries/kathmandu_valley_5mun.geojson")
    parser.add_argument("--output-dir", default="data/derived/s5_net_audit")
    parser.add_argument("--work-dir", default=".ktdt_cache/s5_net_audit")
    parser.add_argument("--smoke-trips", type=int, nargs="*", default=[])
    parser.add_argument("--smoke-end", type=float, default=5400.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--timeout", type=float, default=1800.0)
    args = parser.parse_args(argv)

    net_path, osm_path = _resolve(args.net), _resolve(args.osm)
    metadata_path, boundary = _resolve(args.metadata), _resolve(args.boundary)
    for path in (net_path, osm_path, metadata_path, boundary):
        if not path.is_file():
            print(f"input not found: {path}", file=sys.stderr)
            return 2
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    osm_sha = _sha256(osm_path)
    extraction_sha = metadata["provenance"]["artifacts"]["policy_osm_xml_sha256"]
    if args.build_manifest:
        built = json.loads(_resolve(args.build_manifest).read_text(encoding="utf-8"))
        lineage_ok = (
            built["source_osm_xml_sha256"] == extraction_sha
            and built["osm_v2_sha256"] == osm_sha
            and built["net_sha256"] == _sha256(net_path)
        )
    else:
        lineage_ok = osm_sha == extraction_sha
    if not lineage_ok:
        print(f"{osm_path} or {net_path} does not descend from {metadata_path}", file=sys.stderr)
        return 2

    net = parse_sumo_net(net_path)
    report = audit_network(net, read_osm_tags(osm_path))
    road = metadata["road_network"]
    counts = report["counts"]
    report = {
        "generator": "scripts/audit_sumo_net.py",
        "label": "derived network model; no observed traffic",
        "git_revision": _git_revision(),
        "inputs": {
            "net": {"path": _relative(net_path), "sha256": _sha256(net_path)},
            "osm_xml": {"path": _relative(osm_path), "sha256": osm_sha},
            "metadata": {"path": _relative(metadata_path), "sha256": _sha256(metadata_path)},
            "boundary": {"path": _relative(boundary), "sha256": _sha256(boundary)},
        },
        "reconciliation_with_graph": {
            "graph_nodes": road["node_count"],
            "net_real_junctions": counts["junctions_real"],
            "junction_difference": counts["junctions_real"] - road["node_count"],
            "graph_directed_edges": road["directed_edge_count"],
            "net_real_edges": counts["edges_real"],
            "edge_difference": counts["edges_real"] - road["directed_edge_count"],
            "graph_length_km": round(road["edge_length_km_sum_directed"], 3),
            "net_lane_trimmed_length_km": counts["real_edge_length_km"],
        },
        **report,
    }
    report["boundary"] = boundary_report(net, report["signals"]["signals"], boundary, metadata)

    output_dir = _resolve(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    ok = True
    if args.smoke_trips:
        from traffic_twin.sumo.net_smoke import run_smoke

        report["smoke_runs"] = []
        for n_trips in args.smoke_trips:
            result = run_smoke(
                net_path, net, _resolve(args.work_dir) / f"smoke_{n_trips}",
                n_trips=n_trips, seed=args.seed, end_s=args.smoke_end, timeout_s=args.timeout,
            )
            report["smoke_runs"].append(result)
            ok = ok and result["status"] == "COMPLETED"
            print(
                f"smoke {n_trips}: {result['status']} vehicles={result.get('vehicles')} "
                f"teleports={result.get('teleports')} wall={result['wall_seconds']}s"
            )

    report_path = output_dir / "sumo_net_audit.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    passenger, signals = report["connectivity"]["passenger"], report["signals"]
    print(f"report: {report_path}")
    print(
        f"junctions real={counts['junctions_real']} internal={counts['junctions_internal']}; "
        f"edges real={counts['edges_real']} internal={counts['edges_internal']}"
    )
    print(
        f"passenger: usable={passenger['share_of_all_edges']:.2%} of edges, "
        f"largest SCC={passenger['largest_scc']['share_of_usable_edges']:.2%} of usable"
    )
    print(
        f"signals: {signals['matched_by_id']}/{signals['osm_signal_nodes']} matched, "
        f"{signals['at_intersections']} at intersections, {signals['cluster_count']} clusters"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
