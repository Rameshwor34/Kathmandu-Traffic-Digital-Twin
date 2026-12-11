"""Export a SUMO net + recorded TraCI frames to the web-viewer scene JSON (M9).

Usage:
  python scripts/export_viewer_data.py [--net PATH] [--frames PATH]
      [--traci-manifest PATH] [--demand-manifest PATH]
      [--tripinfo PATH] [--out PATH]

Output (default ``viewer/data/sample_scene.json``) is a single compact JSON
document for ``viewer/index.html``:

  {
    "meta": {protocol, version, crs, origin_easting_m, origin_northing_m,
             net_offset_xy, synthetic_label, source_files, schema notes},
    "bounds_m": [min_e, min_n, max_e, max_n] relative to origin,
    "roads": [{"id","type","lanes","points":[[e_rel,n_rel],...]}, ...],
    "signals": [[e_rel,n_rel], ...],
    "vehicle_types": {"motorcycle": {"length_m": ...}, ...},
    "metrics": {completed vehicles, mean travel/waiting/time-loss, counts},
    "frames": [{"t": s, "v": [[id,type,e_rel,n_rel,speed,heading],...]}, ...]
  }

Coordinates: absolute EPSG:32645 = SUMO net coord - netOffset (M4 ADR);
the scene stores metres relative to the net-convBoundary centre (the
``origin_*`` in meta) so a renderer never sees large UTM values. Roads
exclude SUMO internal edges (ids starting with ``:``). Frames are the M7
v0 JSONL records, converted with the same netOffset rule. Nothing is
fabricated: metrics are copied from the supplied manifests/tripinfo.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

SCHEMA_NOTE = (
    "roads[].points and frames[].v entries are metre offsets from "
    "meta.origin_easting_m/origin_northing_m (EPSG:32645). "
    "frames[].v = [id, type_id, easting_rel_m, northing_rel_m, speed_mps, heading_deg]; "
    "heading_deg is SUMO clockwise-from-north (= Unity yaw / Three.js rotation.y "
    "with length along +Z and +Z = north)."
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_points(shape: str) -> list[tuple[float, float]]:
    values = [float(v) for v in (shape or "").replace(",", " ").split()]
    return [(values[i], values[i + 1]) for i in range(0, len(values) - 1, 2)]


def _net_geometry(net_path: Path) -> dict[str, Any]:
    root = ET.parse(net_path).getroot()
    location = root.find("location")
    offset_xy: list[float] | None = None
    boundary: list[float] | None = None
    if location is not None:
        raw_offset = location.get("netOffset") or ""
        parts = [float(v) for v in raw_offset.replace(",", " ").split()]
        if len(parts) == 2:
            offset_xy = parts
        parts = [float(v) for v in (location.get("convBoundary") or "").replace(",", " ").split()]
        if len(parts) == 4:
            boundary = parts
    if offset_xy is None:
        raise ValueError(f"net file carries no netOffset: {net_path}")
    if boundary is None:
        raise ValueError(f"net file carries no convBoundary: {net_path}")

    origin_e = (boundary[0] + boundary[2]) / 2.0 - offset_xy[0]
    origin_n = (boundary[1] + boundary[3]) / 2.0 - offset_xy[1]

    def rel(x: float, y: float) -> list[float]:
        # net coord -> EPSG:32645 (minus netOffset) -> relative to origin centre
        return [round(x - offset_xy[0] - origin_e, 2), round(y - offset_xy[1] - origin_n, 2)]

    roads: list[dict[str, Any]] = []
    signals: list[list[float]] = []
    for junction in root.iter("junction"):
        if junction.get("type") == "traffic_light" and junction.get("x") is not None:
            signals.append(rel(float(junction.get("x")), float(junction.get("y"))))
    for edge in root.iter("edge"):
        edge_id = edge.get("id") or ""
        if edge_id.startswith(":"):
            continue
        shape = edge.get("shape") or ""
        if not shape:
            lanes = list(edge.iter("lane"))
            shape = lanes[0].get("shape", "") if lanes else ""
        points = [rel(x, y) for x, y in _parse_points(shape)]
        if len(points) < 2:
            continue
        roads.append(
            {
                "id": edge_id,
                "type": edge.get("type") or "highway.unknown",
                "lanes": len(list(edge.iter("lane"))),
                "points": points,
            }
        )
    bounds = [boundary[0] - offset_xy[0] - origin_e, boundary[1] - offset_xy[1] - origin_n,
              boundary[2] - offset_xy[0] - origin_e, boundary[3] - offset_xy[1] - origin_n]
    return {
        "origin_easting_m": round(origin_e, 3),
        "origin_northing_m": round(origin_n, 3),
        "net_offset_xy": offset_xy,
        "bounds_m": [round(v, 2) for v in bounds],
        "roads": roads,
        "signals": signals,
    }


def _frames(frames_path: Path, offset_xy: list[float], origin_e: float, origin_n: float) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    with frames_path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            vehicles = []
            for v in record.get("vehicles", []):
                vehicles.append(
                    [
                        str(v["id"]),
                        str(v["type"]),
                        round(float(v["x"]) - offset_xy[0] - origin_e, 2),
                        round(float(v["y"]) - offset_xy[1] - origin_n, 2),
                        round(float(v["speed"]), 3),
                        round(float(v["angle"]), 2),
                    ]
                )
            out.append({"t": float(record["t"]), "v": vehicles})
    return out


def _tripinfo_metrics(tripinfo_path: Path | None) -> dict[str, Any] | None:
    if tripinfo_path is None or not tripinfo_path.is_file():
        return None
    trips = ET.parse(tripinfo_path).getroot().findall(".//tripinfo")
    if not trips:
        return {"vehicle_count": 0}

    def mean(key: str) -> float:
        vals = [float(t.get(key, 0.0)) for t in trips]
        return round(sum(vals) / len(vals), 3) if vals else 0.0

    return {
        "vehicle_count": len(trips),
        "mean_travel_time_s": mean("duration"),
        "mean_waiting_time_s": mean("waitingTime"),
        "mean_time_loss_s": mean("timeLoss"),
        "total_travel_time_s": round(sum(float(t.get("duration", 0.0)) for t in trips), 3),
    }


def build_scene(
    *,
    net_path: Path,
    frames_path: Path,
    traci_manifest_path: Path | None = None,
    demand_manifest_path: Path | None = None,
    tripinfo_path: Path | None = None,
    scenario_key: str = "sample",
) -> dict[str, Any]:
    """Build the viewer scene dict from net + frames (+ optional manifests)."""
    geometry = _net_geometry(net_path)
    offset_xy = geometry.pop("net_offset_xy")
    origin_e = geometry.pop("origin_easting_m")
    origin_n = geometry.pop("origin_northing_m")
    frames = _frames(frames_path, offset_xy, origin_e, origin_n)

    vehicle_types: dict[str, Any] = {}
    type_counts: dict[str, int] = {}
    if demand_manifest_path is not None and demand_manifest_path.is_file():
        demand = json.loads(demand_manifest_path.read_text(encoding="utf-8"))
        section = (demand.get(scenario_key) or {}).get("scenario_dict") or {}
        for vt in section.get("vehicle_types", []):
            vehicle_types[str(vt["id"])] = {
                "length_m": float(vt.get("length", 4.5)),
                "vclass": str(vt.get("vclass", "")),
            }
        type_counts = dict((section.get("counts") or {}).get("vclass_counts") or {})

    metrics: dict[str, Any] = {"type_counts_generated": type_counts}
    traci_entry: dict[str, Any] = {}
    if traci_manifest_path is not None and traci_manifest_path.is_file():
        traci = json.loads(traci_manifest_path.read_text(encoding="utf-8"))
        traci_entry = traci.get(scenario_key) or {}
        metrics["generated_vehicles"] = traci_entry.get("n_vehicles_generated")
        metrics["seed"] = traci_entry.get("seed")
        metrics["sim_end_s"] = traci_entry.get("sim_end_s")
        metrics["traci_wall_seconds"] = (traci_entry.get("traci") or {}).get("wall_seconds")
        metrics["traci_steps"] = (traci_entry.get("traci") or {}).get("steps")
        metrics["equivalent_to_batch"] = traci_entry.get("equivalent")
    tripinfo = _tripinfo_metrics(tripinfo_path)
    if tripinfo is not None:
        metrics["tripinfo"] = tripinfo
        metrics["completed_vehicles"] = tripinfo.get("vehicle_count")
    elif traci_entry:
        metrics["tripinfo"] = (traci_entry.get("traci") or {}).get("tripinfo_metrics")
        metrics["completed_vehicles"] = ((traci_entry.get("traci") or {}).get("arrived_count"))

    seen_types = {v[1] for frame in frames for v in frame["v"]}
    for type_id in sorted(seen_types):
        vehicle_types.setdefault(type_id, {"length_m": 4.5, "vclass": ""})

    source_files = {}
    for label, path in (
        ("net", net_path),
        ("frames", frames_path),
        ("traci_manifest", traci_manifest_path),
        ("demand_manifest", demand_manifest_path),
        ("tripinfo", tripinfo_path),
    ):
        if path is not None:
            source_files[label] = {"path": str(path), "bytes": path.stat().st_size,
                                   "sha256": _sha256(path)}

    return {
        "meta": {
            "protocol": "traffic-twin-viewer-scene",
            "version": 1,
            "crs": "EPSG:32645",
            "origin_easting_m": origin_e,
            "origin_northing_m": origin_n,
            "net_offset_xy": offset_xy,
            "synthetic_label": (
                "SYNTHETIC SEEDED DEMAND (M6/M7, seed 42) - not observed Kathmandu traffic; "
                "signal timings are netconvert placeholders"
            ),
            "scenario_id": traci_entry.get("scenario_id", "m7_sample_traci"),
            "schema": SCHEMA_NOTE,
            "source_files": source_files,
        },
        "bounds_m": geometry["bounds_m"],
        "roads": geometry["roads"],
        "signals": geometry["signals"],
        "vehicle_types": vehicle_types,
        "metrics": metrics,
        "frames": frames,
    }


def export_viewer_data(
    *,
    net_path: Path,
    frames_path: Path,
    out_path: Path,
    traci_manifest_path: Path | None = None,
    demand_manifest_path: Path | None = None,
    tripinfo_path: Path | None = None,
    scenario_key: str = "sample",
) -> dict[str, Any]:
    scene = build_scene(
        net_path=net_path,
        frames_path=frames_path,
        traci_manifest_path=traci_manifest_path,
        demand_manifest_path=demand_manifest_path,
        tripinfo_path=tripinfo_path,
        scenario_key=scenario_key,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(scene, separators=(",", ":")) + "\n", encoding="utf-8")
    return scene


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--frames", default="data/generated/sumo/traci_m7/sample/traci/frames.jsonl")
    parser.add_argument("--traci-manifest", default="data/generated/sumo/traci_m7/traci_manifest.json")
    parser.add_argument("--demand-manifest", default="data/generated/sumo/demand_m6/demand_manifest.json")
    parser.add_argument("--tripinfo", default="data/generated/sumo/traci_m7/sample/traci/tripinfo.xml")
    parser.add_argument("--out", default="viewer/data/sample_scene.json")
    parser.add_argument("--scenario-key", default="sample")
    args = parser.parse_args(argv)

    def resolve(value: str | None) -> Path | None:
        if value is None:
            return None
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    net_path, frames_path = resolve(args.net), resolve(args.frames)
    assert net_path is not None and frames_path is not None
    for label, path in (("net", net_path), ("frames", frames_path)):
        if not path.is_file():
            print(f"{label} file not found: {path}", file=sys.stderr)
            return 2
    out_path = resolve(args.out)
    assert out_path is not None
    scene = export_viewer_data(
        net_path=net_path,
        frames_path=frames_path,
        out_path=out_path,
        traci_manifest_path=resolve(args.traci_manifest),
        demand_manifest_path=resolve(args.demand_manifest),
        tripinfo_path=resolve(args.tripinfo),
        scenario_key=args.scenario_key,
    )
    metrics = scene["metrics"]
    print(
        f"viewer scene: roads={len(scene['roads'])} signals={len(scene['signals'])} "
        f"frames={len(scene['frames'])} types={sorted(scene['vehicle_types'])} "
        f"completed={metrics.get('completed_vehicles')} out={out_path} "
        f"bytes={out_path.stat().st_size}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
