"""M7 TraCI stepped run with recorded frames + batch equivalence check.

Usage:
  python scripts/run_traci_frames.py [--net PATH] [--output-dir DIR]
      [--vehicles N] [--seed INT] [--end SECONDS] [--stride STEPS]
      [--full-pilot] [--full-pilot-vehicles N] [--full-pilot-stride STEPS]

For each net: regenerates the M6 seeded synthetic scenario (same params as
scripts/run_demand_scenario.py), runs it BATCH (written .sumocfg, timed)
and STEPPED via TraCI (frames JSONL recorded), then compares tripinfo
metrics. A stepped/batch mismatch is reported in the manifest and fails
the exit code. Demand is SYNTHETIC and uncalibrated throughout; frames are
SUMO-reported vehicle states in raw net coordinates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sumo_version(executable: Path) -> str:
    completed = subprocess.run(
        [str(executable), "--version"], capture_output=True, text=True, timeout=60,
        check=False,
    )
    first = (completed.stdout or completed.stderr).strip().splitlines()
    return first[0] if first else "unknown"


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.sumo.demand import write_routes
    from traffic_twin.sumo.demand_scenarios import DemandScenarioError, generate_scenario
    from traffic_twin.sumo.runner import ingest_tripinfo
    from traffic_twin.sumo.simulation_config import SimulationConfig
    from traffic_twin.sumo.smoke import SmokeError, find_sumo_executable, run_sumo_timed
    from traffic_twin.sumo.traci_runner import (
        TraciRunnerError,
        run_traci_scenario,
        traci_available,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--output-dir", default="data/generated/sumo/traci_m7")
    parser.add_argument("--vehicles", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=float, default=600.0)
    parser.add_argument("--stride", type=int, default=5)
    parser.add_argument("--batch-timeout", type=float, default=300.0)
    parser.add_argument("--full-pilot", action="store_true")
    parser.add_argument("--full-pilot-net", default="data/generated/sumo/kmc_pilot_m4/kmc_pilot.net.xml")
    parser.add_argument("--full-pilot-vehicles", type=int, default=300)
    parser.add_argument("--full-pilot-stride", type=int, default=10)
    parser.add_argument("--full-pilot-end", type=float, default=600.0)
    parser.add_argument("--full-pilot-timeout", type=float, default=1200.0)
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    try:
        executable = find_sumo_executable()
    except SmokeError as exc:
        print(f"sumo not found: {exc}", file=sys.stderr)
        return 2
    if not traci_available():
        print("traci not importable; reinstall eclipse-sumo into .venv", file=sys.stderr)
        return 2

    output_dir = resolve(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    def run_one(
        label: str,
        net_path: Path,
        *,
        n_vehicles: int,
        end_s: float,
        stride: int,
        batch_timeout_s: float,
        scenario_id: str,
    ) -> tuple[dict, bool]:
        run_dir = output_dir / label
        run_dir.mkdir(parents=True, exist_ok=True)
        scenario = generate_scenario(
            net_path, n_vehicles=n_vehicles, seed=args.seed,
            begin=0.0, end=end_s, scenario_id=scenario_id,
        )
        routes_path = run_dir / "demand.rou.xml"
        write_routes(scenario, routes_path, overwrite=True)

        config = SimulationConfig(
            network_path=str(net_path),
            routes_path=str(routes_path),
            begin=0.0,
            end=end_s,
            step_length=1.0,
            seed=args.seed,
            scenario_id=scenario_id,
            outputs={"tripinfo-output": "tripinfo.xml"},
            provenance={"demand": "SYNTHETIC seeded scenario (M6/M7), not observed traffic"},
        )
        config_path = run_dir / "batch.sumocfg"
        config.write_config(config_path, overwrite=True)
        batch_timed = run_sumo_timed(
            [str(executable), "-c", str(config_path)],
            cwd=run_dir,
            timeout_s=batch_timeout_s,
        )
        batch_ok = batch_timed["returncode"] == 0 and not batch_timed["timed_out"]
        batch_metrics = None
        if batch_ok:
            try:
                batch_metrics = ingest_tripinfo(run_dir / "tripinfo.xml")
            except Exception as exc:
                batch_ok = False
                batch_timed["ingest_note"] = str(exc)

        traci_result = run_traci_scenario(
            sumo_executable=executable,
            network_path=net_path,
            routes_path=routes_path,
            frames_path=run_dir / "traci" / "frames.jsonl",
            tripinfo_path=run_dir / "traci" / "tripinfo.xml",
            begin=0.0,
            end=end_s,
            step_length=1.0,
            seed=args.seed,
            frame_stride_steps=stride,
        )
        traci_ok = traci_result["returncode"] == 0
        traci_metrics = None
        if traci_ok:
            try:
                traci_metrics = ingest_tripinfo(run_dir / "traci" / "tripinfo.xml")
            except Exception as exc:
                traci_ok = False
                traci_result["ingest_note"] = str(exc)

        comparison = None
        equivalent = False
        if batch_metrics is not None and traci_metrics is not None:
            comparison = {
                "vehicle_count_batch": batch_metrics["vehicle_count"],
                "vehicle_count_traci": traci_metrics["vehicle_count"],
                "vehicle_count_delta": traci_metrics["vehicle_count"] - batch_metrics["vehicle_count"],
                "mean_travel_time_batch": batch_metrics["mean_travel_time"],
                "mean_travel_time_traci": traci_metrics["mean_travel_time"],
                "mean_travel_time_delta": round(
                    traci_metrics["mean_travel_time"] - batch_metrics["mean_travel_time"], 6
                ),
            }
            equivalent = comparison["vehicle_count_delta"] == 0 and abs(
                comparison["mean_travel_time_delta"]
            ) <= 0.001

        entry = {
            "label": "SYNTHETIC SEEDED DEMAND (M6/M7) via TraCI - not observed Kathmandu traffic",
            "net_path": str(net_path),
            "net_sha256": _sha256(net_path),
            "net_bytes": net_path.stat().st_size,
            "scenario_id": scenario_id,
            "seed": args.seed,
            "n_vehicles_generated": n_vehicles,
            "sim_end_s": end_s,
            "frame_stride_steps": stride,
            "batch": {
                "status": "COMPLETED" if batch_ok else "FAILED",
                "returncode": batch_timed["returncode"],
                "wall_seconds": batch_timed["wall_seconds"],
                "peak_working_set_bytes": batch_timed["peak_working_set_bytes"],
                "tripinfo_metrics": batch_metrics,
            },
            "traci": {
                "status": "COMPLETED" if traci_ok else "FAILED",
                "returncode": traci_result["returncode"],
                "wall_seconds": traci_result["wall_seconds"],
                "steps": traci_result["steps"],
                "steps_per_second": traci_result["steps_per_second"],
                "peak_working_set_bytes": traci_result["peak_working_set_bytes"],
                "frames_written": traci_result["frames_written"],
                "frames_bytes": traci_result["frames_bytes"],
                "arrived_count": traci_result["arrived_count"],
                "tripinfo_metrics": traci_metrics,
            },
            "batch_traci_equivalence": comparison,
            "equivalent": equivalent,
            "frame_schema": "JSONL v0: {protocol: traffic-twin-frame, version: 0, t, vehicles[{id,type,edge,lane,x,y,speed,angle}]}; x/y raw SUMO net coords (EPSG:32645 = net coord - netOffset)",
        }
        return entry, batch_ok and traci_ok and equivalent

    net_path = resolve(args.net)
    if not net_path.is_file():
        print(f"net file not found: {net_path}", file=sys.stderr)
        return 2
    try:
        sample_entry, ok = run_one(
            "sample", net_path,
            n_vehicles=args.vehicles, end_s=args.end, stride=args.stride,
            batch_timeout_s=args.batch_timeout, scenario_id="m7_sample_traci",
        )
    except (DemandScenarioError, TraciRunnerError) as exc:
        print(f"sample run failed: {exc}", file=sys.stderr)
        return 1

    manifest: dict = {
        "sumo_executable": str(executable),
        "sumo_version": _sumo_version(executable),
        "sample": sample_entry,
    }
    all_ok = ok

    if args.full_pilot:
        pilot_net = resolve(args.full_pilot_net)
        if not pilot_net.is_file():
            print(f"full pilot net not found: {pilot_net}", file=sys.stderr)
            return 2
        try:
            pilot_entry, pilot_ok = run_one(
                "full_pilot", pilot_net,
                n_vehicles=args.full_pilot_vehicles, end_s=args.full_pilot_end,
                stride=args.full_pilot_stride,
                batch_timeout_s=args.full_pilot_timeout,
                scenario_id="m7_full_pilot_traci",
            )
        except (DemandScenarioError, TraciRunnerError) as exc:
            print(f"full-pilot run failed: {exc}", file=sys.stderr)
            return 1
        manifest["full_pilot"] = pilot_entry
        all_ok = all_ok and pilot_ok

    manifest_path = output_dir / "traci_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    for label in ("sample", "full_pilot"):
        if label in manifest:
            entry = manifest[label]
            traci = entry["traci"]
            print(f"{label}: equivalent={entry['equivalent']} "
                  f"comparison={entry['batch_traci_equivalence']}")
            print(f"{label} traci: wall={traci['wall_seconds']}s "
                  f"steps={traci['steps']} ({traci['steps_per_second']}/s) "
                  f"frames={traci['frames_written']} ({traci['frames_bytes']} B) "
                  f"peak_working_set_bytes={traci['peak_working_set_bytes']}")
    print(f"manifest: {manifest_path}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
