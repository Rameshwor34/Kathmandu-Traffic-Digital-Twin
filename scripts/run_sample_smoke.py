"""M5 headless SUMO smoke run on the sample net (synthetic demand).

Usage:
  python scripts/run_sample_smoke.py [--net PATH] [--output-dir DIR]
      [--vehicles N] [--end SECONDS] [--timeout SECONDS]
      [--full-pilot] [--full-pilot-net PATH] [--full-pilot-timeout SECONDS]

Builds a minimal SYNTHETIC route (connected edge path, a few vehicles),
runs the real SUMO binary headless via a written .sumocfg, and measures
wall time + peak working-set memory (polled via psapi on Windows). Writes
smoke_manifest.json under the output dir (git-ignored generated dir).
With --full-pilot, additionally load-runs the full pilot net with an empty
route file for load time/memory measurement.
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
    from traffic_twin.sumo.runner import ingest_tripinfo
    from traffic_twin.sumo.simulation_config import SimulationConfig
    from traffic_twin.sumo.smoke import (
        SmokeError,
        build_routes_xml,
        find_edge_path,
        find_sumo_executable,
        run_sumo_timed,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--output-dir", default="data/generated/sumo/smoke_m5")
    parser.add_argument("--vehicles", type=int, default=5)
    parser.add_argument("--end", type=float, default=180.0)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--full-pilot", action="store_true")
    parser.add_argument("--full-pilot-net", default="data/generated/sumo/kmc_pilot_m4/kmc_pilot.net.xml")
    parser.add_argument("--full-pilot-timeout", type=float, default=900.0)
    parser.add_argument("--full-pilot-end", type=float, default=10.0)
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
    if not net_path.is_file():
        print(f"net file not found: {net_path}", file=sys.stderr)
        return 2

    output_dir = resolve(args.output_dir)
    run_dir = output_dir / "sample"
    run_dir.mkdir(parents=True, exist_ok=True)

    try:
        edge_path = find_edge_path(net_path, path_length=3)
    except SmokeError as exc:
        print(f"edge path failed: {exc}", file=sys.stderr)
        return 1

    routes_path = run_dir / "smoke.rou.xml"
    routes_path.write_text(
        build_routes_xml(edge_path, n_vehicles=args.vehicles), encoding="utf-8"
    )
    config = SimulationConfig(
        network_path=str(net_path),
        routes_path=str(routes_path),
        begin=0.0,
        end=args.end,
        step_length=1.0,
        seed=42,
        scenario_id="m5_sample_smoke",
        outputs={"tripinfo-output": "tripinfo.xml"},
        provenance={"demand": "SYNTHETIC smoke demand, not observed traffic"},
    )
    config_path = run_dir / "smoke.sumocfg"
    config.write_config(config_path, overwrite=True)

    timed = run_sumo_timed(
        [str(executable), "-c", str(config_path)], cwd=run_dir, timeout_s=args.timeout
    )
    completed = timed["returncode"] == 0 and not timed["timed_out"]
    metrics = None
    if completed:
        try:
            metrics = ingest_tripinfo(run_dir / "tripinfo.xml")
        except Exception as exc:  # RunnerError on empty/malformed tripinfo
            print(f"tripinfo ingest failed: {exc}", file=sys.stderr)
            completed = False

    manifest: dict = {
        "label": "SYNTHETIC SMOKE DEMAND - not observed Kathmandu traffic",
        "sumo_executable": str(executable),
        "sumo_version": _sumo_version(executable),
        "net_path": str(net_path),
        "net_sha256": _sha256(net_path),
        "net_bytes": net_path.stat().st_size,
        "edge_path": edge_path,
        "n_vehicles_synthetic": args.vehicles,
        "sim_end_s": args.end,
        "config_fingerprint": config.fingerprint(),
        "status": "COMPLETED" if completed else ("TIMED_OUT" if timed["timed_out"] else "FAILED"),
        "returncode": timed["returncode"],
        "wall_seconds": timed["wall_seconds"],
        "peak_working_set_bytes": timed["peak_working_set_bytes"],
        "memory_method": "peak polled Windows working set (psapi GetProcessMemoryInfo, 50 ms poll); None = unavailable on this platform",
        "tripinfo_metrics": metrics,
        "stdout_tail": timed["stdout_tail"],
        "stderr_tail": timed["stderr_tail"],
    }

    if args.full_pilot:
        pilot_net = resolve(args.full_pilot_net)
        if not pilot_net.is_file():
            print(f"full pilot net not found: {pilot_net}", file=sys.stderr)
            return 2
        pilot_dir = output_dir / "full_pilot_load"
        pilot_dir.mkdir(parents=True, exist_ok=True)
        empty_routes = pilot_dir / "empty.rou.xml"
        empty_routes.write_text(
            '<routes><vType id="smoke_car" accel="2.5" decel="4.5" sigma="0.0" '
            'length="4.5" minGap="2.5" maxSpeed="13.9"/></routes>\n',
            encoding="utf-8",
        )
        pilot_config = SimulationConfig(
            network_path=str(pilot_net),
            routes_path=str(empty_routes),
            begin=0.0,
            end=args.full_pilot_end,
            step_length=1.0,
            seed=42,
            scenario_id="m5_full_pilot_load",
            outputs={"tripinfo-output": "tripinfo.xml"},
            provenance={"demand": "none (load-only run)"},
        )
        pilot_cfg_path = pilot_dir / "load.sumocfg"
        pilot_config.write_config(pilot_cfg_path, overwrite=True)
        pilot_timed = run_sumo_timed(
            [str(executable), "-c", str(pilot_cfg_path)],
            cwd=pilot_dir,
            timeout_s=args.full_pilot_timeout,
        )
        pilot_completed = pilot_timed["returncode"] == 0 and not pilot_timed["timed_out"]
        manifest["full_pilot_load"] = {
            "status": "COMPLETED" if pilot_completed else (
                "TIMED_OUT" if pilot_timed["timed_out"] else "FAILED"
            ),
            "net_path": str(pilot_net),
            "net_sha256": _sha256(pilot_net),
            "net_bytes": pilot_net.stat().st_size,
            "sim_end_s": args.full_pilot_end,
            "vehicles": 0,
            "config_fingerprint": pilot_config.fingerprint(),
            "returncode": pilot_timed["returncode"],
            "wall_seconds": pilot_timed["wall_seconds"],
            "peak_working_set_bytes": pilot_timed["peak_working_set_bytes"],
            "stderr_tail": pilot_timed["stderr_tail"][-500:],
        }
        if not pilot_completed:
            completed = False

    manifest_path = output_dir / "smoke_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"sumo: {manifest['sumo_version']} ({executable})")
    print(f"edge_path: {' -> '.join(edge_path)} vehicles={args.vehicles} (synthetic)")
    print(f"status: {manifest['status']} wall={manifest['wall_seconds']}s "
          f"peak_working_set_bytes={manifest['peak_working_set_bytes']}")
    if metrics:
        print(f"tripinfo: {metrics}")
    if "full_pilot_load" in manifest:
        pilot = manifest["full_pilot_load"]
        print(f"full_pilot_load: status={pilot['status']} wall={pilot['wall_seconds']}s "
              f"peak_working_set_bytes={pilot['peak_working_set_bytes']} "
              f"net_bytes={pilot['net_bytes']}")
    print(f"manifest: {manifest_path}")
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
